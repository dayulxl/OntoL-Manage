import json
import sqlite3

import pytest

from business.datamanage import api_dynamic_source, dynamic_api_executor
from business.reasoning.forward_reason import graph_ops
from infrastructure.db import sqlite_db


@pytest.mark.asyncio
async def test_api_source_uses_api_sim_shorthand(monkeypatch):
    calls = []

    async def execute(code, params):
        calls.append((code, params))
        return [{"name": "合同A", "id": 12}]

    monkeypatch.setattr(api_dynamic_source, "execute_dynamic_api", execute)
    props = {
        "ontoL_api_dynamic_source": json.dumps({
            "api_source": {"api_code": "contract_lookup", "api_name": "合同接口"},
            "props": {"contract_name": "name"},
            "multi_instance": {"multi": "true", "follow": "true"},
        }),
        "api_sim": json.dumps({"id": 12}),
    }
    changes = await graph_ops.resolve_api_dynamic_source(props)
    assert calls == [("contract_lookup", {"id": 12})]
    assert changes["contract_name"] == "合同A"
    assert "id" not in changes
    assert json.loads(changes["ontoL_api_dynamic_source_val"])[0]["id"] == 12
    assert graph_ops.parse_multi_instance(props, "api_dynamic_source") == (True, True)


@pytest.mark.asyncio
async def test_api_source_explicit_params_and_empty_mapping(monkeypatch):
    async def execute(code, params):
        assert (code, params) == ("lookup", {"id": 12, "label": "合同-12"})
        return [{"name": "合同A"}]

    monkeypatch.setattr(api_dynamic_source, "execute_dynamic_api", execute)
    props = {"id": 12, "ontoL_api_dynamic_source": json.dumps({
        "api_source": {"api_code": "lookup", "api_params": {"id": ":id", "label": "合同-:id"}},
        "props": {},
    })}
    changes = await graph_ops.resolve_api_dynamic_source(props)
    assert list(changes) == ["ontoL_api_dynamic_source_val"]


@pytest.mark.asyncio
async def test_api_source_rejects_ambiguous_params(monkeypatch):
    props = {"api_sim": {"id": 12}, "ontoL_api_dynamic_source": {
        "api_source": {"api_code": "lookup", "api_params": {"id": 13}},
    }}
    with pytest.raises(ValueError, match="不能同时配置"):
        await api_dynamic_source.query_api_dynamic_source(props)


@pytest.mark.asyncio
async def test_api_multi_instance_writes_own_result_and_preserves_db_values(monkeypatch):
    updates = []
    created = []

    async def query(_):
        return ([{"name": "A"}, {"name": "B"}], {"contract_name": "name"})

    async def get_node(_):
        return {"props": {"name": "original"}}

    async def update(sf, changes, **_):
        updates.append((sf, changes))

    async def create(_, props):
        created.append(props)
        return 21

    monkeypatch.setattr(api_dynamic_source, "query_api_dynamic_source", query)
    monkeypatch.setattr(graph_ops, "get_node", get_node)
    monkeypatch.setattr(graph_ops, "update_node_props", update)
    monkeypatch.setattr(graph_ops, "_build_clone_props", lambda *_: {"snowflake_id": 21})
    monkeypatch.setattr(graph_ops, "_create_clone_node", create)

    props = {"source_id": 1, "ontoL_db_dynamic_source_val": '[{"name":"DB"}]',
             "ontoL_api_dynamic_source": json.dumps({"multi_instance": {"multi": "true"}})}
    assert await graph_ops.api_replicate_node(11, props, "copy-1") == [11, 21]
    assert updates[0][1]["contract_name"] == "A"
    assert created[0]["contract_name"] == "B"
    assert created[0]["ontoL_db_dynamic_source_val"] == '[{"name":"DB"}]'
    assert json.loads(created[0]["ontoL_api_dynamic_source_val"])["name"] == "B"


@pytest.mark.asyncio
async def test_db_source_rejects_nested_dynamic_api():
    props = {"ontoL_db_dynamic_source": json.dumps({
        "dynamic-api": {"api_code": "legacy", "api_params": "id=:id"},
    }), "id": 12}
    with pytest.raises(ValueError, match="ontoL_api_dynamic_source"):
        await graph_ops.resolve_dynamic_source(props)


@pytest.mark.asyncio
async def test_db_sim_shorthand_rejects_old_primary(monkeypatch):
    from business.datamanage import datasource_executor

    calls = []

    async def execute(code, params, db_name):
        calls.append((code, params, db_name))
        return [{"name": "new"}]

    monkeypatch.setattr(datasource_executor, "execute_datasource_sim_query", execute)
    config = json.dumps({"db_source": {"db_code": "sample"}})
    props = {"ontoL_db_dynamic_source": config, "db_sim": {"table": "entity", "id": 2}}
    assert (await graph_ops.resolve_dynamic_source(props))["name"] == "new"
    old = {"ontoL_db_dynamic_source": config, "Primary": {"table": "entity", "id": 1}}
    with pytest.raises(ValueError, match="db_sim"):
        await graph_ops.resolve_dynamic_source(old)
    assert calls == [("sample", {"table": "entity", "id": 2}, None)]


def test_api_executor_encodes_primary_query_params(monkeypatch):
    called = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def read(self):
            return b'[]'

    def open_url(request, timeout):
        called.append((request.full_url, timeout))
        return Response()

    monkeypatch.setattr(dynamic_api_executor.urllib.request, "urlopen", open_url)
    assert dynamic_api_executor._http_get("https://example.test/api", {"name": "A&B"}, 1000) == []
    assert called == [("https://example.test/api?name=A%26B", 1.0)]


