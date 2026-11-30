import json
import sqlite3

import pytest

from business.datamanage import datasource_executor
from business.reasoning.forward_reason import graph_ops
from business.reasoning.forward_reason.forward_target_chain_reason import step2_clone
from business.reasoning.forward_reason.forward_target_chain_reason import step3_reason


@pytest.mark.asyncio
async def test_dynamic_source_maps_only_configured_columns(monkeypatch):
    async def query(_):
        return ([{"name": "Alice", "age": 30}], {"display_name": "name"})

    monkeypatch.setattr(graph_ops, "_query_dynamic_source", query)
    changes = await graph_ops.resolve_dynamic_source({})
    assert changes["display_name"] == "Alice"
    assert "age" not in changes


@pytest.mark.asyncio
async def test_dynamic_source_without_props_adds_result_columns(monkeypatch):
    async def query(_):
        return ([{"name": "Alice", "age": 30, "snowflake_id": 1,
                  "db_sim": "changed", "ontoL_db_dynamic_source": "changed"}], None)

    monkeypatch.setattr(graph_ops, "_query_dynamic_source", query)
    changes = await graph_ops.resolve_dynamic_source({})
    assert changes["name"] == "Alice"
    assert changes["age"] == 30
    assert "snowflake_id" not in changes
    assert "db_sim" not in changes
    assert "ontoL_db_dynamic_source" not in changes
    assert json.loads(changes["ontoL_db_dynamic_source_val"])[0]["snowflake_id"] == 1


@pytest.mark.asyncio
async def test_dynamic_source_explicit_empty_props_maps_nothing(monkeypatch):
    async def query(_):
        return ([{"name": "Alice"}], {})

    monkeypatch.setattr(graph_ops, "_query_dynamic_source", query)
    changes = await graph_ops.resolve_dynamic_source({})
    assert "name" not in changes


@pytest.mark.parametrize("target", ["snowflake_id", "source_id", "ontoL_execution_val", "db_sim", "api_sim"])
def test_explicit_mapping_cannot_overwrite_engine_fields(target):
    with pytest.raises(ValueError, match="内部字段"):
        graph_ops._dynamic_row_changes({"id": 1}, {target: "id"})


@pytest.mark.asyncio
async def test_primary_query_loads_all_columns_from_sqlite(tmp_path, monkeypatch):
    db_path = tmp_path / "source.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE entity (id INTEGER, region TEXT, name TEXT)")
        conn.execute("INSERT INTO entity VALUES (1, 'east', 'Alice')")
        conn.execute("INSERT INTO entity VALUES (1, 'west', 'Bob')")

    monkeypatch.setattr(datasource_executor.datamanage_repo, "get_datasource_by_code",
                        lambda _: {"ontol_datasource_type_id": "sqlite", "url_path": str(db_path)})
    monkeypatch.setattr(datasource_executor.datamanage_repo, "get_datasource_type",
                        lambda _: {"name": "sqlite"})
    props = {
        "ontoL_db_dynamic_source": json.dumps({"db_source": {"db_code": "sample"}}),
        "db_sim": json.dumps({"table": "entity", "id": 1, "region": "east"}),
    }
    changes = await graph_ops.resolve_dynamic_source(props)
    assert changes["name"] == "Alice"
    assert changes["id"] == 1
    assert changes["region"] == "east"


@pytest.mark.asyncio
async def test_primary_query_supports_reserved_and_chinese_identifiers(tmp_path, monkeypatch):
    db_path = tmp_path / "source.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute('CREATE TABLE "order" ("编号" INTEGER, "值" TEXT)')
        conn.execute('INSERT INTO "order" VALUES (?, ?)', (7, "matched"))

    monkeypatch.setattr(datasource_executor.datamanage_repo, "get_datasource_by_code",
                        lambda _: {"ontol_datasource_type_id": "sqlite", "url_path": str(db_path)})
    monkeypatch.setattr(datasource_executor.datamanage_repo, "get_datasource_type",
                        lambda _: {"name": "sqlite"})
    rows = await datasource_executor.execute_datasource_sim_query(
        "sample", {"table": "order", "编号": 7})
    assert rows == [{"编号": 7, "值": "matched"}]


@pytest.mark.asyncio
async def test_primary_query_rejects_unsafe_table_name():
    with pytest.raises(ValueError, match="db_sim.table"):
        await datasource_executor.execute_datasource_sim_query(
            "sample", {"table": "entity; DROP TABLE entity", "id": 1})


@pytest.mark.asyncio
async def test_primary_query_uses_mysql_named_parameters(monkeypatch):
    calls = []

    monkeypatch.setattr(datasource_executor.datamanage_repo, "get_datasource_by_code",
                        lambda _: {"ontol_datasource_type_id": "mysql"})
    monkeypatch.setattr(datasource_executor.datamanage_repo, "get_datasource_type",
                        lambda _: {"name": "mysql"})

    async def execute(*args):
        calls.append(args)
        return []

    monkeypatch.setattr(datasource_executor, "execute_datasource_query", execute)
    await datasource_executor.execute_datasource_sim_query(
        "sample", {"table": "entity", "id": 1}, "database")
    assert calls == [("sample", "SELECT * FROM `entity` WHERE `id` = %(p0)s", {"p0": 1}, "database")]


