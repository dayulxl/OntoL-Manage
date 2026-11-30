"""Regression coverage for domain entity parent relation semantics."""

from pathlib import Path
from uuid import uuid4

import pytest


def test_relation_type_is_required_and_rejects_unknown_values():
    from common.contracts.domain_parent_relation import validate_domain_parent_relation_type

    assert validate_domain_parent_relation_type("R_CONTAINS") == "R_CONTAINS"
    for value in (None, "  ", " R_CONTAINS ", "R_TRIGGERS"):
        with pytest.raises(ValueError, match="domain_parent_relation_type"):
            validate_domain_parent_relation_type(value)


def test_domain_create_rejects_missing_parent_relation_type():
    from business.domain_model import domain_service

    with pytest.raises(ValueError, match="domain_parent_relation_type"):
        domain_service.create_domain({"name": "合同", "code": "CONTRACT"})


def test_domain_upsert_rejects_missing_parent_relation_type():
    from business.domain_model import domain_service

    with pytest.raises(ValueError, match="domain_parent_relation_type"):
        domain_service.upsert_domain({"name": "合同", "code": "CONTRACT"})


def test_raw_domain_insert_rejects_missing_parent_relation_type():
    from infrastructure.db.ontology_repo import insert_domain_model

    with pytest.raises(ValueError, match="domain_parent_relation_type"):
        insert_domain_model({"name": "合同", "code": "CONTRACT"})


def test_containment_parent_does_not_supply_inherited_fields(monkeypatch):
    from business import ontology

    types = {
        "project": {
            "name": "项目", "parent_id": None, "parent_relation_type": "R_SUBCLASS_OF",
            "fields": [{"code": "project_code"}],
        },
        "contract": {
            "name": "合同", "parent_id": "project", "parent_relation_type": "R_CONTAINS",
            "fields": [{"code": "contract_no"}],
        },
    }
    monkeypatch.setattr(ontology, "load_domain_types", lambda: types)

    fields = ontology.get_domain_inherited_fields("contract")

    assert set(fields) == {"contract_no"}


def test_subclass_parent_still_supplies_inherited_fields(monkeypatch):
    from business import ontology

    types = {
        "base": {
            "name": "基础合同", "parent_id": None, "parent_relation_type": "R_SUBCLASS_OF",
            "fields": [{"code": "base_code"}],
        },
        "special": {
            "name": "专项合同", "parent_id": "base", "parent_relation_type": "R_SUBCLASS_OF",
            "fields": [{"code": "special_code"}],
        },
    }
    monkeypatch.setattr(ontology, "load_domain_types", lambda: types)

    fields = ontology.get_domain_inherited_fields("special")

    assert set(fields) == {"base_code", "special_code"}


@pytest.mark.asyncio
async def test_graph_generation_orients_containment_from_parent_to_child(monkeypatch):
    from business.domain_model import domain_service
    from business import ontology
    from business.domain_model import feature_model
    from business.reasoning.forward_reason import graph_ops

    domain_types = {
        "project": {"name": "项目", "parent_id": None, "parent_relation_type": "R_SUBCLASS_OF", "ontol_model_id": "M_ENTITY"},
        "contract": {"name": "合同", "parent_id": "project", "parent_relation_type": "R_CONTAINS", "ontol_model_id": "M_ENTITY"},
        "payment": {"name": "付款记录", "parent_id": "contract", "parent_relation_type": "R_CONTAINS", "ontol_model_id": "M_ENTITY"},
    }
    edges = []

    monkeypatch.setattr(ontology, "load_domain_types", lambda force_refresh=False: domain_types)
    monkeypatch.setattr(ontology, "get_inherited_fields", lambda _: {})
    monkeypatch.setattr(ontology, "get_domain_inherited_fields", lambda _: {})
    monkeypatch.setattr(domain_service, "get_domain", lambda domain_id: {"code": domain_id.upper()})
    monkeypatch.setattr(feature_model, "list_all_features", lambda: [])
    monkeypatch.setattr(feature_model, "list_feature_attrs", lambda _: [])

    async def upsert_node(*_args):
        return True

    async def upsert_edge(source_id, subject_id, object_id, relation_type, _props):
        edges.append((source_id, subject_id, object_id, relation_type))
        return True

    async def delete_edge(*_args):
        return False

    async def delete_stale(*_args):
        return 0

    monkeypatch.setattr(graph_ops, "upsert_generated_base_node", upsert_node)
    monkeypatch.setattr(graph_ops, "upsert_generated_base_edge", upsert_edge)
    monkeypatch.setattr(graph_ops, "delete_generated_base_edge", delete_edge)
    monkeypatch.setattr(graph_ops, "delete_stale_generated_base_edges", delete_stale)

    await domain_service._generate_ontology_graph()

    assert edges == [
        ("domain-parent:contract", "project", "contract", "R_CONTAINS"),
        ("domain-parent:payment", "contract", "payment", "R_CONTAINS"),
    ]


