"""The template namespace survives inheritance, graph generation, and DSL reads."""

import asyncio
import sqlite3

from business.ontology.system_fields import field_value, mirror_template_fields
from business.ontoL_languages_dsl.core.compiler import Compiler
from business.ontoL_languages_dsl.execute import _apply_chain_methods, _parse_chain_head, _parse_chain_tail
from business.ontoL_languages_dsl.lang_classifier import execute
from business.reasoning.forward_reason.graph_ops import parse_multi_instance, _sync_copy_state


def test_inherited_system_code_stays_prefixed(monkeypatch):
    from business import ontology

    monkeypatch.setattr(ontology, "load_ontology_types", lambda: {
        "M_ROOT": {"name": "Root", "parent_id": None, "fields": [
            {"code": "ontoL_snowflake_id", "name": "ID", "is_system": "1"},
            {"code": "custom", "name": "Custom", "is_system": "0"},
        ]},
        "M_ENTITY": {"name": "Entity", "parent_id": "M_ROOT", "fields": []},
    })

    assert set(ontology.get_inherited_fields("M_ENTITY")) == {"ontoL_snowflake_id", "custom"}


def test_template_fields_are_namespaced_on_generated_graph_properties():
    props = {"snowflake_id": 123, "source_id": "asset-1", "precondition": "check", "custom": "value"}
    mirror_template_fields(props, {"ontoL_snowflake_id", "ontoL_source_id", "ontoL_precondition", "custom"})

    assert props["ontoL_snowflake_id"] == 123
    assert props["ontoL_source_id"] == "asset-1"
    assert props["precondition"] == "check"
    assert "ontoL_precondition" not in props
    assert "ontoL_custom" not in props


def test_reasoner_requires_prefixed_config():
    legacy = '{"multi_instance": {"multi": "true", "follow": "false"}}'
    new = '{"multi_instance": {"multi": "false", "follow": "true"}}'
    assert parse_multi_instance({"db_dynamic_source": legacy}) == (False, False)
    assert parse_multi_instance({"db_dynamic_source": legacy, "ontoL_db_dynamic_source": new}) == (False, True)
    assert field_value({"precondition": "old", "ontoL_precondition": "new"}, "precondition") == "new"
    assert field_value({"precondition": "old"}, "precondition") is None


def test_reasoner_does_not_promote_custom_fields_to_system_fields():
    props = _sync_copy_state({"description": "custom", "copy_state": "01"})
    assert props["description"] == "custom"
    assert "ontoL_description" not in props
    assert props["ontoL_copy_state"] == "01"


def test_dsl_requires_exact_prefixed_property():
    props = {"ontoL_status": "ready"}
    assert asyncio.run(execute('ontoL_status = "ready"', None, props, "")).val is True
    assert asyncio.run(execute('hasProperty:ontoL_status', None, props, "")).val is True
    assert asyncio.run(execute('$.attr("ontoL_status")', None, props, "")).val == "ready"
    assert asyncio.run(execute('hasProperty:ontoL_status', None, {"status": "ready"}, "")).val is False


def test_builtin_prompts_name_system_fields_by_full_code():
    from business.ontoL_languages_dsl.dsl_prompt import build_dsl_prompt
    from business.prompts.common.prefixes import ONTOLOGY_PREFIXES
    from capabilities.prompts.api_chat_default_prompt import CHAT_DEFAULT_PROMPT

    assert "ontoL_condition" in ONTOLOGY_PREFIXES
    assert "ontoL_execution" in build_dsl_prompt()
    assert "ontoL_precondition" in CHAT_DEFAULT_PROMPT
    assert "ontoL_copy_state" in CHAT_DEFAULT_PROMPT


def test_path_selection_defaults_to_system_weight_field():
    from business.reasoning.forward_reason.forward_target_chain_reason.step0_find_path import filterPath

    path = {"nodes": [], "edges": [
        {"snowflake_id": 1, "ontoL_weight_value": 8, "cost": 1, "priority": 99},
        {"snowflake_id": 2, "ontoL_weight_value": 3, "cost": 9, "priority": 0},
    ]}
    assert asyncio.run(filterPath(path, pickMode="03"))["edges"][0]["snowflake_id"] == 2
    assert asyncio.run(filterPath(path, pickMode="04"))["edges"][0]["snowflake_id"] == 1