def test_api_executor_serializes_post_json(monkeypatch):
    requests = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def read(self):
            return b'[{"ok":true}]'

    def open_url(request, timeout):
        requests.append((request, timeout))
        return Response()

    monkeypatch.setattr(dynamic_api_executor.urllib.request, "urlopen", open_url)
    rows = dynamic_api_executor._http_post("https://example.test/api", {"name": "合同A"}, "00", 2000)
    assert rows == [{"ok": True}]
    assert json.loads(requests[0][0].data) == {"name": "合同A"}
    assert requests[0][0].get_header("Content-type") == "application/json"


@pytest.mark.asyncio
async def test_api_sim_rejects_array():
    props = {"api_sim": [1, 2], "ontoL_api_dynamic_source": {
        "api_source": {"api_code": "lookup"},
    }}
    with pytest.raises(ValueError, match="必须是 JSON 对象"):
        await api_dynamic_source.query_api_dynamic_source(props)


@pytest.mark.asyncio
async def test_api_source_rejects_non_object_response_rows(monkeypatch):
    async def execute(*_):
        return ["unexpected"]

    monkeypatch.setattr(api_dynamic_source, "execute_dynamic_api", execute)
    props = {"ontoL_api_dynamic_source": {"api_source": {"api_code": "lookup"}}}
    with pytest.raises(ValueError, match="每一项必须是 JSON 对象"):
        await api_dynamic_source.query_api_dynamic_source(props)


@pytest.mark.asyncio
async def test_api_mapping_error_names_api_source(monkeypatch):
    async def execute(*_):
        return [{"name": "A"}]

    monkeypatch.setattr(api_dynamic_source, "execute_dynamic_api", execute)
    props = {"ontoL_api_dynamic_source": {
        "api_source": {"api_code": "lookup"}, "props": {"snowflake_id": "name"},
    }}
    with pytest.raises(ValueError, match="api_dynamic_source.props"):
        await graph_ops.resolve_api_dynamic_source(props)


@pytest.mark.asyncio
async def test_db_and_api_sources_keep_separate_results(monkeypatch):
    from business.datamanage import datasource_executor

    async def query_db(*_):
        return [{"contract_id": 12}]

    async def query_api(code, params):
        assert (code, params) == ("lookup", {"id": 12})
        return [{"status": "MATCHED"}]

    monkeypatch.setattr(datasource_executor, "execute_datasource_sim_query", query_db)
    monkeypatch.setattr(api_dynamic_source, "execute_dynamic_api", query_api)
    props = {
        "ontoL_db_dynamic_source": {"db_source": {"db_code": "contracts"}},
        "db_sim": {"table": "contracts", "id": 12},
        "ontoL_api_dynamic_source": {
            "api_source": {"api_code": "lookup", "api_params": {"id": ":contract_id"}},
        },
    }
    await graph_ops.resolve_dynamic_source(props)
    await graph_ops.resolve_api_dynamic_source(props)
    assert props["contract_id"] == 12
    assert props["status"] == "MATCHED"
    assert json.loads(props["ontoL_db_dynamic_source_val"]) == [{"contract_id": 12}]
    assert json.loads(props["ontoL_api_dynamic_source_val"]) == [{"status": "MATCHED"}]


def test_root_api_fields_are_idempotent(tmp_path, monkeypatch):
    conn = sqlite_db._Conn(str(tmp_path / "model.db"))
    conn._exec("CREATE TABLE ontol_model (id TEXT PRIMARY KEY, delete_flag TEXT)")
    conn._exec("INSERT INTO ontol_model VALUES ('M_ROOT','0')")
    conn._exec("CREATE TABLE ontol_model_attr (id TEXT PRIMARY KEY, ontol_model_id TEXT, "
               "name TEXT, code TEXT, attr_data_type TEXT, attr_length TEXT, attr_required TEXT, "
               "attr_default_value TEXT, attr_example_value TEXT, attr_is_system TEXT, "
               "attr_order INTEGER, attr_desc TEXT, attr_format TEXT, attr_mapping TEXT, "
               "create_user TEXT, delete_flag TEXT)")
    conn._exec("CREATE TABLE ontol_feature_model (id TEXT PRIMARY KEY, delete_flag TEXT)")
    conn._exec("INSERT INTO ontol_feature_model VALUES ('feature-a','0')")
    conn._exec("CREATE TABLE ontol_feature_attr (id TEXT PRIMARY KEY, feature_model_id TEXT, "
               "name TEXT, code TEXT, attr_data_type TEXT, attr_length TEXT, attr_required TEXT, "
               "attr_default_value TEXT, attr_is_system TEXT, attr_order INTEGER, "
               "attr_desc TEXT, attr_format TEXT, create_user TEXT, delete_flag TEXT)")
    monkeypatch.setattr(sqlite_db, "_conn", conn)
    sqlite_db._ensure_api_dynamic_source_fields()
    sqlite_db._ensure_api_dynamic_source_fields()
    with sqlite3.connect(tmp_path / "model.db") as check:
        rows = check.execute("SELECT code, attr_format FROM ontol_model_attr ORDER BY attr_order").fetchall()
        feature_rows = check.execute("SELECT code, attr_format FROM ontol_feature_attr ORDER BY attr_order").fetchall()
    assert rows == [("ontoL_api_dynamic_source", "api_dynamic_source"),
                    ("ontoL_api_dynamic_source_val", "0")]
    assert feature_rows == rows
