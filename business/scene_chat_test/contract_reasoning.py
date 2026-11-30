"""Run contract validation against an isolated full-chain graph copy."""

import json
import re

from business.aisupport import get_contract_structure_data
from business.reasoning.forward_reason.forward_target_chain_reason import walk_edge_chain_by_mode
from business.tool.uuid_gen import new_id
from infrastructure.db.wargame_repo import insert_cope_config, insert_cope_relation
from infrastructure.graph.neo4j import get_driver


CONTRACT_RISK_ASSET_ID = "21e96d7bb78641f786f08b00b9a3319d"
_FIELD_CODE = re.compile(r"[A-Za-z][A-Za-z0-9_]*\Z")
_RESERVED = frozenset({
    "snowflake_id", "source_id", "template_id", "copy_version", "copy_state",
    "generated_key", "ont_type", "version", "name", "code", "domain", "level",
})
_CHECK_NAMES = {
    "amount_case": "合同金额大写与小写",
    "clause_presence": "必填条款",
    "date_chain": "关键日期",
    "party_consistency": "合同当事人信息",
    "payment_ratio": "付款比例合计",
    "penalty_cap": "违约金上限",
    "tax_caliber": "价税口径",
}
_PASSED = frozenset({"PASS", "PASSED", "SUCCESS", "OK", "通过", "正常", "合格"})
_FAILED = frozenset({"FAIL", "FAILED", "BLOCKED", "不通过", "未通过", "异常", "不合格"})


def summarize_contract_validation(cards: list[dict], *, done: bool, blocked: bool, error: str) -> dict:
    """Turn inference records into a cautious business conclusion."""
    checks: dict[str, tuple[str, str]] = {}
    blocked_items = []
    for card in cards:
        source = card.get("source") or {}
        target = card.get("target") or {}
        for node in (source, target):
            for key, value in node.items():
                if not key.startswith("check_") or not key.endswith("_status"):
                    continue
                code = key[len("check_"):-len("_status")]
                if code not in _CHECK_NAMES:
                    continue
                status = str(value or "").strip().upper()
                details = str(node.get(f"check_{code}_details") or "").strip()
                previous = checks.get(code)
                if previous is None or previous[0] not in _PASSED | _FAILED:
                    checks[code] = (status, details)
        if str(card.get("status")) == "04":
            name = str(target.get("name") or source.get("name") or "合同检查").strip()
            if name == "—":
                name = str(source.get("name") or "合同检查").strip()
            if name not in blocked_items:
                blocked_items.append(name)

    pending = [_CHECK_NAMES[code] for code, (status, _) in checks.items()
               if status not in _PASSED | _FAILED]
    passed_count = sum(status in _PASSED for status, _ in checks.values())
    influences = []
    for code, (status, details) in checks.items():
        if status in _FAILED:
            influences.append(f"{_CHECK_NAMES[code]}：{details or '未通过'}")
    for name in blocked_items:
        if name not in _CHECK_NAMES.values() or not any(name in item for item in influences):
            influences.append(f"{name}：未完成")

    if error or not done:
        conclusion = "本次检查尚未完成。"
    elif pending:
        conclusion = f"{len(pending)}项检查待确认，目前没有合同总体结论。"
    elif blocked or influences:
        conclusion = "上述项目未通过或未完成，目前没有合同总体结论。"
    elif checks:
        conclusion = "以上是各项目的检查结果，目前没有合同总体结论。"
    else:
        conclusion = "尚无具体项目的检查结论。"

    return {
        "steps": len(cards),
        "passed_checks": passed_count,
        "failed_checks": sum(status in _FAILED for status, _ in checks.values()),
        "pending_checks": pending,
        "influences": influences,
        "conclusion": conclusion,
    }


def contract_seed_properties(requestid: str, payload: dict) -> dict:
    if payload.get("status") is not True:
        raise ValueError(str(payload.get("msg") or "未找到合同结构化数据"))
    values = payload.get("datajson")
    if not isinstance(values, dict) or not values:
        raise ValueError("合同结构化数据为空")
    external_id = values.get("REQUESTID") or values.get("requestid")
    if external_id is not None and str(external_id).strip() != requestid:
        raise ValueError("合同数据的 requestid 与请求不一致")

    props = {}
    for key, value in values.items():
        if not isinstance(key, str) or not _FIELD_CODE.fullmatch(key):
            continue
        if key.lower() in _RESERVED or key.startswith("ontoL_") or value is None:
            continue
        if isinstance(value, (dict, list)):
            props[key] = json.dumps(value, ensure_ascii=False)
        elif isinstance(value, (str, int, float, bool)):
            props[key] = value
    props["requestid"] = requestid
    return props


async def find_contract_risk_seed() -> int:
    driver = await get_driver()
    async with driver.session() as session:
        result = await session.run(
            "MATCH (n) WHERE n.template_id = $asset_id "
            "AND (n.copy_version IS NULL OR n.copy_version = '') "
            "RETURN n.snowflake_id AS sf LIMIT 2",
            asset_id=CONTRACT_RISK_ASSET_ID,
        )
        rows = [record async for record in result]
    if len(rows) != 1 or not rows[0]["sf"]:
        raise ValueError("合同与合规风险初始节点缺失或不唯一")
    return int(rows[0]["sf"])


async def validate_contract(requestid: str) -> dict:
    requestid = requestid.strip()
    if not requestid:
        raise ValueError("requestid 不能为空")
    payload = await get_contract_structure_data(requestid)
    props = contract_seed_properties(requestid, payload)
    seed_sf = await find_contract_risk_seed()

    copy_version = new_id()
    insert_cope_config(copy_version, "合同校验", cope_mode="02")
    insert_cope_relation(copy_version, str(seed_sf), "合同与合规风险")

    cards = []
    messages = []
    done = False
    blocked = False
    error = ""
    async for event in walk_edge_chain_by_mode(
        copy_version=copy_version, cope_mode="02", init_node_id=str(seed_sf),
        init_node_props=props, activate_exception_seed=True,
    ):
        if event.event == "edge_card":
            cards.append(event.data)
        elif event.event == "done":
            done = True
            blocked = bool((event.data or {}).get("blocked"))
        elif event.event == "error":
            error = event.message
        if event.event in {"error", "done", "step_end"}:
            messages.append(event.message)
    return {
        "ok": done and not blocked and not error,
        "copy_version": copy_version,
        "requestid": requestid,
        "cards": cards,
        "messages": messages,
        "error": error or ("推理被公理校验阻断" if blocked else "推理未完成" if not done else ""),
        "summary": summarize_contract_validation(cards, done=done, blocked=blocked, error=error),
    }
