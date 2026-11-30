"""本体治理服务的隔离 SQLite 行为测试。"""
from __future__ import annotations

import asyncio
import sqlite3

import pytest


@pytest.fixture()
def governance_db(tmp_path, monkeypatch):
    db_path = tmp_path / "governance.db"
    monkeypatch.setenv("SQLITE_DB_PATH", str(db_path))
    from config.settings import get_settings
    from infrastructure.db.sqlite_db import create_sqlite_db

    get_settings.cache_clear()
    asyncio.run(create_sqlite_db(str(db_path)))
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO ontol_model(id,code,name,ontol_data_type,delete_flag) VALUES('model-1','M_ENTITY','实体','M_ENTITY','0')")
    conn.execute("INSERT INTO ontol_model_attr(id,ontol_model_id,code,name,attr_required,delete_flag) VALUES('attr-1','model-1','name','名称','1','0')")
    conn.commit()
    conn.close()
    yield db_path
    get_settings.cache_clear()


async def _passing_graph(_snapshot):
    return {"status": "passed", "checked": 0, "errors": [], "warnings": [], "fingerprint": "graph-empty"}


def test_release_snapshot_is_immutable_and_publish_requires_gate(governance_db, monkeypatch):
    from business.governance import governance_service as service

    monkeypatch.setattr(service, "graph_quality_gate_for_snapshot", _passing_graph)
    first = service.create_release("初版", "冻结当前模型", "U001")
    assert first["status"] == "DRAFT"
    assert service.transition_release(first["id"], "APPROVED", "U002")["status"] == "APPROVED"
    assert asyncio.run(service.publish_release(first["id"], "U003"))["status"] == "PUBLISHED"

    conn = sqlite3.connect(governance_db)
    conn.execute("UPDATE ontol_model SET name='已修改实体' WHERE id='model-1'")
    conn.commit()
    conn.close()
    frozen = service.get_release(first["id"])
    assert frozen["snapshot"]["models"][0]["name"] == "实体"
    assert any(item["entity"] == "model" and item["kind"] == "modified" for item in service.get_impact_report()["changes"])

    second = service.create_release("第二版", "新基线", "U001")
    service.transition_release(second["id"], "APPROVED", "U002")
    assert asyncio.run(service.publish_release(second["id"], "U003"))["status"] == "PUBLISHED"
    assert sum(item["status"] == "PUBLISHED" for item in service.list_releases()) == 1


def test_graph_unavailable_blocks_publish(governance_db, monkeypatch):
    from business.governance import governance_service as service

    async def blocked_graph(_snapshot):
        return {"status": "blocked", "errors": [{"code": "graph_unavailable", "message": "offline"}], "warnings": [], "fingerprint": ""}

    monkeypatch.setattr(service, "graph_quality_gate_for_snapshot", blocked_graph)
    release = service.create_release("不可发布", "图不可用", "U001")
    service.transition_release(release["id"], "APPROVED", "U002")
    with pytest.raises(service.GovernanceError, match="质量门禁"):
        asyncio.run(service.publish_release(release["id"], "U003"))
    assert service.get_release(release["id"])["gate_status"] == "BLOCKED"


def test_graph_change_at_publication_boundary_blocks_publish(governance_db, monkeypatch):
    from business.governance import governance_service as service

    fingerprints = iter(["before-publish", "changed-at-boundary"])

    async def changing_graph(_snapshot):
        return {"status": "passed", "checked": 0, "errors": [], "warnings": [], "fingerprint": next(fingerprints)}

    monkeypatch.setattr(service, "graph_quality_gate_for_snapshot", changing_graph)
    release = service.create_release("边界变化", "", "U001")
    service.transition_release(release["id"], "APPROVED", "U002")
    with pytest.raises(service.GovernanceError, match="发布边界"):
        asyncio.run(service.publish_release(release["id"], "U003"))
    assert service.get_release(release["id"])["gate_status"] == "BLOCKED"


def test_declarative_rule_requires_real_test_before_publish(governance_db):
    from business.governance import governance_service as service

    rule = service.create_rule(
        "quality.model-code", "模型编码唯一", "声明式规则",
        {"subject": "模型", "severity": "high", "checks": ["model_codes_unique"]},
        [{"name": "当前快照唯一", "input": {}, "expected": "pass"}], "U001",
    )
    service.transition_rule(rule["id"], "APPROVED", "U002")
    with pytest.raises(service.GovernanceError, match="通过测试"):
        service.transition_rule(rule["id"], "PUBLISHED", "U003")
    assert service.test_rule(rule["id"])["executed"] is True
    assert service.transition_rule(rule["id"], "PUBLISHED", "U003")["status"] == "PUBLISHED"