def test_domain_create_persists_explicit_parent_relation_type(monkeypatch):
    from business.domain_model import domain_service

    inserted = []
    monkeypatch.setattr(
        domain_service, "get_domain",
        lambda domain_id: {"id": domain_id, "ontol_model_id": "M_ENTITY"},
    )
    monkeypatch.setattr(domain_service, "new_id", lambda: "contract")
    monkeypatch.setattr(
        domain_service, "_domain_repo",
        type("Repo", (), {"insert_sync": lambda _, row: inserted.append(row)})(),
    )
    monkeypatch.setattr(domain_service, "sync_preset_fields_from_ontology", lambda *args: 0)
    monkeypatch.setattr(domain_service, "_clear_cache", lambda: None)

    domain_service.create_domain({
        "name": "合同", "code": "CONTRACT", "domain_parent_id": "project",
        "domain_parent_relation_type": "R_CONTAINS",
    })

    assert inserted[0]["domain_parent_relation_type"] == "R_CONTAINS"


def test_domain_update_rejects_unknown_parent_relation_type(monkeypatch):
    from business.domain_model import domain_service

    monkeypatch.setattr(domain_service, "get_domain", lambda _: {"id": "contract"})

    with pytest.raises(ValueError, match="domain_parent_relation_type"):
        domain_service.update_domain("contract", {"domain_parent_relation_type": "R_TRIGGERS"})


def test_domain_update_requires_relation_type_when_parent_changes(monkeypatch):
    from business.domain_model import domain_service

    monkeypatch.setattr(domain_service, "get_domain", lambda _: {"id": "contract"})

    with pytest.raises(ValueError, match="domain_parent_relation_type"):
        domain_service.update_domain("contract", {"domain_parent_id": "project"})


