"""领域资产增量生成的隔离与版本契约测试。"""

from types import SimpleNamespace

import pytest


@pytest.mark.asyncio
async def test_generation_transaction_rolls_back_on_failure(monkeypatch):
    from business.reasoning.forward_reason import graph_ops

    events = []

    class Result:
        async def consume(self):
            return SimpleNamespace(counters=SimpleNamespace(relationships_deleted=1))

    class Transaction:
        async def __aenter__(self):
            events.append("begin")
            return self

        async def __aexit__(self, exc_type, *_):
            events.append("rollback" if exc_type else "commit")

        async def run(self, *_args, **_kwargs):
            events.append("write")
            return Result()

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def begin_transaction(self):
            return Transaction()

    class Driver:
        def session(self):
            return Session()

    async def get_driver():
        return Driver()

    monkeypatch.setattr(graph_ops, "get_driver", get_driver)
    with pytest.raises(RuntimeError, match="generation failed"):
        async with graph_ops.generated_graph_transaction():
            assert await graph_ops.delete_generated_base_edge("domain-parent:old")
            raise RuntimeError("generation failed")
    assert events == ["begin", "write", "rollback"]


@pytest.mark.asyncio
async def test_unchanged_versions_do_not_overwrite_generated_graph(monkeypatch):
    from business.reasoning.forward_reason import graph_ops

    calls = []

    class Result:
        def __init__(self, record):
            self.record = record

        async def single(self):
            return self.record

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def run(self, query, **_params):
            calls.append(query)
            if "collect(n.snowflake_id)" in query:
                return Result({"snowflake_ids": [101], "versions": [4],
                               "generated_keys": ["generated-node:domain-1"]})
            return Result({"matches": [[202, "R_CONTAINS", "domain-1", "feature-1", 4,
                                         "generated-edge:feature-owner:feature-1"]]})

    class Driver:
        def session(self):
            return Session()

    async def get_driver():
        return Driver()

    monkeypatch.setattr(graph_ops, "get_driver", get_driver)
    assert await graph_ops.upsert_generated_base_node(
        "项目", "domain-1", {"snowflake_id": 999, "version": 4}, "M_ENTITY",
    ) is None
    assert await graph_ops.upsert_generated_base_edge(
        "feature-owner:feature-1", "domain-1", "feature-1", "R_CONTAINS",
        {"snowflake_id": 999, "version": 4},
    ) is None
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_empty_asset_set_cleans_only_generated_edges(monkeypatch):
    from business import ontology
    from business.domain_model import domain_service, feature_model
    from business.reasoning.forward_reason import graph_ops

    prefixes = []

    async def delete_stale(prefix, expected):
        prefixes.append((prefix, expected))
        return 1

    monkeypatch.setattr(ontology, "load_domain_types", lambda force_refresh=False: {})
    monkeypatch.setattr(feature_model, "list_all_features", lambda: [])
    monkeypatch.setattr(graph_ops, "delete_stale_generated_base_edges", delete_stale)
    result = await domain_service._generate_ontology_graph()
    assert result["edges_deleted"] == 3
    assert prefixes == [
        ("domain-parent:", set()), ("feature-parent:", set()),
        ("feature-owner:", set()),
    ]


@pytest.mark.asyncio
async def test_generate_route_requires_admin_permission(monkeypatch):
    from gateway.middleware.auth import request_context
    from gateway.routes import ontology_routes
    from business.domain_model import domain_service
    from fastapi import HTTPException

    calls = []

    async def generate():
        calls.append(True)
        return {"nodes_created": 1}

    monkeypatch.setattr(domain_service, "generate_ontology_graph", generate)
    token = request_context.set({"permissions": ["data:export"]})
    try:
        with pytest.raises(HTTPException) as exc:
            await ontology_routes.generate_ontology()
        assert exc.value.status_code == 403
        assert calls == []
    finally:
        request_context.reset(token)

    token = request_context.set({"permissions": ["*"]})
    try:
        assert await ontology_routes.generate_ontology() == {"nodes_created": 1}
        assert calls == [True]
    finally:
        request_context.reset(token)