def test_mysql_explicit_named_query_uses_driver_placeholders(monkeypatch):
    import pymysql

    calls = []

    class Cursor:
        description = (("id",),)

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def execute(self, query, params):
            calls.append((query, params))

        def fetchall(self):
            return [{"id": 1}]

    class Connection:
        def cursor(self, _cursor_type):
            return Cursor()

        def close(self):
            pass

    monkeypatch.setattr(pymysql, "connect", lambda **_: Connection())
    rows = datasource_executor._exec_mysql({}, "SELECT * FROM entity WHERE id = :id", {"id": 1})
    assert rows == [{"id": 1}]
    assert calls == [("SELECT * FROM entity WHERE id = %(id)s", {"id": 1})]


@pytest.mark.asyncio
async def test_dynamic_node_update_keeps_null_to_clear_old_value(monkeypatch):
    captured = []

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def run(self, _query, **params):
            captured.append(params["props"])

    class Driver:
        def session(self):
            return Session()

    async def get_driver():
        return Driver()

    monkeypatch.setattr(graph_ops, "get_driver", get_driver)
    await graph_ops.update_node_props(1, {"field": None}, allow_null=True)
    assert captured == [{"field": None}]


@pytest.mark.asyncio
async def test_explicit_query_does_not_require_primary(monkeypatch):
    calls = []

    async def execute(code, query, params, db_name):
        calls.append((code, query, params, db_name))
        return [{"name": "Alice"}]

    monkeypatch.setattr(datasource_executor, "execute_datasource_query", execute)
    props = {
        "ontoL_db_dynamic_source": json.dumps({
            "db_source": {"db_code": "sample", "query": "SELECT name FROM entity WHERE id = :id"},
            "props": {"display_name": "name"},
        }),
        "id": 1,
    }
    changes = await graph_ops.resolve_dynamic_source(props)
    assert changes["display_name"] == "Alice"
    assert calls == [("sample", "SELECT name FROM entity WHERE id = :id", {"id": 1}, None)]


@pytest.mark.asyncio
async def test_primary_and_query_are_mutually_exclusive():
    props = {
        "ontoL_db_dynamic_source": json.dumps({
            "db_source": {"db_code": "sample", "query": "SELECT * FROM entity"},
        }),
        "db_sim": json.dumps({"table": "entity", "id": 1}),
    }
    with pytest.raises(ValueError, match="不能同时配置"):
        await graph_ops.resolve_dynamic_source(props)


@pytest.mark.asyncio
async def test_step2_defers_seed_query_until_runtime_primary_is_applied(monkeypatch):
    queried = []
    updated = []

    async def get_edge(_):
        return {"source_sf": 1, "target_sf": 2, "rel_type": "R", "rel_props": {}}

    async def get_node(node_sf):
        if node_sf == 1:
            return {"props": {"ontoL_db_dynamic_source": json.dumps({
                "db_source": {"db_code": "sample"}, "multi_instance": {"multi": "true"},
            })}}
        return {"props": {}}

    async def query(_):
        queried.append(True)
        raise ValueError("db_sim missing")

    async def clone_node(node_sf, _):
        return node_sf + 10

    async def update_node(node_sf, props):
        updated.append((node_sf, props))

    async def no_clone(*_, **__):
        return 99

    async def no_existing(*_):
        return None

    monkeypatch.setattr(step2_clone, "get_edge_by_snowflake_id", get_edge)
    monkeypatch.setattr(step2_clone, "get_node", get_node)
    monkeypatch.setattr(step2_clone, "_query_dynamic_source", query)
    monkeypatch.setattr(step2_clone, "clone_node", clone_node)
    monkeypatch.setattr(step2_clone, "clone_edge", no_clone)
    monkeypatch.setattr(step2_clone, "get_clone_snowflake_id_by_source_id", no_existing)
    monkeypatch.setattr(step2_clone, "update_node_props", update_node)
    primary = json.dumps({"table": "entity", "id": 1})
    events = [event async for event in step2_clone.chain_clone_and_relink(
        [{"snowflake_id": 1}], [{"snowflake_id": 3}], "copy-1", init_node_props={"db_sim": primary})]
    assert not queried
    assert updated == [(11, {"db_sim": primary})]
    assert events[-1].event == "step_end"


