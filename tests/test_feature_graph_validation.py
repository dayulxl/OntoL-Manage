import pytest


@pytest.fixture
def feature_templates(monkeypatch):
    from business import ontology

    monkeypatch.setattr(ontology, "_ONTOLOGY_TYPES_CACHE", {})
    monkeypatch.setattr(ontology, "_FEATURE_TYPES_CACHE", {
        "feature-a": {
            "id": "feature-a", "name": "A", "parent_id": None,
            "ontol_model_id": "M_BEHAVIOR",
            "fields": [{"code": "risk_status", "name": "状态", "data_type": "00",
                        "check": "in:PASS,PENDING", "check_msg": "A 状态无效"}],
        },
        "feature-b": {
            "id": "feature-b", "name": "B", "parent_id": None,
            "ontol_model_id": "M_BEHAVIOR",
            "fields": [{"code": "risk_status", "name": "状态", "data_type": "00",
                        "check": "in:FAIL,PENDING", "check_msg": "B 状态无效"}],
        },
    })


def test_feature_rules_are_scoped_to_asset(feature_templates):
    from business.domain_model.graph_validate import validate_props

    assert validate_props("M_BEHAVIOR", props={"risk_status": "PASS"})["valid"]
    assert validate_props("M_BEHAVIOR", props={"risk_status": "PASS"}, feature_id="feature-a")["valid"]
    invalid = validate_props("M_BEHAVIOR", props={"risk_status": "PASS"}, feature_id="feature-b")
    assert invalid["errors"][0]["message"] == "B 状态无效"
    assert validate_props("M_ENTITY", props={"risk_status": "PASS"}, feature_id="feature-b")["valid"]


def test_old_preset_field_inherits_base_check(feature_templates, monkeypatch):
    from business import ontology
    from business.domain_model.graph_validate import validate_props

    monkeypatch.setattr(ontology, "_ONTOLOGY_TYPES_CACHE", {
        "M_BEHAVIOR": {
            "id": "M_BEHAVIOR", "name": "行为", "parent_id": None,
            "fields": [{"code": "base_status", "name": "基础状态",
                        "check": "in:PASS,PENDING", "check_msg": "基础规则不通过"}],
        },
    })
    ontology._FEATURE_TYPES_CACHE["feature-a"]["fields"].append(
        {"code": "base_status", "name": "基础状态", "check": ""}
    )

    result = validate_props("M_BEHAVIOR", props={"base_status": "FAIL"}, feature_id="feature-a")
    assert result["errors"][0]["message"] == "基础规则不通过"


@pytest.mark.asyncio
async def test_existing_feature_node_rejects_invalid_update(feature_templates, monkeypatch):
    from business.domain_model.graph_validate import validate_and_update_node
    from business.reasoning.forward_reason import graph_ops

    writes = []

    async def get_node(_):
        return {"props": {"ont_type": "M_BEHAVIOR", "template_id": "feature-a",
                          "source_id": "feature-a", "risk_status": "PENDING"}}

    async def update_node_props(*args):
        writes.append(args)

    monkeypatch.setattr(graph_ops, "get_node", get_node)
    monkeypatch.setattr(graph_ops, "update_node_props", update_node_props)

    result = await validate_and_update_node(1, {"risk_status": "FAIL"}, "M_BEHAVIOR")
    assert not result["ok"]
    assert result["errors"][0]["message"] == "A 状态无效"
    assert writes == []

    result = await validate_and_update_node(1, {"risk_status": "PASS"}, "M_BEHAVIOR")
    assert result["ok"]
    assert writes == [(1, {"risk_status": "PASS"})]


@pytest.mark.asyncio
async def test_unmatched_source_does_not_apply_feature_rules(feature_templates, monkeypatch):
    from business.domain_model.graph_validate import validate_and_update_node
    from business.reasoning.forward_reason import graph_ops

    async def get_node(_):
        return {"props": {"ont_type": "M_BEHAVIOR", "template_id": "feature-a",
                          "source_id": "another-source"}}

    async def update_node_props(*_):
        pass

    monkeypatch.setattr(graph_ops, "get_node", get_node)
    monkeypatch.setattr(graph_ops, "update_node_props", update_node_props)
    assert (await validate_and_update_node(1, {"risk_status": "FAIL"}, "M_BEHAVIOR"))["ok"]


def test_feature_cache_preserves_validation_metadata(monkeypatch):
    from business import ontology
    from infrastructure.db import ontology_repo

    monkeypatch.setattr(ontology, "_FEATURE_TYPES_CACHE", None)
    monkeypatch.setattr(ontology, "get_db_path", lambda: __file__)
    monkeypatch.setattr(ontology_repo, "load_all_feature_models", lambda: [
        {"id": "feature-a", "name": "A", "ontol_model_id": "M_BEHAVIOR"},
    ])
    monkeypatch.setattr(ontology_repo, "load_all_feature_attrs", lambda: [
        {"id": "field-a", "name": "状态", "code": "risk_status",
         "feature_model_id": "feature-a", "attr_data_type": "00",
         "attr_length": "16", "attr_required": "1", "attr_default_value": "PENDING",
         "check": "in:PASS,PENDING", "check_val": "", "check_msg": "状态无效"},
    ])

    feature = ontology.load_feature_types()["feature-a"]
    assert feature["ontol_model_id"] == "M_BEHAVIOR"
    assert feature["fields"][0]["check"] == "in:PASS,PENDING"
    assert feature["fields"][0]["required"] == "1"