def test_domain_update_ignores_client_version(monkeypatch):
    from business.domain_model import domain_service

    updates = []
    monkeypatch.setattr(domain_service, "get_domain", lambda _: {"id": "domain-1"})
    monkeypatch.setattr(
        domain_service, "_domain_repo",
        SimpleNamespace(update_sync=lambda asset_id, data: updates.append((asset_id, data))),
    )
    monkeypatch.setattr(domain_service, "_bump_domain_version", lambda _: None)
    monkeypatch.setattr(domain_service, "_clear_cache", lambda: None)

    domain_service.update_domain("domain-1", {"name": "项目", "version": 0})

    assert updates == [("domain-1", {"name": "项目"})]


def test_feature_update_ignores_client_version(monkeypatch):
    from business.domain_model import feature_model

    updates = []
    monkeypatch.setattr(feature_model, "get_feature", lambda _: {"id": "feature-1"})
    monkeypatch.setattr(
        feature_model, "_feature_repo",
        SimpleNamespace(update_sync=lambda asset_id, data: updates.append((asset_id, data))),
    )
    monkeypatch.setattr(feature_model, "_bump_feature_version", lambda _: None)
    monkeypatch.setattr(feature_model, "_clear_cache", lambda: None)

    feature_model.update_feature("feature-1", {"name": "审批动作", "version": 0})

    assert updates == [("feature-1", {"name": "审批动作"})]


def test_domain_field_accepts_frontend_attribute_names(monkeypatch):
    from business.domain_model import domain_service

    inserted = []
    monkeypatch.setattr(domain_service, "get_domain", lambda _: {"id": "domain-1", "ontol_model_id": "M_ENTITY"})
    monkeypatch.setattr(domain_service, "new_id", lambda: "attr-1")
    monkeypatch.setattr(domain_service, "_attr_repo", SimpleNamespace(insert_sync=inserted.append))
    monkeypatch.setattr(domain_service, "_bump_domain_version", lambda _: None)
    monkeypatch.setattr(domain_service, "_clear_cache", lambda: None)

    domain_service.create_domain_field("domain-1", {
        "name": "金额", "code": "amount", "attr_data_type": "01",
        "attr_length": "12", "attr_required": "1", "attr_default_value": "0",
    })

    assert inserted[0]["attr_data_type"] == "01"
    assert inserted[0]["attr_length"] == "12"
    assert inserted[0]["attr_required"] == "1"
    assert inserted[0]["attr_default_value"] == "0"


def test_domain_field_update_accepts_frontend_attribute_names(monkeypatch):
    from business.domain_model import domain_service

    updates = []
    monkeypatch.setattr(
        domain_service, "get_domain_field",
        lambda _: {"id": "attr-1", "domain_model_id": "domain-1", "attr_is_system": "0"},
    )
    monkeypatch.setattr(
        domain_service, "_attr_repo",
        SimpleNamespace(update_sync=lambda attr_id, data: updates.append((attr_id, data))),
    )
    monkeypatch.setattr(domain_service, "_bump_domain_version", lambda _: None)
    monkeypatch.setattr(domain_service, "_clear_cache", lambda: None)

    domain_service.update_domain_field("attr-1", {
        "attr_data_type": "01", "attr_length": "12", "attr_required": "1",
        "attr_default_value": "0",
    }, expected_domain_id="domain-1")

    assert updates == [("attr-1", {
        "attr_data_type": "01", "attr_length": "12", "attr_required": "1",
        "attr_default_value": "0",
    })]


def test_nested_domain_field_update_rejects_reparenting(monkeypatch):
    from business.domain_model import domain_service

    monkeypatch.setattr(
        domain_service, "get_domain_field",
        lambda _: {"id": "attr-1", "domain_model_id": "domain-1", "attr_is_system": "0"},
    )

    with pytest.raises(ValueError, match="不支持变更所属实体"):
        domain_service.update_domain_field(
            "attr-1", {"ontol_model_id": "missing-domain"}, expected_domain_id="domain-1",
        )


