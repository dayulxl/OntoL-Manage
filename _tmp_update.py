"""修改 3 个节点的 db_dynamic_source：项目映射XMBM、合同+付款加多实例。"""
import asyncio
import json

from config.settings import Settings
from infrastructure.graph.neo4j import create_driver, close_driver


def _load(raw):
    """容错解析 db_dynamic_source JSON（去尾逗号）。"""
    if isinstance(raw, str):
        s = raw.strip()
        # 去 trailing comma
        import re
        s = re.sub(r",\s*([}\]])", r"\1", s)
        return json.loads(s)
    return raw


async def main():
    s = Settings()
    await create_driver(s.neo4j_uri, s.neo4j_user, s.neo4j_password or "")
    from business.reasoning.forward_reason.graph_ops import get_node, update_node_props

    result = {}
    # 1. 项目节点：props ItemId → XMBM
    sf_proj = 877735030196146176
    nd = await get_node(sf_proj)
    dds = nd["props"].get("db_dynamic_source", "")
    cfg = _load(dds)
    cfg["props"] = {"XMBM": "XMBM"}
    await update_node_props(sf_proj, {"db_dynamic_source": json.dumps(cfg, ensure_ascii=False)})
    result["项目"] = json.dumps(cfg, ensure_ascii=False)

    # 2. 合同节点：加 multi_instance
    sf_contract = 877735030200340480
    nd = await get_node(sf_contract)
    dds = nd["props"].get("db_dynamic_source", "")
    cfg = _load(dds)
    cfg["multi_instance"] = {"multi": "true", "follow": "true"}
    await update_node_props(sf_contract, {"db_dynamic_source": json.dumps(cfg, ensure_ascii=False)})
    result["合同"] = json.dumps(cfg, ensure_ascii=False)

    # 3. 付款记录：查询改付款主表 FORMTABLE_MAIN_95 + multi_instance
    sf_pay = 877735030200340481
    nd = await get_node(sf_pay)
    dds = nd["props"].get("db_dynamic_source", "")
    cfg = _load(dds)
    cfg["db_source"]["query"] = "SELECT * FROM FORMTABLE_MAIN_95 WHERE CONTRACT_NUM = :CONTRACT_NUM"
    cfg["multi_instance"] = {"multi": "true", "follow": "true"}
    await update_node_props(sf_pay, {"db_dynamic_source": json.dumps(cfg, ensure_ascii=False)})
    result["付款记录"] = json.dumps(cfg, ensure_ascii=False)

    await close_driver()
    with open("d:/OntoL-Admin-Platform/_tmp_result.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("WROTE")


if __name__ == "__main__":
    asyncio.run(main())
