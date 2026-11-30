"""通用运行日志的 SQLite 行为测试。"""
from __future__ import annotations

import asyncio
import json

import pytest


@pytest.fixture()
def runtime_log_db(tmp_path, monkeypatch):
    db_path = tmp_path / "runtime_log.db"
    monkeypatch.setenv("SQLITE_DB_PATH", str(db_path))
    from config.settings import get_settings
    from infrastructure.db.db_driver import reset_driver
    from infrastructure.db.sqlite_db import create_sqlite_db

    get_settings.cache_clear()
    reset_driver()
    asyncio.run(create_sqlite_db(str(db_path)))
    yield db_path
    reset_driver()
    get_settings.cache_clear()


def test_runtime_log_records_three_categories_in_execution_order(runtime_log_db):
    from business.runtime_log import runtime_log_service as service

    async def scenario():
        run_id, started_at = await service.start_run(
            scene_ids=["scene-1"], chat_id="chat-1", page_path="/scene-chat-custom/page",
            model_id="model-1", user_message="检查 api_key=hidden",
            login_user="zhangsan", org_department="法务部",
        )
        sequence = 2
        sequence += await service.record_stream_event(
            run_id, "scene-1", "chat-1", {"type": "tool_call", "tool": "search", "args": {"token": "secret", "q": "合同"}}, sequence
        )
        sequence += await service.record_stream_event(
            run_id, "scene-1", "chat-1", {"type": "tool_result", "tool": "call_reasoner", "result": json.dumps({"log": ["步骤一", "步骤二"], "edge_cards": [{"id": "edge-1"}]}, ensure_ascii=False)}, sequence
        )
        await service.finish_run(
            run_id=run_id, scene_id="scene-1", chat_id="chat-1", started_at=started_at, assistant_message="已完成"
        )
        return (run_id, await service.get_run_detail(run_id),
                await service.list_logs(scene_id="scene-1", category="chat"),
                await service.summarize_logs(scene_id="scene-1"))

    run_id, detail, listing, summary = asyncio.run(scenario())
    assert detail["run"]["id"] == run_id
    assert detail["run"]["status"] == "SUCCEEDED"
    assert detail["run"]["login_user"] == "zhangsan"
    assert detail["run"]["org_department"] == "法务部"
    assert all(row["login_user"] == "zhangsan" and row["org_department"] == "法务部"
               for row in listing["rows"])
    assert "hidden" not in detail["run"]["user_message"]
    assert [event["category"] for event in detail["events"]] == ["chat", "agent", "agent", "reasoner", "reasoner", "reasoner", "chat"]
    assert [event["sequence_no"] for event in detail["events"]] == sorted(event["sequence_no"] for event in detail["events"])
    assert "secret" not in detail["events"][1]["payload_json"]
    assert summary["category_counts"] == {"agent": 2, "chat": 2, "reasoner": 3}


def test_runtime_log_identity_can_be_empty(runtime_log_db):
    from business.runtime_log import runtime_log_service as service

    async def scenario():
        run_id, _ = await service.start_run(
            scene_ids=[], chat_id="anonymous", page_path="/scene-chat-custom/page",
            model_id="model-1", user_message="你好",
        )
        return await service.get_run_detail(run_id), await service.list_logs(chat_id="anonymous")

    detail, listing = asyncio.run(scenario())
    assert detail["run"]["login_user"] is None
    assert detail["run"]["org_department"] is None
    assert listing["rows"][0]["login_user"] is None
    assert listing["rows"][0]["org_department"] is None