def test_upsert_domain_preserves_existing_identity(monkeypatch):
    from business.domain_model import domain_service

    calls = []
    monkeypatch.setattr(
        domain_service, "_domain_repo",
        SimpleNamespace(
            list_rows_sync=lambda **_: [{"id": "domain-existing"}],
            upsert_sync=lambda data, conflict_columns, update_columns: calls.append(
                (data, conflict_columns, update_columns)
            ),
        ),
    )
    monkeypatch.setattr(domain_service, "_bump_domain_version", lambda domain_id: calls.append(("bump", domain_id)))
    monkeypatch.setattr(domain_service, "_clear_cache", lambda: None)
    monkeypatch.setattr(domain_service, "new_id", lambda: "domain-new")

    assert domain_service.upsert_domain({
        "code": "PROJECT", "name": "项目",
        "domain_parent_relation_type": "R_SUBCLASS_OF",
    }) == "domain-existing"
    assert calls[0][0]["id"] == "domain-existing"
    assert "id" not in calls[0][2]
    assert calls[1] == ("bump", "domain-existing")


def test_domain_parent_must_be_an_existing_entity(monkeypatch):
    from business.domain_model import domain_service

    monkeypatch.setattr(domain_service, "get_domain", lambda _: None)

    with pytest.raises(ValueError, match="领域模板不存在"):
        domain_service.create_domain({
            "name": "合同", "code": "CONTRACT", "domain_parent_id": "missing",
            "domain_parent_relation_type": "R_CONTAINS",
        })


def test_domain_parent_rejects_cycles(monkeypatch):
    from business.domain_model import domain_service

    domains = {
        "domain-a": {"id": "domain-a", "ontol_model_id": "M_ENTITY", "domain_parent_id": "domain-b"},
        "domain-b": {"id": "domain-b", "ontol_model_id": "M_ENTITY", "domain_parent_id": "domain-a"},
    }
    monkeypatch.setattr(domain_service, "get_domain", domains.get)

    with pytest.raises(ValueError, match="循环"):
        domain_service.update_domain("domain-a", {
            "domain_parent_id": "domain-b",
            "domain_parent_relation_type": "R_SUBCLASS_OF",
        })


def test_domain_excel_import_uses_domain_service(monkeypatch):
    from business.upload import excel_service

    created = []
    monkeypatch.setattr(
        "business.tool.excel_handler.read_excel",
        lambda _: ([], [{"序号": "1", "名称": "项目", "编码": "PROJECT", "父级序号": "", "类型": "", "描述": ""}]),
    )
    monkeypatch.setattr("infrastructure.db.ontology_repo.list_existing_codes", lambda _: set())
    monkeypatch.setattr("business.domain_model.domain_service.create_domain", created.append)
    monkeypatch.setattr("business.ontology.clear_cache", lambda: None)
    monkeypatch.setattr(excel_service, "new_id", lambda: "domain-1")

    result = excel_service.import_models_from_excel(
        "ignored.xlsx", table="ontol_domain_model", parent_col="domain_parent_id",
        desc_col="domain_description", attr_mapping="01",
    )

    assert result["created"] == 1
    assert created == [{
        "id": "domain-1", "name": "项目", "code": "PROJECT",
        "domain_parent_id": None, "domain_parent_relation_type": "R_SUBCLASS_OF",
        "domain_description": "", "ontol_model_id": "M_ENTITY",
    }]


def test_domain_excel_attribute_import_bumps_asset_version(monkeypatch):
    from business.upload import excel_service

    inserted = []
    bumps = []
    monkeypatch.setattr("business.domain_model.domain_service._require_entity_domain", lambda _: {"id": "domain-1"})
    monkeypatch.setattr(
        "business.ontology.load_domain_types",
        lambda: {"domain-1": {"fields": []}},
    )
    monkeypatch.setattr(
        "infrastructure.db.ontology_repo.batch_insert_attrs",
        lambda attrs, model_id, attr_mapping: inserted.append((attrs, model_id, attr_mapping)),
    )
    monkeypatch.setattr("business.domain_model.domain_service._bump_domain_version", bumps.append)
    monkeypatch.setattr("business.ontology.clear_cache", lambda: None)
    monkeypatch.setattr("business.ontology.clear_domain_cache", lambda: None)

    result = excel_service.import_attrs("domain-1", "01", [{
        "action": "新增", "code": "amount", "name": "金额", "data_type": "DECIMAL",
    }])

    assert result["added"] == 1
    assert inserted[0][1:] == ("domain-1", "01")
    assert bumps == ["domain-1"]


