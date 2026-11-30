"""Contract validation must seed a private full-chain inference from server data."""

import asyncio
from types import SimpleNamespace

import pytest

from business.scene_chat_test import contract_reasoning


def test_contract_properties_include_requestid_and_reject_mismatch():
    props = contract_reasoning.contract_seed_properties(
        "1244252", {"status": True, "datajson": {"REQUESTID": "1244252", "CONTRACT_NAME": "Example"}}
    )
    assert props["requestid"] == "1244252"
    assert props["CONTRACT_NAME"] == "Example"
    with pytest.raises(ValueError, match="requestid"):
        contract_reasoning.contract_seed_properties(
            "1244252", {"status": True, "datajson": {"REQUESTID": "other"}}
        )


def test_contract_validation_uses_full_chain_and_distinct_copy(monkeypatch):
    calls = []

    async def fetch(requestid):
        calls.append(("fetch", requestid))
        return {"status": True, "datajson": {"REQUESTID": requestid, "CONTRACT_NAME": "Example"}}

    async def seed():
        return 898619003075956736

    async def infer(**kwargs):
        calls.append(("infer", kwargs))
        yield SimpleNamespace(event="done", message="完成", data={"blocked": False})

    monkeypatch.setattr(contract_reasoning, "get_contract_structure_data", fetch)
    monkeypatch.setattr(contract_reasoning, "find_contract_risk_seed", seed)
    monkeypatch.setattr(contract_reasoning, "insert_cope_config", lambda *args, **kwargs: calls.append(("copy", args, kwargs)))
    monkeypatch.setattr(contract_reasoning, "insert_cope_relation", lambda *args, **kwargs: None)
    monkeypatch.setattr(contract_reasoning, "walk_edge_chain_by_mode", infer)

    first = asyncio.run(contract_reasoning.validate_contract("1244252"))
    second = asyncio.run(contract_reasoning.validate_contract("1244252"))
    inference = [call[1] for call in calls if call[0] == "infer"]
    assert first["ok"] and second["ok"]
    assert first["copy_version"] != second["copy_version"]
    assert all(item["cope_mode"] == "02" for item in inference)
    assert all(item["init_node_id"] == "898619003075956736" for item in inference)
    assert all(item["init_node_props"]["requestid"] == "1244252" for item in inference)
    assert all(item["activate_exception_seed"] is True for item in inference)


def test_failed_contract_lookup_does_not_create_copy(monkeypatch):
    async def fetch(_requestid):
        return {"status": False, "msg": "not found"}

    monkeypatch.setattr(contract_reasoning, "get_contract_structure_data", fetch)
    monkeypatch.setattr(contract_reasoning, "insert_cope_config", lambda *args, **kwargs: pytest.fail("copy created"))
    with pytest.raises(ValueError, match="not found"):
        asyncio.run(contract_reasoning.validate_contract("1244252"))


def test_contract_summary_does_not_treat_completed_paths_as_approval():
    cards = [
        {"status": "02", "source": {"name": "合同附件对比"}, "target": {"name": "日期链"}},
        {"status": "02", "source": {"name": "合同与合规风险"}, "target": {
            "name": "合同附件对比", "check_date_chain_status": "PENDING",
            "check_party_consistency_status": "PENDING",
        }},
    ]
    summary = contract_reasoning.summarize_contract_validation(cards, done=True, blocked=False, error="")
    assert summary["steps"] == 2
    assert summary["passed_checks"] == 0
    assert summary["failed_checks"] == 0
    assert summary["pending_checks"] == ["关键日期", "合同当事人信息"]
    assert not summary["influences"]
    assert "目前没有合同总体结论" in summary["conclusion"]


def test_contract_summary_reports_business_cause_and_affected_step():
    cards = [{"status": "04", "source": {"name": "合同附件对比"}, "target": {
        "name": "违约金上限", "check_penalty_cap_status": "FAIL",
        "check_penalty_cap_details": "违约金超过约定上限",
    }}]
    summary = contract_reasoning.summarize_contract_validation(cards, done=True, blocked=True, error="")
    assert summary["steps"] == 1
    assert summary["failed_checks"] == 1
    assert summary["influences"] == ["违约金上限：违约金超过约定上限"]
    assert "目前没有合同总体结论" in summary["conclusion"]


def test_contract_summary_requires_actual_check_results_for_clear_conclusion():
    without_checks = contract_reasoning.summarize_contract_validation(
        [{"status": "02", "source": {}, "target": {"name": "日期链"}}],
        done=True, blocked=False, error="",
    )
    with_result = contract_reasoning.summarize_contract_validation(
        [{"status": "02", "source": {}, "target": {
            "name": "日期链", "check_date_chain_status": "PASS",
        }}], done=True, blocked=False, error="",
    )
    assert "尚无具体项目的检查结论" in without_checks["conclusion"]
    assert with_result["passed_checks"] == 1
    assert "目前没有合同总体结论" in with_result["conclusion"]
