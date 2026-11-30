"""智能体、会话和推理机的统一运行日志服务。"""
from __future__ import annotations

import json
import re
import time
from collections.abc import Mapping
from typing import Any

from business.tool.uuid_gen import new_id
from infrastructure.db.db_driver import get_driver

_SENSITIVE_KEY = re.compile(r"(api[_-]?key|authorization|token|secret|password|cookie)", re.I)
_SENSITIVE_VALUE = re.compile(r"\b(?:Bearer\s+|sk-[A-Za-z0-9_-]{8,}|AKIA[A-Z0-9]{12,})[^\s,;]*", re.I)
_SENSITIVE_ASSIGNMENT = re.compile(r"\b(api[_-]?key|authorization|token|secret|password|cookie)\s*[:=]\s*(?:Basic\s+)?[^\s,;]+", re.I)
_MAX_TEXT_LENGTH = 4000
_MAX_PAYLOAD_LENGTH = 16000


def _redact_text(value: Any, limit: int = _MAX_TEXT_LENGTH) -> str:
    text = str(value or "")
    text = _SENSITIVE_ASSIGNMENT.sub(lambda match: f"{match.group(1)}=[REDACTED]", text)
    text = _SENSITIVE_VALUE.sub("[REDACTED]", text)
    return text[:limit]


def _sanitize(value: Any, depth: int = 0) -> Any:
    """删除凭据并限制深度/长度，避免日志成为新的敏感数据或大对象仓库。"""
    if depth >= 5:
        return "[TRUNCATED]"
    if isinstance(value, Mapping):
        return {
            str(key): "[REDACTED]" if _SENSITIVE_KEY.search(str(key)) else _sanitize(item, depth + 1)
            for key, item in list(value.items())[:100]
        }
    if isinstance(value, (list, tuple, set)):
        return [_sanitize(item, depth + 1) for item in list(value)[:100]]
    if isinstance(value, str):
        return _redact_text(value)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _redact_text(value)


def _payload_json(payload: Any) -> str:
    if payload is None:
        return "{}"
    raw = json.dumps(_sanitize(payload), ensure_ascii=False, default=str)
    if len(raw) <= _MAX_PAYLOAD_LENGTH:
        return raw
    return json.dumps({"truncated": True, "preview": _redact_text(raw, _MAX_PAYLOAD_LENGTH - 80)}, ensure_ascii=False)


def _where(scene_id: str = "", category: str = "", status: str = "", chat_id: str = "", run_id: str = "") -> tuple[str, list[str]]:
    clauses = ["l.delete_flag='0'"]
    params: list[str] = []
    for column, value in (("l.scene_id", scene_id), ("l.category", category), ("l.status", status), ("l.chat_id", chat_id), ("l.run_id", run_id)):
        if value:
            clauses.append(f"{column}=?")
            params.append(value)
    return " AND ".join(clauses), params


async def start_run(
    *, scene_ids: list[str], chat_id: str, page_path: str, model_id: str, user_message: str,
    login_user: str | None = None, org_department: str | None = None,
) -> tuple[str, float]:
    """创建一次对话运行，并返回运行 ID 与单调计时起点。"""
    run_id = new_id()
    scene_id = next((item.strip() for item in scene_ids if item and item.strip()), "")
    await get_driver().execute(
        "INSERT INTO ontol_runtime_run(id,scene_id,chat_id,page_path,model_id,status,user_message,started_at,login_user,org_department) "
        "VALUES(?,?,?,?,?,'RUNNING',?,datetime('now'),?,?)",
        (run_id, scene_id, chat_id.strip(), page_path[:255], model_id.strip(), _redact_text(user_message), login_user, org_department),
    )
    await append_event(
        run_id=run_id, scene_id=scene_id, chat_id=chat_id, category="chat", event_type="user_message",
        status="RECORDED", message="用户发起对话", payload={"content": user_message}, sequence_no=1,
    )
    return run_id, time.perf_counter()


async def start_reasoner_run(
    *, scene_id: str, page_path: str, request_payload: Any,
    login_user: str | None = None, org_department: str | None = None,
) -> tuple[str, float]:
    """创建非对话入口的推理运行，避免伪造会话消息。"""
    run_id = new_id()
    await get_driver().execute(
        "INSERT INTO ontol_runtime_run(id,scene_id,page_path,model_id,status,started_at,login_user,org_department) "
        "VALUES(?,?,?,'reasoning-engine','RUNNING',datetime('now'),?,?)",
        (run_id, scene_id.strip(), page_path[:255], login_user, org_department),
    )
    await append_event(
        run_id=run_id, scene_id=scene_id, chat_id="", category="reasoner", event_type="request",
        status="RUNNING", message="推理机开始执行", payload={"request": request_payload}, sequence_no=1,
    )
    return run_id, time.perf_counter()