def test_feature_attachment_requires_existing_entity(monkeypatch):
    from business.domain_model import feature_model

    monkeypatch.setattr(feature_model, "new_id", lambda: "feature-1")
    monkeypatch.setattr(feature_model, "get_feature", lambda _: None)
    monkeypatch.setattr("business.domain_model.domain_service.get_domain", lambda _: None)

    with pytest.raises(ValueError, match="所属实体不存在"):
        feature_model.create_feature({
            "name": "审批", "code": "approval", "ontol_model_id": "M_BEHAVIOR",
            "ontol_domain_model_id": "missing-domain",
        })


def test_feature_rejects_relation_as_feature_ontology():
    from business.domain_model import feature_model

    with pytest.raises(ValueError, match="非实体节点本体"):
        feature_model.create_feature({
            "name": "错误关系", "code": "bad-relation", "ontol_model_id": "R_CONTAINS",
            "ontol_domain_model_id": "entity-a",
        })


def test_feature_owner_move_migrates_complete_subtree(monkeypatch):
    from business.domain_model import feature_model

    features = [
        {"id": "root", "ontol_domain_model_id": "entity-a", "feature_parent_id": ""},
        {"id": "child", "ontol_domain_model_id": "entity-a", "feature_parent_id": "root"},
        {"id": "grandchild", "ontol_domain_model_id": "entity-a", "feature_parent_id": "child"},
    ]
    writes = []
    monkeypatch.setattr(feature_model, "get_feature", lambda feature_id: features[0] if feature_id == "root" else None)
    monkeypatch.setattr(feature_model, "list_features", lambda **_: features)
    monkeypatch.setattr(feature_model, "_validate_feature_attachment", lambda **_: None)
    monkeypatch.setattr(feature_model, "_clear_cache", lambda: None)
    monkeypatch.setattr(
        feature_model, "get_driver",
        lambda: SimpleNamespace(execute_sync=lambda sql, params: writes.append((sql, params))),
    )

    assert feature_model.update_feature("root", {"ontol_domain_model_id": "entity-b"})
    assert "ontol_domain_model_id=?" in writes[0][0]
    assert writes[0][1][0] == "entity-b"
    assert set(writes[0][1][2:]) == {"root", "child", "grandchild"}


def test_feature_nested_owner_move_requires_target_parent(monkeypatch):
    from business.domain_model import feature_model

    feature = {"id": "child", "ontol_domain_model_id": "entity-a", "feature_parent_id": "root"}
    monkeypatch.setattr(feature_model, "get_feature", lambda _: feature)

    def reject_old_parent(**_):
        raise ValueError("父特征本体必须属于同一实体")

    monkeypatch.setattr(feature_model, "_validate_feature_attachment", reject_old_parent)
    with pytest.raises(ValueError, match="父特征本体"):
        feature_model.update_feature("child", {"ontol_domain_model_id": "entity-b"})


def test_field_update_rejects_parent_mismatch(monkeypatch):
    from business.domain_model import domain_service
    from business.domain_model import feature_model

    monkeypatch.setattr(
        domain_service, "get_domain_field",
        lambda _: {"id": "attr-1", "domain_model_id": "domain-a", "attr_is_system": "0"},
    )
    with pytest.raises(ValueError, match="不属于当前领域模板"):
        domain_service.update_domain_field("attr-1", {"name": "金额"}, expected_domain_id="domain-b")

    monkeypatch.setattr(
        feature_model, "get_feature_attr",
        lambda _: {"id": "attr-2", "feature_model_id": "feature-a", "attr_is_system": "0"},
    )
    with pytest.raises(ValueError, match="不属于当前特征本体"):
        feature_model.update_feature_attr("attr-2", {"name": "状态"}, expected_feature_id="feature-b")


def test_field_delete_rejects_parent_mismatch(monkeypatch):
    from business.domain_model import domain_service
    from business.domain_model import feature_model

    monkeypatch.setattr(
        domain_service, "get_domain_field",
        lambda _: {"id": "attr-1", "domain_model_id": "domain-a", "attr_is_system": "0"},
    )
    with pytest.raises(ValueError, match="不属于当前领域模板"):
        domain_service.delete_domain_field("attr-1", expected_domain_id="domain-b")

    monkeypatch.setattr(
        feature_model, "get_feature_attr",
        lambda _: {"id": "attr-2", "feature_model_id": "feature-a", "attr_is_system": "0"},
    )
    with pytest.raises(ValueError, match="不属于当前特征本体"):
        feature_model.delete_feature_attr("attr-2", expected_feature_id="feature-b")