def test_snapshot_redacts_config_and_proofs_are_paginated(governance_db):
    from business.governance import governance_service as service

    conn = sqlite3.connect(governance_db)
    conn.execute("INSERT INTO ontol_task_nodes(id,flow_id,node_id,is_active,node_data) VALUES(1,1,'n1',1,'{}')")
    conn.execute("INSERT INTO ontol_task_node_config(id,flow_node_id,config_data,delete_flag) VALUES('cfg-1',1,?, '0')", ('{"apiKey":"hidden","model_id":"model-1"}',))
    conn.execute("INSERT INTO ontol_task_flow(id,ontol_task_id,flow_name,flow_key,status) VALUES(91,'task-1','默认流','flow:task-1',0)")
    conn.commit()
    conn.close()
    release = service.create_release("脱敏", "配置", "U001")
    config = service.get_release(release["id"])["snapshot"]["pipeline_node_configs"][0]
    assert "hidden" not in config["config_data"]
    assert service.get_release(release["id"])["snapshot"]["pipeline_flows"][0]["id"] == 91

    run_id = service.start_inference_run("test", {"apiKey": "not-persisted", "nested": {"access_token": "no"}})
    service.append_inference_proof(run_id, 0, "start", "Bearer secret-value", {"client_secret": "no", "node": 1})
    service.append_inference_proof(run_id, 1, "done", "完成", {"result": True})
    page = service.get_inference_proof(run_id, limit=1)
    assert page["proofs"][0]["evidence"]["client_secret"] == "[redacted]"
    assert page["proofs"][0]["message"] == "[redacted]"
    assert page["next_cursor"] == 1


def test_impact_only_reports_registered_references(governance_db, monkeypatch):
    from business.governance import governance_service as service

    monkeypatch.setattr(service, "graph_quality_gate_for_snapshot", _passing_graph)
    base = service.create_release("基线", "", "U001")
    service.transition_release(base["id"], "APPROVED", "U002")
    asyncio.run(service.publish_release(base["id"], "U003"))
    conn = sqlite3.connect(governance_db)
    conn.execute("INSERT INTO ontol_task_nodes(id,flow_id,node_id,is_active,node_data) VALUES(2,1,'n2',1,?)", ('{"ontol_model_id":"model-1","note":"M_ENTITY"}',))
    conn.execute("UPDATE ontol_model SET code='M_CHANGED' WHERE id='model-1'")
    conn.commit()
    conn.close()
    impact = service.get_impact_report()
    assert impact["affected_assets"] == [{"asset_type": "pipeline_node", "asset_id": "2", "path": "$.ontol_model_id", "value": "model-1"}]


def test_evidence_redacts_common_inline_secrets_and_impact_keeps_previous_code(governance_db, monkeypatch):
    from business.governance import governance_service as service

    monkeypatch.setattr(service, "graph_quality_gate_for_snapshot", _passing_graph)
    base = service.create_release("基线", "", "U001")
    service.transition_release(base["id"], "APPROVED", "U002")
    asyncio.run(service.publish_release(base["id"], "U003"))
    conn = sqlite3.connect(governance_db)
    conn.execute("INSERT INTO ontol_task_nodes(id,flow_id,node_id,is_active,node_data) VALUES(3,1,'n3',1,?)", ('{"model_code":"M_ENTITY"}',))
    conn.execute("UPDATE ontol_model SET code='M_RENAMED' WHERE id='model-1'")
    conn.commit()
    conn.close()

    impact = service.get_impact_report()
    assert impact["affected_assets"] == [{"asset_type": "pipeline_node", "asset_id": "3", "path": "$.model_code", "value": "M_ENTITY"}]
    safe = service._safe_text("api_key=secret; Authorization: Basic c2VjcmV0; token: opaque; redis://:dsn-secret@host?access_token=query-secret")
    assert all(value not in safe for value in ("secret", "c2VjcmV0", "opaque", "dsn-secret", "query-secret"))


def test_rule_fixture_null_snapshot_falls_back_to_current(governance_db):
    """夹具写 snapshot: null 表示用当前快照，不能把 None 传进检查器。"""
    from business.governance import governance_service as service

    rule = service.create_rule(
        "quality.null-fixture", "空快照夹具", "",
        {"checks": ["model_codes_unique"]},
        [{"name": "空快照走当前快照", "input": {"snapshot": None}, "expected": "pass"}], "U001",
    )
    result = service.test_rule(rule["id"])
    assert result["executed"] is True
    assert result["status"] == "passed"


def test_rule_fixture_rejects_malformed_snapshot(governance_db):
    from business.governance import governance_service as service

    with pytest.raises(service.GovernanceError, match="测试快照"):
        service.create_rule(
            "quality.bad-fixture", "坏夹具", "", {"checks": ["model_codes_unique"]},
            [{"name": "错误输入", "input": {"snapshot": []}, "expected": "pass"}], "U001",
        )