def test_path_selection_keeps_only_selected_edge_endpoints():
    from business.reasoning.forward_reason.forward_target_chain_reason.step0_find_path import filterPath

    path = {"nodes": [
        {"snowflake_id": 10}, {"snowflake_id": 20}, {"snowflake_id": 30},
    ], "edges": [
        {"snowflake_id": 1, "source_snowflake_id": 10, "target_snowflake_id": 20, "ontoL_weight_value": 8},
        {"snowflake_id": 2, "source_snowflake_id": 20, "target_snowflake_id": 30, "ontoL_weight_value": 3},
    ]}

    result = asyncio.run(filterPath(path, pickMode="03"))
    assert [edge["snowflake_id"] for edge in result["edges"]] == [2]
    assert [node["snowflake_id"] for node in result["nodes"]] == [20, 30]


def test_graph_dsl_query_reads_exact_prefixed_field():
    expr = '$n(#101).attr("ontoL_status")'
    builder, kind = _parse_chain_head(expr)
    builder = _apply_chain_methods(builder, _parse_chain_tail(expr, kind))
    query = Compiler().compile(builder.ctx)
    assert "n1.ontoL_status" in query
    assert "coalesce" not in query


def test_system_field_migration_covers_all_template_tables(monkeypatch):
    from infrastructure.db import sqlite_db

    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    tables = (
        ("ontol_model_attr", "ontol_model_id"),
        ("ontol_domain_attr", "domain_model_id"),
        ("ontol_feature_attr", "feature_model_id"),
    )
    for table, owner in tables:
        connection.execute(
            f"CREATE TABLE {table} (id TEXT, {owner} TEXT, code TEXT, "
            "attr_is_system TEXT, delete_flag TEXT)"
        )
        connection.executemany(
            f"INSERT INTO {table} VALUES (?,?,?,?,?)",
            [("1", "root", "snowflake_id", "1", "0"),
             ("2", "root", "custom_id", "0", "0")],
        )

    class Db:
        def _run(self, sql):
            return connection.execute(sql).fetchall()

        def _exec(self, sql):
            connection.execute(sql)

    monkeypatch.setattr(sqlite_db, "_conn", Db())
    sqlite_db._migrate_system_field_codes()
    sqlite_db._migrate_system_field_codes()
    for table, _ in tables:
        assert [row[0] for row in connection.execute(f"SELECT code FROM {table} ORDER BY id")] == [
            "ontoL_snowflake_id", "custom_id"
        ]


def test_sandbox_alignment_keeps_reasoning_fields_in_copy_only():
    from business.sandbox_wargame import wargame_service, situation_service

    original = {"ontoL_precondition": "source rule", "custom": "old"}
    copy = {"ontoL_precondition": "copy rule", "ontoL_execution_val": "done", "custom": "new"}
    for service in (wargame_service, situation_service):
        assert service._diffNewProps(original, copy) == {"custom": "old"}
        assert service._diffCopeToOrig(copy, original) == {"custom": "new"}
        assert service._stripCopeProps(copy) == {"custom": "new"}


def test_cloned_edge_preserves_custom_names_that_match_system_suffixes(monkeypatch):
    from business.reasoning.forward_reason import graph_ops

    calls = []

    class Result:
        async def single(self):
            return None

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def run(self, query, **params):
            calls.append(params)
            return Result()

    class Driver:
        def session(self):
            return Session()

    async def get_driver():
        return Driver()

    monkeypatch.setattr(graph_ops, "get_driver", get_driver)
    monkeypatch.setattr("business.tool.snowflake.next_snowflake_id", lambda: 505)
    new_edge_id = asyncio.run(graph_ops.clone_edge(1, 2, "R_CONTAINS", {
        "description": "custom", "condition": "custom", "ontoL_description": "system",
        "ontoL_condition": "$.attr('ontoL_status')", "ontoL_condition_val": "stale",
    }, source_id=404, copy_version="copy-1"))

    assert new_edge_id == 505
    props = calls[-1]["props"]
    assert props["description"] == "custom"
    assert props["condition"] == "custom"
    assert props["ontoL_description"] == "system"
    assert props["ontoL_condition"] == "$.attr('ontoL_status')"
    assert props["ontoL_condition_val"] == ""
    assert props["ontoL_snowflake_id"] == 505
    assert props["ontoL_source_id"] == 404