@pytest.mark.asyncio
async def test_removed_generated_edge_is_limited_to_original_graph(monkeypatch):
    from business.reasoning.forward_reason import graph_ops

    calls = []

    class Result:
        async def consume(self):
            return SimpleNamespace(counters=SimpleNamespace(relationships_deleted=1))

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def run(self, query, **params):
            calls.append((query, params))
            return Result()

    class Driver:
        def session(self):
            return Session()

    async def get_driver():
        return Driver()

    monkeypatch.setattr(graph_ops, "get_driver", get_driver)

    assert await graph_ops.delete_generated_base_edge("feature-owner:feature-1")
    query, params = calls[0]
    assert "a.copy_version IS NULL" in query
    assert "b.copy_version IS NULL" in query
    assert "r.copy_version IS NULL" in query
    assert params == {"source_id": "feature-owner:feature-1"}


@pytest.mark.asyncio
async def test_stale_generated_edges_are_limited_to_original_graph(monkeypatch):
    from business.reasoning.forward_reason import graph_ops

    calls = []

    class Result:
        async def consume(self):
            return SimpleNamespace(counters=SimpleNamespace(relationships_deleted=2))

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def run(self, query, **params):
            calls.append((query, params))
            return Result()

    class Driver:
        def session(self):
            return Session()

    async def get_driver():
        return Driver()

    monkeypatch.setattr(graph_ops, "get_driver", get_driver)

    assert await graph_ops.delete_stale_generated_base_edges(
        "feature-owner:", {"feature-owner:active"},
    ) == 2
    query, params = calls[0]
    assert "r.source_id STARTS WITH $source_prefix" in query
    assert "a.copy_version IS NULL" in query
    assert "b.copy_version IS NULL" in query
    assert "r.copy_version IS NULL" in query
    assert params["expected_source_ids"] == ["feature-owner:active"]


@pytest.mark.asyncio
async def test_generated_base_node_uses_constrained_merge_key(monkeypatch):
    from business.reasoning.forward_reason import graph_ops

    calls = []

    class Result:
        def __init__(self, record=None):
            self.record = record

        async def single(self):
            return self.record

        async def consume(self):
            return None

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def run(self, query, **params):
            calls.append((query, params))
            if len(calls) == 1:
                return Result()
            return Result({"created": True, "snowflake_id": 1})

    class Driver:
        def session(self):
            return Session()

    async def get_driver():
        return Driver()

    monkeypatch.setattr(graph_ops, "get_driver", get_driver)
    assert await graph_ops.upsert_generated_base_node(
        "项目", "domain-1", {"snowflake_id": 1}, "M_ENTITY", ["Entity"],
    )
    query, params = calls[1]
    assert "MERGE (n:GeneratedOntology {generated_key: $generated_key})" in query
    assert params["generated_key"] == "generated-node:domain-1"
    assert params["props"]["source_id"] == "domain-1"
    assert params["props"]["ontoL_source_id"] == "domain-1"
    assert params["props"]["ontoL_snowflake_id"] == 1


@pytest.mark.asyncio
async def test_generated_base_edge_uses_locked_merge_key(monkeypatch):
    from business.reasoning.forward_reason import graph_ops

    calls = []

    class Result:
        def __init__(self, record=None):
            self.record = record

        async def single(self):
            return self.record

        async def consume(self):
            return None

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def run(self, query, **params):
            calls.append((query, params))
            if len(calls) == 1:
                return Result()
            return Result({"created": True, "snowflake_id": 2})

    class Driver:
        def session(self):
            return Session()

    async def get_driver():
        return Driver()

    monkeypatch.setattr(graph_ops, "get_driver", get_driver)
    assert await graph_ops.upsert_generated_base_edge(
        "feature-owner:feature-1", "domain-1", "feature-1", "R_CONTAINS", {"snowflake_id": 2},
    )
    query, params = calls[1]
    assert "MERGE (lock:OntologyGenerationLock {generated_key: $generated_key})" in query
    assert "MERGE (a)-[r:`R_CONTAINS` {generated_key: $generated_key}]->(b)" in query
    assert params["generated_key"] == "generated-edge:feature-owner:feature-1"
    assert params["props"]["ontoL_source_id"] == "feature-owner:feature-1"
    assert params["props"]["ontoL_snowflake_id"] == 2