async def append_event(
    *, run_id: str, scene_id: str, chat_id: str, category: str, event_type: str, status: str,
    message: str, payload: Any = None, sequence_no: int = 0,
) -> None:
    if category not in {"agent", "chat", "reasoner"}:
        raise ValueError("不支持的运行日志分类")
    await get_driver().execute(
        "INSERT INTO ontol_runtime_log(id,run_id,scene_id,chat_id,category,event_type,status,message,payload_json,sequence_no,create_time) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,datetime('now'))",
        (new_id(), run_id, scene_id, chat_id.strip(), category, event_type[:80], status[:32], _redact_text(message), _payload_json(payload), sequence_no),
    )


async def record_stream_event(run_id: str, scene_id: str, chat_id: str, event: dict[str, Any], sequence_no: int) -> int:
    """把既有 SSE 工具事件转换为稳定、可查询的运行日志。"""
    event_type = str(event.get("type", ""))
    if event_type == "tool_call":
        tool = str(event.get("tool") or "unknown")
        await append_event(
            run_id=run_id, scene_id=scene_id, chat_id=chat_id, category="agent", event_type="tool_call",
            status="RUNNING", message=f"开始执行工具：{tool}", payload={"tool": tool, "args": event.get("args", {})}, sequence_no=sequence_no,
        )
        return 1
    if event_type == "tool_result":
        tool = str(event.get("tool") or "unknown")
        result = event.get("result", "")
        is_failure = '"ok": false' in str(result).lower() or '"ok":false' in str(result).lower()
        await append_event(
            run_id=run_id, scene_id=scene_id, chat_id=chat_id, category="agent", event_type="tool_result",
            status="FAILED" if is_failure else "SUCCEEDED", message=f"工具完成：{tool}",
            payload={"tool": tool, "result": result}, sequence_no=sequence_no,
        )
        if tool == "call_reasoner":
            return 1 + await _record_reasoner_result(run_id, scene_id, chat_id, result, sequence_no + 1)
        return 1
    if event_type == "error":
        await append_event(
            run_id=run_id, scene_id=scene_id, chat_id=chat_id, category="agent", event_type="error",
            status="FAILED", message="智能体执行失败", payload={"error": event.get("error", "")}, sequence_no=sequence_no,
        )
        return 1
    return 0


async def _record_reasoner_result(run_id: str, scene_id: str, chat_id: str, result: Any, sequence_no: int) -> int:
    try:
        data = json.loads(str(result))
    except (TypeError, json.JSONDecodeError):
        await append_event(
            run_id=run_id, scene_id=scene_id, chat_id=chat_id, category="reasoner", event_type="result",
            status="FAILED", message="推理结果格式不可解析", payload={"result": result}, sequence_no=sequence_no,
        )
        return 1
    if not isinstance(data, dict):
        await append_event(
            run_id=run_id, scene_id=scene_id, chat_id=chat_id, category="reasoner", event_type="result",
            status="FAILED", message="推理结果不是对象结构", payload={"result": data}, sequence_no=sequence_no,
        )
        return 1
    logs = data.get("log", [])
    cards = data.get("edge_cards", [])
    status = "FAILED" if data.get("error") else "SUCCEEDED"
    await append_event(
        run_id=run_id, scene_id=scene_id, chat_id=chat_id, category="reasoner", event_type="summary", status=status,
        message=f"推理完成：{len(cards)} 条关系结果，{len(logs)} 条推理步骤", payload={"edge_cards": cards, "error": data.get("error")}, sequence_no=sequence_no,
    )
    for offset, item in enumerate(logs[:300], start=1):
        await append_event(
            run_id=run_id, scene_id=scene_id, chat_id=chat_id, category="reasoner", event_type="step",
            status="FAILED" if "阻断" in str(item) or "失败" in str(item) else "SUCCEEDED",
            message=str(item), sequence_no=sequence_no + offset,
        )
    return 1 + min(len(logs), 300)


async def record_reasoner_event(
    run_id: str, scene_id: str, event_type: str, message: str, payload: Any, sequence_no: int,
) -> None:
    """记录推理控制台的单个 SSE 事件。"""
    await append_event(
        run_id=run_id, scene_id=scene_id, chat_id="", category="reasoner", event_type=event_type,
        status="FAILED" if event_type == "error" else "SUCCEEDED", message=message,
        payload=payload, sequence_no=sequence_no,
    )


async def finish_run(
    *, run_id: str, scene_id: str, chat_id: str, started_at: float, assistant_message: str, error_message: str = "", final_status: str = ""
) -> None:
    status = final_status or ("FAILED" if error_message else "SUCCEEDED")
    duration_ms = max(0, int((time.perf_counter() - started_at) * 1000))
    await append_event(
        run_id=run_id, scene_id=scene_id, chat_id=chat_id, category="chat", event_type="assistant_message",
        status=status, message="助手完成回答" if not error_message else "助手回答失败",
        payload={"content": assistant_message, "error": error_message}, sequence_no=999999,
    )
    await get_driver().execute(
        "UPDATE ontol_runtime_run SET status=?,assistant_message=?,error_message=?,ended_at=datetime('now'),duration_ms=? WHERE id=?",
        (status, _redact_text(assistant_message), _redact_text(error_message), duration_ms, run_id),
    )