def test_parent_relation_schema_upgrade_preserves_existing_data(monkeypatch):
    import asyncio
    import sqlite3
    from infrastructure.db import sqlite_db

    test_dir = Path(__file__).resolve().parents[1] / ".pytest-domain-parent-relation"
    test_dir.mkdir(exist_ok=True)
    test_id = uuid4().hex
    db_path = test_dir / f"{test_id}.db"
    sys_db_path = test_dir / f"{test_id}-sys.db"
    monkeypatch.setattr(sqlite_db, "SYS_DB_PATH", sys_db_path)
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE ontol_domain_model (
            id TEXT PRIMARY KEY, name TEXT NOT NULL DEFAULT '', code TEXT NOT NULL DEFAULT '',
            domain_parent_id TEXT NOT NULL DEFAULT '',
            domain_parent_relation_type TEXT NOT NULL DEFAULT 'R_SUBCLASS_OF',
            domain_level INTEGER NOT NULL DEFAULT 0, domain_description TEXT,
            create_time TEXT NOT NULL DEFAULT '', create_user TEXT NOT NULL DEFAULT '',
            update_time TEXT NOT NULL DEFAULT '', update_user TEXT NOT NULL DEFAULT '',
            delete_flag TEXT NOT NULL DEFAULT '0', is_system TEXT NOT NULL DEFAULT '0',
            domain_synonym TEXT, ontol_model_id TEXT,
            query_variant TEXT, db_dynamic_source TEXT NOT NULL DEFAULT '',
            version INTEGER NOT NULL DEFAULT 1
        )
    """)
    conn.execute(
        "INSERT INTO ontol_domain_model (id, name, code, domain_parent_id, domain_parent_relation_type) "
        "VALUES ('contract', '合同', 'CONTRACT', 'project', 'R_CONTAINS')"
    )
    conn.commit()
    conn.close()

    try:
        asyncio.run(sqlite_db.create_sqlite_db(str(db_path)))

        conn = sqlite3.connect(db_path)
        relation_column = next(
            row for row in conn.execute("PRAGMA table_info('ontol_domain_model')") if row[1] == "domain_parent_relation_type"
        )
        assert relation_column[3] == 1
        assert relation_column[4] is None
        assert conn.execute("SELECT domain_parent_relation_type FROM ontol_domain_model WHERE id='contract'").fetchone()[0] == "R_CONTAINS"
        assert conn.execute("SELECT query_variant FROM ontol_domain_model WHERE id='contract'").fetchone()[0] is None

        conn.execute("UPDATE ontol_domain_model SET domain_parent_relation_type='R_SUBCLASS_OF' WHERE id='contract'")
        conn.commit()
        conn.close()

        # 模拟完整重启：关闭本轮启动创建的两个 SQLite 连接后再初始化。
        sqlite_db._conn._conn.close()
        sqlite_db._pool._conn._conn.close()
        sqlite_db._conn = None
        sqlite_db._pool = None

        rebuild_calls = []
        rebuild = sqlite_db._rebuild_domain_model_parent_relation_contract

        def record_unexpected_rebuild(connection):
            rebuild_calls.append(connection)
            return rebuild(connection)

        monkeypatch.setattr(
            sqlite_db,
            "_rebuild_domain_model_parent_relation_contract",
            record_unexpected_rebuild,
        )
        asyncio.run(sqlite_db.create_sqlite_db(str(db_path)))
        assert rebuild_calls == []

        conn = sqlite3.connect(db_path)
        assert conn.execute("SELECT domain_parent_relation_type FROM ontol_domain_model WHERE id='contract'").fetchone()[0] == "R_SUBCLASS_OF"
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute("INSERT INTO ontol_domain_model (id, name, code) VALUES ('payment', '付款', 'PAYMENT')")
        conn.close()
    finally:
        if sqlite_db._conn is not None:
            sqlite_db._conn._conn.close()
        if sqlite_db._pool is not None:
            sqlite_db._pool._conn._conn.close()
        for candidate in (db_path, sys_db_path):
            candidate.unlink(missing_ok=True)
            candidate.with_suffix(candidate.suffix + "-wal").unlink(missing_ok=True)
            candidate.with_suffix(candidate.suffix + "-shm").unlink(missing_ok=True)


def test_parent_relation_schema_upgrade_keeps_child_foreign_key_target():
    import sqlite3
    from infrastructure.db.sqlite_db import _rebuild_domain_model_parent_relation_contract

    conn = sqlite3.connect(":memory:")
    conn.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE ontol_domain_model (
            id TEXT PRIMARY KEY, name TEXT NOT NULL DEFAULT '', code TEXT NOT NULL DEFAULT '',
            domain_parent_id TEXT, domain_parent_relation_type TEXT NOT NULL DEFAULT 'R_SUBCLASS_OF',
            domain_level INTEGER NOT NULL DEFAULT 0, domain_description TEXT,
            create_time TEXT NOT NULL DEFAULT '', create_user TEXT NOT NULL DEFAULT '',
            update_time TEXT NOT NULL DEFAULT '', update_user TEXT NOT NULL DEFAULT '',
            delete_flag TEXT NOT NULL DEFAULT '0', is_system TEXT NOT NULL DEFAULT '0',
            domain_synonym TEXT, ontol_model_id TEXT, query_variant TEXT,
            db_dynamic_source TEXT NOT NULL DEFAULT '', version INTEGER NOT NULL DEFAULT 1
        );
        CREATE TABLE ontol_domain_attr (
            id TEXT PRIMARY KEY,
            domain_model_id TEXT NOT NULL,
            FOREIGN KEY (domain_model_id) REFERENCES ontol_domain_model(id) ON DELETE CASCADE
        );
        INSERT INTO ontol_domain_model (id, name, code, domain_parent_relation_type)
        VALUES ('contract', '合同', 'CONTRACT', 'R_CONTAINS');
        INSERT INTO ontol_domain_attr (id, domain_model_id) VALUES ('field', 'contract');
    """)
    conn.execute("ALTER TABLE ontol_domain_model ADD COLUMN custom_label TEXT")
    conn.execute("UPDATE ontol_domain_model SET custom_label='preserved' WHERE id='contract'")
    conn.execute("CREATE INDEX idx_odm_custom_label ON ontol_domain_model(custom_label)")
    conn.execute("""
        CREATE TRIGGER trg_odm_custom_label
        AFTER UPDATE OF custom_label ON ontol_domain_model
        BEGIN SELECT 1; END
    """)
    conn.commit()

    _rebuild_domain_model_parent_relation_contract(conn)

    foreign_key = conn.execute("PRAGMA foreign_key_list('ontol_domain_attr')").fetchone()
    assert foreign_key[2] == "ontol_domain_model"
    assert conn.execute("SELECT domain_model_id FROM ontol_domain_attr WHERE id='field'").fetchone()[0] == "contract"
    assert conn.execute("SELECT custom_label FROM ontol_domain_model WHERE id='contract'").fetchone()[0] == "preserved"
    schema_objects = {
        row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type IN ('index', 'trigger') AND tbl_name='ontol_domain_model'"
        )
    }
    assert {"idx_odm_custom_label", "trg_odm_custom_label"} <= schema_objects