def test_cloned_node_system_ids_follow_new_graph_ids(monkeypatch):
    from business.reasoning.forward_reason import graph_ops

    monkeypatch.setattr("business.tool.snowflake.next_snowflake_id", lambda: 606)
    props = graph_ops._build_clone_props({"props": {
        "snowflake_id": 101, "ontoL_snowflake_id": 101,
        "ontoL_source_id": "old", "description": "custom",
    }}, 101, "copy-1")
    assert props["snowflake_id"] == props["ontoL_snowflake_id"] == 606
    assert props["source_id"] == props["ontoL_source_id"] == 101
    assert props["description"] == "custom"


def test_reused_clone_edge_keeps_system_id_in_sync(monkeypatch):
    from business.reasoning.forward_reason import graph_ops

    calls = []

    class Result:
        async def single(self):
            return {"rsf": 404}

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def run(self, query, **params):
            calls.append(params)
            return Result()

    class Driver:
        def session(self):
            return Session()

    async def get_driver():
        return Driver()

    monkeypatch.setattr(graph_ops, "get_driver", get_driver)
    monkeypatch.setattr("business.tool.snowflake.next_snowflake_id", lambda: 505)
    edge_id = asyncio.run(graph_ops.clone_edge(1, 2, "R_CONTAINS", {}, source_id=303, copy_version="copy-1"))

    assert edge_id == 404
    assert calls[-1]["props"]["snowflake_id"] == 404
    assert calls[-1]["props"]["ontoL_snowflake_id"] == 404


def test_edge_reasoning_only_executes_prefixed_system_fields(monkeypatch):
    from business.reasoning.forward_reason.forward_target_chain_reason import step3_reason
    from business.ontoL_languages_dsl.lang_classifier import DSLResult

    expressions = []
    updates = []

    async def execute(expr, node_sf, props, copy_version, context_type, edge_sf):
        expressions.append((expr, context_type, edge_sf))
        return DSLResult(val=expr != "blocked", msg=expr)

    async def update(edge_sf, props):
        updates.append((edge_sf, props))

    monkeypatch.setattr(step3_reason, "_execWithRetry", execute)
    monkeypatch.setattr(step3_reason, "update_edge_props", update)

    ok, _ = asyncio.run(step3_reason._evaluate_edge(501, 101, {
        "condition": "blocked", "ontoL_condition": "allowed", "ontoL_execution": "run",
    }, "copy-1"))
    assert ok
    assert expressions == [("allowed", "edge", 501), ("run", "edge", 501)]
    assert updates[-1][1]["ontoL_condition_val"] == "true"
    assert updates[-1][1]["ontoL_execution_val"] == "true"

    expressions.clear()
    ok, _ = asyncio.run(step3_reason._evaluate_edge(502, 101, {
        "ontoL_condition": "blocked", "ontoL_execution": "run",
    }, "copy-1"))
    assert not ok
    assert expressions == [("blocked", "edge", 502)]
    assert updates[-1][1]["copy_state"] == step3_reason.INFERENCE_STATE_BLOCKED


def test_manual_graph_creation_sets_both_internal_and_system_ids(monkeypatch):
    from gateway.routes import ontology_routes

    class Graph:
        def __init__(self):
            self.node_props = None
            self.edge_props = None

        async def execute_readonly_cypher(self, *_):
            return []

        async def create_node(self, label, props):
            self.node_props = props
            return {"id": props["snowflake_id"]}

        async def create_edge(self, source, target, rel_type, props):
            self.edge_props = props
            return {"id": props["snowflake_id"]}

    class Generator:
        def __init__(self, **_):
            pass

        def next_id(self):
            return 707

    async def no_op(*_):
        pass

    graph = Graph()
    monkeypatch.setattr(ontology_routes, "_SnowflakeGenerator", Generator)
    monkeypatch.setattr("business.tool.snowflake.next_snowflake_id", lambda: 808)
    monkeypatch.setattr(ontology_routes, "_record_history", no_op)
    monkeypatch.setattr(ontology_routes, "_bump_node_version", no_op)

    asyncio.run(ontology_routes.create_node(
        ontology_routes.NodeCreate(label="Entity", properties={"name": "A", "ont_type": "M_ENTITY"}), graph))
    asyncio.run(ontology_routes.create_edge(
        ontology_routes.EdgeCreate(source_id=707, target_id=707, rel_type="R_CONTAINS"), graph))

    assert graph.node_props["snowflake_id"] == graph.node_props["ontoL_snowflake_id"] == 707
    assert graph.node_props["ont_type"] == graph.node_props["ontoL_ont_type"] == "M_ENTITY"
    assert graph.edge_props["snowflake_id"] == graph.edge_props["ontoL_snowflake_id"] == 808