@pytest.mark.asyncio
async def test_generated_node_migrates_numeric_legacy_source_id(monkeypatch):
    from business.reasoning.forward_reason import graph_ops

    calls = []

    class Result:
        def __init__(self, record=None):
            self.record = record

        async def single(self):
            return self.record

        async def consume(self):
            return None

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def run(self, query, **params):
            calls.append((query, params))
            return Result({"snowflake_ids": [101]}) if len(calls) == 1 else Result()

    class Driver:
        def session(self):
            return Session()

    async def get_driver():
        return Driver()

    monkeypatch.setattr(graph_ops, "get_driver", get_driver)
    assert not await graph_ops.upsert_generated_base_node(
        "项目", "asset-uuid", {"template_id": "asset-uuid"}, "M_ENTITY",
    )
    assert "n.generated_key IS NULL" in calls[0][0]
    assert calls[1][1]["snowflake_id"] == 101
    assert calls[1][1]["props"]["source_id"] == "asset-uuid"
    assert calls[1][1]["props"]["ontoL_snowflake_id"] == 101


@pytest.mark.asyncio
async def test_generated_edge_migrates_numeric_legacy_source_id(monkeypatch):
    from business.reasoning.forward_reason import graph_ops

    calls = []

    class Result:
        def __init__(self, record=None):
            self.record = record

        async def single(self):
            return self.record

        async def consume(self):
            return None

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def run(self, query, **params):
            calls.append((query, params))
            if len(calls) == 1:
                return Result({"matches": [[202, "R_CONTAINS", "domain-uuid", "feature-uuid"]]})
            return Result()

    class Driver:
        def session(self):
            return Session()

    async def get_driver():
        return Driver()

    monkeypatch.setattr(graph_ops, "get_driver", get_driver)
    assert not await graph_ops.upsert_generated_base_edge(
        "feature-owner:feature-uuid", "domain-uuid", "feature-uuid", "R_CONTAINS", {},
    )
    assert "r.generated_key IS NULL" in calls[0][0]
    assert calls[1][1]["snowflake_id"] == 202
    assert calls[1][1]["props"]["source_id"] == "feature-owner:feature-uuid"
    assert calls[1][1]["props"]["ontoL_snowflake_id"] == 202


@pytest.mark.asyncio
async def test_clone_source_ids_normalize_numeric_strings(monkeypatch):
    from business.reasoning.forward_reason import graph_ops

    class Result:
        async def data(self):
            return [{"sid": 301}, {"sid": "302"}]

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def run(self, *_args, **_kwargs):
            return Result()

    class Driver:
        def session(self):
            return Session()

    async def get_driver():
        return Driver()

    monkeypatch.setattr(graph_ops, "get_driver", get_driver)
    assert await graph_ops.list_all_clone_source_ids("copy-1") == [301, 302]


@pytest.mark.asyncio
async def test_dynamic_replicate_normalizes_historical_copy_source_id(monkeypatch):
    from business.reasoning.forward_reason import graph_ops

    captured = []

    async def query_dynamic_source(_):
        return ([{"code": "A"}, {"code": "B"}], {})

    async def get_node(source_id):
        captured.append(source_id)
        return None

    monkeypatch.setattr(graph_ops, "parse_multi_instance", lambda _: (True, ""))
    monkeypatch.setattr(graph_ops, "_query_dynamic_source", query_dynamic_source)
    monkeypatch.setattr(graph_ops, "get_node", get_node)

    assert await graph_ops.dynamic_replicate_node(999, {"source_id": "303"}, "copy-1") == [999]
    assert captured == [303]
    with pytest.raises(graph_ops.GraphQueryError, match="snowflake"):
        await graph_ops.dynamic_replicate_node(999, {"source_id": "asset-uuid"}, "copy-1")


@pytest.mark.asyncio
async def test_clone_lookup_rejects_asset_source_id():
    from business.reasoning.forward_reason import graph_ops

    with pytest.raises(graph_ops.GraphQueryError, match="snowflake"):
        await graph_ops.get_clone_by_source_id("copy-1", "asset-uuid")
    with pytest.raises(graph_ops.GraphQueryError, match="snowflake"):
        await graph_ops.get_clones_by_source_id("copy-1", "feature-owner:feature-1")