async def finish_reasoner_run(
    *, run_id: str, scene_id: str, started_at: float, final_status: str, error_message: str = "",
) -> None:
    """结束独立推理运行，不向会话日志写入虚假的助手回复。"""
    duration_ms = max(0, int((time.perf_counter() - started_at) * 1000))
    await append_event(
        run_id=run_id, scene_id=scene_id, chat_id="", category="reasoner", event_type="completed",
        status=final_status, message="推理机执行完成" if not error_message else "推理机执行失败",
        payload={"error": error_message}, sequence_no=999999,
    )
    await get_driver().execute(
        "UPDATE ontol_runtime_run SET status=?,error_message=?,ended_at=datetime('now'),duration_ms=? WHERE id=?",
        (final_status, _redact_text(error_message), duration_ms, run_id),
    )


async def list_logs(
    *, scene_id: str = "", category: str = "", status: str = "", chat_id: str = "", run_id: str = "", page: int = 1, page_size: int = 50,
) -> dict[str, Any]:
    page = max(page, 1)
    page_size = min(max(page_size, 1), 200)
    where, params = _where(scene_id, category, status, chat_id, run_id)
    driver = get_driver()
    total = await driver.fetchone(f"SELECT COUNT(*) AS total FROM ontol_runtime_log l WHERE {where}", tuple(params))
    rows = await driver.fetchall(
        "SELECT l.*,r.page_path,r.model_id,r.status AS run_status,r.duration_ms,r.user_message,r.assistant_message,"
        "r.login_user,r.org_department "
        f"FROM ontol_runtime_log l LEFT JOIN ontol_runtime_run r ON r.id=l.run_id WHERE {where} "
        "ORDER BY l.create_time DESC,l.sequence_no DESC LIMIT ? OFFSET ?",
        tuple(params + [page_size, (page - 1) * page_size]),
    )
    return {"rows": rows, "total": int((total or {}).get("total", 0)), "page": page, "page_size": page_size}


async def summarize_logs(*, scene_id: str = "") -> dict[str, Any]:
    driver = get_driver()
    scene_clause, scene_params = ("WHERE delete_flag='0' AND scene_id=?", [scene_id]) if scene_id else ("WHERE delete_flag='0'", [])
    runs = await driver.fetchone(
        f"SELECT COUNT(*) AS total_runs, SUM(CASE WHEN status='SUCCEEDED' THEN 1 ELSE 0 END) AS succeeded_runs, "
        f"SUM(CASE WHEN status='FAILED' THEN 1 ELSE 0 END) AS failed_runs, AVG(CASE WHEN duration_ms>0 THEN duration_ms END) AS average_duration_ms FROM ontol_runtime_run {scene_clause}",
        tuple(scene_params),
    )
    log_clause, log_params = ("WHERE delete_flag='0' AND scene_id=?", [scene_id]) if scene_id else ("WHERE delete_flag='0'", [])
    categories = await driver.fetchall(
        f"SELECT category,COUNT(*) AS count FROM ontol_runtime_log {log_clause} GROUP BY category", tuple(log_params)
    )
    category_counts = {row["category"]: row["count"] for row in categories}
    total_runs = int((runs or {}).get("total_runs") or 0)
    succeeded = int((runs or {}).get("succeeded_runs") or 0)
    return {
        "total_runs": total_runs,
        "succeeded_runs": succeeded,
        "failed_runs": int((runs or {}).get("failed_runs") or 0),
        "success_rate": round((succeeded / total_runs * 100) if total_runs else 0, 1),
        "average_duration_ms": int((runs or {}).get("average_duration_ms") or 0),
        "category_counts": {"agent": int(category_counts.get("agent", 0)), "chat": int(category_counts.get("chat", 0)), "reasoner": int(category_counts.get("reasoner", 0))},
    }


async def get_run_detail(run_id: str) -> dict[str, Any] | None:
    driver = get_driver()
    run = await driver.fetchone("SELECT * FROM ontol_runtime_run WHERE id=? AND delete_flag='0'", (run_id,))
    if not run:
        return None
    events = await driver.fetchall(
        "SELECT * FROM ontol_runtime_log WHERE run_id=? AND delete_flag='0' ORDER BY sequence_no,create_time", (run_id,)
    )
    return {"run": run, "events": events}


async def list_scenes() -> list[dict[str, str]]:
    rows = await get_driver().fetchall(
        "SELECT id,name FROM ontol_model_scene WHERE delete_flag='0' AND enabled='1' ORDER BY name"
    )
    return [{"id": str(row["id"]), "name": row.get("name") or str(row["id"])} for row in rows]