@pytest.mark.asyncio
async def test_step2_query_error_falls_back_to_single_clone(monkeypatch):
    async def get_edge(_):
        return {"source_sf": 1, "target_sf": 2, "rel_type": "R", "rel_props": {}}

    async def get_node(node_sf):
        if node_sf == 1:
            return {"props": {"ontoL_db_dynamic_source": json.dumps({
                "db_source": {"db_code": "sample"}, "multi_instance": {"multi": "true"},
            })}}
        return {"props": {}}

    async def query(_):
        raise ValueError("database unavailable")

    async def clone_node(node_sf, _):
        return node_sf + 10

    async def no_clone(*_, **__):
        return 99

    async def no_existing(*_):
        return None

    monkeypatch.setattr(step2_clone, "get_edge_by_snowflake_id", get_edge)
    monkeypatch.setattr(step2_clone, "get_node", get_node)
    monkeypatch.setattr(step2_clone, "_query_dynamic_source", query)
    monkeypatch.setattr(step2_clone, "clone_node", clone_node)
    monkeypatch.setattr(step2_clone, "clone_edge", no_clone)
    monkeypatch.setattr(step2_clone, "get_clone_snowflake_id_by_source_id", no_existing)
    events = [event async for event in step2_clone.chain_clone_and_relink(
        [{"snowflake_id": 1}], [{"snowflake_id": 3}], "copy-1")]
    assert any("预查询失败" in event.message for event in events)
    assert events[-1].event == "step_end"


@pytest.mark.asyncio
async def test_precloned_multi_node_reuses_rows_without_second_query(monkeypatch):
    async def existing(_copy_version, _source_id):
        return [11, 12]

    async def unexpected_query(_):
        raise AssertionError("already mapped rows must not be queried again")

    monkeypatch.setattr(graph_ops, "get_clones_by_source_id", existing)
    monkeypatch.setattr(graph_ops, "_query_dynamic_source", unexpected_query)
    props = {
        "source_id": 1,
        "ontoL_db_dynamic_source": json.dumps({"multi_instance": {"multi": "true"}}),
        "ontoL_db_dynamic_source_val": json.dumps({"id": 1}),
    }
    assert await graph_ops.dynamic_replicate_node(11, props, "copy-1", reuse_precloned=True) == [11, 12]


@pytest.mark.asyncio
async def test_reinfer_refreshes_previously_mapped_row(monkeypatch):
    queried = []
    updated = []

    async def query(_):
        queried.append(True)
        return ([{"name": "new"}], None)

    async def update(_copy_sf, props, **_kwargs):
        updated.append(props)

    monkeypatch.setattr(graph_ops, "_query_dynamic_source", query)
    monkeypatch.setattr(graph_ops, "update_node_props", update)
    props = {
        "source_id": 1,
        "ontoL_db_dynamic_source": json.dumps({"multi_instance": {"multi": "true"}}),
        "ontoL_db_dynamic_source_val": json.dumps({"name": "old"}),
    }
    assert await graph_ops.dynamic_replicate_node(11, props, "copy-1") == [11]
    assert queried == [True]
    assert updated[0]["name"] == "new"


@pytest.mark.asyncio
async def test_runtime_follow_connects_distinct_downstream_copies(monkeypatch):
    source_config = json.dumps({"multi_instance": {"multi": "true", "follow": "true"}})
    copies = {
        11: {"source_id": 1, "name": "source-a", "ontoL_db_dynamic_source": source_config},
        12: {"source_id": 1, "name": "source-b", "ontoL_db_dynamic_source": source_config},
        21: {"source_id": 2, "name": "target-a"},
        22: {"source_id": 2, "name": "target-b"},
    }
    edges = []

    async def clone_by_sf(_version, copy_sf):
        return {"props": copies[copy_sf]}

    async def original_edge(_):
        return {"source_sf": 1, "target_sf": 2, "rel_type": "R", "rel_props": {}}

    async def replicate(copy_sf, _props, _version, **_kwargs):
        return [11, 12] if copy_sf == 11 else [copy_sf]

    async def original_node(_):
        return {"props": {"name": "target"}}

    async def existing(_version, source_sf):
        return [21, 22] if source_sf == 2 else [11, 12]

    async def clone_edge(src, dst, *_args, **_kwargs):
        edges.append((src, dst))
        return 31

    async def no_op(*_args, **_kwargs):
        return None

    async def edge_ok(*_args, **_kwargs):
        return True, {}

    async def unexpected_clone(*_args, **_kwargs):
        raise AssertionError("precloned follow targets should be reused")

    monkeypatch.setattr(step3_reason, "get_clone_by_snowflake_id", clone_by_sf)
    monkeypatch.setattr(step3_reason, "get_edge_by_snowflake_id", original_edge)
    monkeypatch.setattr(step3_reason, "dynamic_replicate_node", replicate)
    monkeypatch.setattr(step3_reason, "update_node_props", no_op)
    monkeypatch.setattr(step3_reason, "_flushImpactFields", no_op)
    monkeypatch.setattr(step3_reason, "_evaluate_edge", edge_ok)
    monkeypatch.setattr(graph_ops, "get_node", original_node)
    monkeypatch.setattr(graph_ops, "get_clones_by_source_id", existing)
    monkeypatch.setattr(graph_ops, "clone_edge", clone_edge)
    monkeypatch.setattr(graph_ops, "force_clone_node", unexpected_clone)

    events = [event async for event in step3_reason.chain_step2_reason(11, "copy-1", 0.5, [3])]
    assert edges == [(11, 21), (12, 22)]
    assert len([event for event in events if event.event == "edge_card"]) == 2