@pytest.mark.asyncio
async def test_clone_edge_requires_and_normalizes_original_snowflake_id(monkeypatch):
    from business.reasoning.forward_reason import graph_ops

    calls = []

    class Result:
        def __init__(self, record=None):
            self.record = record

        async def single(self):
            return self.record

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def run(self, query, **params):
            calls.append((query, params))
            return Result()

    class Driver:
        def session(self):
            return Session()

    async def get_driver():
        return Driver()

    monkeypatch.setattr(graph_ops, "get_driver", get_driver)
    monkeypatch.setattr("business.tool.snowflake.next_snowflake_id", lambda: 505)

    await graph_ops.clone_edge(1, 2, "R_CONTAINS", {}, source_id="404", copy_version="copy-1")
    assert calls[1][1]["props"]["source_id"] == 404
    with pytest.raises(graph_ops.GraphQueryError, match="snowflake"):
        await graph_ops.clone_edge(1, 2, "R_CONTAINS", {}, source_id="asset-uuid", copy_version="copy-1")


@pytest.mark.asyncio
async def test_legacy_migration_queries_only_accept_numeric_source_ids(monkeypatch):
    from business.reasoning.forward_reason import graph_ops

    calls = []

    class Result:
        def __init__(self, record=None):
            self.record = record

        async def single(self):
            return self.record

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def run(self, query, **params):
            calls.append((query, params))
            return Result() if len(calls) == 1 else Result({"created": False, "snowflake_id": 1})

    class Driver:
        def session(self):
            return Session()

    async def get_driver():
        return Driver()

    monkeypatch.setattr(graph_ops, "get_driver", get_driver)
    # The mocked CREATE branch returns no record; inspect the legacy lookup query only.
    assert not await graph_ops.upsert_generated_base_node("项目", "asset-uuid", {}, "M_ENTITY")
    assert "toString(n.source_id) =~ '^[1-9][0-9]*$'" in calls[0][0]

    calls.clear()
    assert not await graph_ops.upsert_generated_base_edge(
        "feature-owner:feature-uuid", "domain-uuid", "feature-uuid", "R_CONTAINS", {},
    )
    assert "type(r) = $edge_type" in calls[0][0]
    assert "toString(r.source_id) =~ '^[1-9][0-9]*$'" in calls[0][0]


@pytest.mark.asyncio
async def test_all_clone_entry_points_normalize_copy_source_ids(monkeypatch):
    from business.reasoning.forward_reason import graph_ops

    captured = []

    async def get_node(source_id):
        captured.append(source_id)
        return None

    monkeypatch.setattr(graph_ops, "get_node", get_node)
    entry_points = (
        lambda value: graph_ops.clone_node(value, "copy-1"),
        lambda value: graph_ops.force_clone_node(value, "copy-1"),
        lambda value: graph_ops.clone_node_multi(value, "copy-1"),
        lambda value: graph_ops.clone_node_replicate(value, "copy-1", 2),
    )
    for clone in entry_points:
        with pytest.raises(graph_ops.GraphQueryError, match="not found"):
            await clone("606")
    assert captured == [606, 606, 606, 606]
    for clone in entry_points:
        with pytest.raises(graph_ops.GraphQueryError, match="snowflake"):
            await clone("asset-uuid")


@pytest.mark.asyncio
async def test_scene_selection_rejects_feature_and_copy_nodes(monkeypatch):
    from business import scene_catalog

    monkeypatch.setattr(scene_catalog.scene_repo, "scene_exists", lambda _: True)
    monkeypatch.setattr(
        "business.domain_model.domain_service.list_domains",
        lambda: [{"id": "entity-domain", "ontol_model_id": "M_ENTITY"}],
    )

    class Graph:
        async def get_nodes_by_snowflake_ids(self, _):
            return [{
                "id": "1", "ont_type": "M_BEHAVIOR", "copy_version": "",
                "class_id": "entity-domain",
            }]

    with pytest.raises(ValueError, match="原始业务实体"):
        await scene_catalog.replace_scene_entities("scene-1", ["1"], Graph())
