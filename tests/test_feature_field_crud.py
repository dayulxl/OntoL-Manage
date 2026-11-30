import pytest
import sqlite3
from fastapi import HTTPException


@pytest.fixture
def feature_fields(monkeypatch):
    from business.domain_model import feature_model

    class FeatureAttrRepo:
        def __init__(self):
            self.rows = {}

        def list_rows_sync(self, *, where, limit=200, offset=0, order_by=None):
            return [row for row in self.rows.values() if row.get("delete_flag", "0") == "0"
                    and all(row.get(key) == value for key, value in where.items())][offset:offset + limit]

        def get_by_id_sync(self, field_id):
            row = self.rows.get(field_id)
            return row if row and row.get("delete_flag", "0") == "0" else None

        def insert_sync(self, data):
            self.rows[data["id"]] = dict(data)
            return data

        def update_sync(self, field_id, data):
            self.rows[field_id].update(data)
            return True

        def delete_sync(self, field_id, *, soft=True):
            self.rows[field_id]["delete_flag"] = "1"
            return True

    repo = FeatureAttrRepo()
    monkeypatch.setattr(feature_model, "_feature_attr_repo", repo)
    monkeypatch.setattr(feature_model, "_require_feature", lambda _: {"id": "feature-1"})
    monkeypatch.setattr(feature_model, "_bump_feature_version", lambda _: None)
    monkeypatch.setattr(feature_model, "_clear_cache", lambda: None)
    monkeypatch.setattr(feature_model, "new_id", lambda: "field-1")
    return feature_model, repo


def test_custom_feature_field_create_update_delete_with_metadata(feature_fields):
    service, repo = feature_fields

    field_id = service.create_feature_attr("feature-1", {
        "name": "风险等级", "code": "risk_level", "data_type": "01",
        "length": "16", "digit": "2", "is_only": "1", "format": "status",
        "required": "1", "default": "0", "description": "合同风险评分",
        "check": "risk_level>0", "check_val": "true", "check_msg": "风险等级需为正数",
    })
    assert repo.rows[field_id]["attr_data_type"] == "01"
    assert repo.rows[field_id]["attr_required"] == "1"
    assert repo.rows[field_id]["attr_length"] == "16"
    assert repo.rows[field_id]["attr_format"] == "status"
    assert repo.rows[field_id]["attr_digit"] == "2"
    assert repo.rows[field_id]["attr_is_only"] == "1"
    assert repo.rows[field_id]["check"] == "risk_level>0"
    assert repo.rows[field_id]["check_val"] == "true"
    assert repo.rows[field_id]["check_msg"] == "风险等级需为正数"
    assert repo.rows[field_id]["attr_default_value"] == "0"
    assert repo.rows[field_id]["attr_desc"] == "合同风险评分"

    service.update_feature_attr(field_id, {
        "name": "风险分级", "code": "risk_grade", "data_type": "00",
        "length": "", "digit": "", "is_only": "0", "format": "", "required": "0",
        "default": "低", "description": "人工分级", "check": "", "check_val": "", "check_msg": "",
    }, expected_feature_id="feature-1")
    assert repo.rows[field_id]["name"] == "风险分级"
    assert repo.rows[field_id]["code"] == "risk_grade"
    assert repo.rows[field_id]["attr_data_type"] == "00"
    assert repo.rows[field_id]["attr_desc"] == "人工分级"
    assert repo.rows[field_id]["attr_length"] == ""
    assert repo.rows[field_id]["attr_format"] == "0"
    assert repo.rows[field_id]["attr_digit"] == ""
    assert repo.rows[field_id]["attr_is_only"] == "0"
    assert repo.rows[field_id]["check"] == ""

    service.delete_feature_attr(field_id, expected_feature_id="feature-1")
    assert service.list_feature_attrs("feature-1") == []


def test_custom_feature_field_rejects_duplicate_and_reserved_codes(feature_fields):
    service, repo = feature_fields
    repo.rows["other"] = {"id": "other", "feature_model_id": "feature-1", "code": "risk_level"}

    with pytest.raises(ValueError, match="已存在"):
        service.create_feature_attr("feature-1", {"name": "重复", "code": "risk_level"})
    with pytest.raises(ValueError, match="前缀保留"):
        service.create_feature_attr("feature-1", {"name": "伪系统字段", "code": "ontoL_fake"})
    with pytest.raises(ValueError, match="不支持的字段类型"):
        service.create_feature_attr("feature-1", {"name": "无效类型", "code": "bad_type", "data_type": "BAD"})
    with pytest.raises(ValueError, match="正整数"):
        service.create_feature_attr("feature-1", {"name": "无效长度", "code": "bad_length", "length": "0"})
    with pytest.raises(ValueError, match="非负整数"):
        service.create_feature_attr("feature-1", {"name": "无效小数位", "code": "bad_digit", "digit": "-1"})


def test_model_field_body_keeps_full_datetime_format_and_checks():
    from gateway.routes.ontology_routes import OntolModelAttrCreateBody

    body = OntolModelAttrCreateBody(
        id="placeholder", name="校验时间", code="validation_time",
        attr_format="YYYY-MM-DD HH:mm:ss", check="validation_time != null",
        check_val="true", check_msg="需要校验时间",
    )
    data = body.model_dump(exclude_none=True)
    assert data["attr_format"] == "YYYY-MM-DD HH:mm:ss"
    assert (data["check"], data["check_val"], data["check_msg"]) == (
        "validation_time != null", "true", "需要校验时间"
    )


def test_model_field_batch_write_and_clear_check(monkeypatch, tmp_path):
    from infrastructure.db import ontology_repo
    from infrastructure.db.drivers.sqlite_driver import SQLiteDriver

    path = tmp_path / "model-fields.db"
    with sqlite3.connect(path) as conn:
        conn.execute("""
            CREATE TABLE ontol_model_attr (
                id TEXT, ontol_model_id TEXT, name TEXT, code TEXT,
                attr_data_type TEXT, attr_length TEXT, attr_required TEXT,
                attr_is_only TEXT, attr_default_value TEXT, attr_desc TEXT,
                attr_format TEXT, "check" TEXT, check_val TEXT, check_msg TEXT,
                attr_is_system TEXT, attr_mapping TEXT, create_time TEXT,
                delete_flag TEXT
            )
        """)
    monkeypatch.setattr(ontology_repo, "get_driver", lambda: SQLiteDriver(str(path)))

    assert ontology_repo.batch_insert_attrs([{
        "code": "validation_time", "format": "YYYY-MM-DD HH:mm:ss",
        "check": "present", "check_val": "true", "check_msg": "必须填写",
    }], "M_TEST") == 1
    assert ontology_repo.update_attr_by_code(
        "M_TEST", "validation_time", {"check": "", "check_msg": ""}
    )
    with sqlite3.connect(path) as conn:
        row = conn.execute(
            'SELECT attr_format, "check", check_val, check_msg FROM ontol_model_attr'
        ).fetchone()
    assert row == ("YYYY-MM-DD HH:mm:ss", "", "true", "")


@pytest.mark.asyncio
async def test_model_field_routes_reject_foreign_or_missing_owner():
    from gateway.routes.ontology_routes import (
        OntolModelAttrCreateBody, OntolModelAttrUpdateBody,
        create_model_attr, update_model_attr, delete_model_attr,
    )

    class AttrRepo:
        async def get_by_id(self, _):
            return {"id": "field-1", "ontol_model_id": "other-model", "code": "custom"}

        async def update(self, *_):
            raise AssertionError("foreign field must not be updated")

        async def delete(self, *_):
            raise AssertionError("foreign field must not be deleted")

    class ModelRepo:
        async def get_by_id(self, _):
            return None

    class Repo:
        attr = AttrRepo()
        model = ModelRepo()

    with pytest.raises(HTTPException) as update_error:
        await update_model_attr("model-1", "field-1", OntolModelAttrUpdateBody(name="new"), Repo())
    assert update_error.value.status_code == 404

    with pytest.raises(HTTPException) as delete_error:
        await delete_model_attr("model-1", "field-1", Repo())
    assert delete_error.value.status_code == 404

    with pytest.raises(HTTPException) as create_error:
        await create_model_attr("missing-model", OntolModelAttrCreateBody(
            id="placeholder", name="新字段", code="new_field"
        ), Repo())
    assert create_error.value.status_code == 404


def test_system_feature_field_cannot_be_renamed_or_deleted(feature_fields):
    service, repo = feature_fields
    repo.rows["system"] = {
        "id": "system", "feature_model_id": "feature-1", "code": "ontoL_status",
        "attr_default_value": "",
    }

    with pytest.raises(PermissionError, match="仅默认值"):
        service.update_feature_attr("system", {"name": "覆盖", "default": "1"}, expected_feature_id="feature-1")
    service.update_feature_attr("system", {"default": "1"}, expected_feature_id="feature-1")
    assert repo.rows["system"]["attr_default_value"] == "1"
    with pytest.raises(PermissionError, match="不可删除"):
        service.delete_feature_attr("system", expected_feature_id="feature-1")


def test_feature_fields_are_not_truncated_after_first_page(feature_fields):
    service, repo = feature_fields
    for index in range(201):
        repo.rows[str(index)] = {
            "id": str(index), "feature_model_id": "feature-1", "code": f"field_{index}",
        }

    assert len(service.list_feature_attrs("feature-1")) == 201


def test_feature_models_are_not_truncated_after_first_page(monkeypatch):
    from business.domain_model import feature_model

    rows = [{"id": str(index)} for index in range(501)]
    monkeypatch.setattr(
        feature_model, "list_features",
        lambda **kwargs: rows[kwargs["offset"]:kwargs["offset"] + kwargs["limit"]],
    )

    assert len(feature_model.list_all_features()) == 501


@pytest.fixture
def cascade_features(monkeypatch, tmp_path):
    from business.domain_model import feature_model
    from infrastructure.db.base_repo import BaseRepository
    from infrastructure.db.drivers.sqlite_driver import SQLiteDriver

    path = tmp_path / "feature-cascade.db"
    with sqlite3.connect(path) as conn:
        conn.executescript("""
            CREATE TABLE ontol_feature_model (
                id TEXT PRIMARY KEY, feature_parent_id TEXT, feature_level INTEGER,
                delete_flag TEXT
            );
            CREATE TABLE ontol_feature_attr (
                id TEXT PRIMARY KEY, feature_model_id TEXT, delete_flag TEXT,
                attr_order INTEGER DEFAULT 0, code TEXT
            );
            INSERT INTO ontol_feature_model VALUES
                ('root', '', 0, '0'), ('child', 'root', 1, '0'),
                ('grandchild', 'child', 2, '0'), ('other', '', 0, '0');
            INSERT INTO ontol_feature_attr (id, feature_model_id, delete_flag, code) VALUES
                ('root-field', 'root', '0', 'ontoL_root'),
                ('child-field', 'child', '0', 'ontoL_child'),
                ('grandchild-field', 'grandchild', '0', 'custom'),
                ('other-field', 'other', '0', 'custom');
        """)
    driver = SQLiteDriver(str(path))
    monkeypatch.setattr(feature_model, "get_driver", lambda: driver)
    monkeypatch.setattr(feature_model, "_feature_repo", BaseRepository(
        driver, "ontol_feature_model", pk="id", soft_delete=True,
    ))
    monkeypatch.setattr(feature_model, "_feature_attr_repo", BaseRepository(
        driver, "ontol_feature_attr", pk="id", soft_delete=True,
    ))
    monkeypatch.setattr(feature_model, "_clear_cache", lambda: None)
    return feature_model, path


def test_delete_feature_cascades_to_descendants_and_all_fields(cascade_features):
    service, path = cascade_features

    assert service.delete_feature("root")

    with sqlite3.connect(path) as conn:
        models = dict(conn.execute("SELECT id, delete_flag FROM ontol_feature_model"))
        fields = dict(conn.execute("SELECT id, delete_flag FROM ontol_feature_attr"))
    assert models == {"root": "1", "child": "1", "grandchild": "1", "other": "0"}
    assert fields == {
        "root-field": "1", "child-field": "1", "grandchild-field": "1", "other-field": "0",
    }


def test_delete_feature_rolls_back_fields_and_descendants_on_failure(cascade_features):
    service, path = cascade_features
    with sqlite3.connect(path) as conn:
        conn.execute("""
            CREATE TRIGGER reject_child_delete BEFORE UPDATE OF delete_flag
            ON ontol_feature_model WHEN OLD.id='child'
            BEGIN SELECT RAISE(ABORT, 'reject child'); END
        """)

    with pytest.raises(sqlite3.IntegrityError, match="reject child"):
        service.delete_feature("root")

    with sqlite3.connect(path) as conn:
        assert {row[0] for row in conn.execute(
            "SELECT id FROM ontol_feature_model WHERE delete_flag='1'"
        )} == set()
        assert {row[0] for row in conn.execute(
            "SELECT id FROM ontol_feature_attr WHERE delete_flag='1'"
        )} == set()


def test_feature_type_must_exist(monkeypatch):
    from business.domain_model import feature_model

    class MissingModelDriver:
        def fetchone_sync(self, sql, params):
            assert params == ("M_FAKE",)
            return None

    monkeypatch.setattr(feature_model, "get_driver", lambda: MissingModelDriver())
    with pytest.raises(ValueError, match="本体类型不存在"):
        feature_model._require_feature_ontology_type("M_FAKE")


def test_feature_and_field_save_rolls_back_on_field_failure(monkeypatch, tmp_path):
    from business.domain_model import feature_model
    from infrastructure.db.base_repo import BaseRepository
    from infrastructure.db.drivers.sqlite_driver import SQLiteDriver

    path = tmp_path / "feature.db"
    with sqlite3.connect(path) as conn:
        conn.executescript("""
            CREATE TABLE ontol_feature_model (
                id TEXT PRIMARY KEY, name TEXT, code TEXT, feature_description TEXT,
                version INTEGER, update_time TEXT, delete_flag TEXT
            );
            CREATE TABLE ontol_feature_attr (
                id TEXT PRIMARY KEY, feature_model_id TEXT, name TEXT, code TEXT,
                attr_default_value TEXT CHECK (attr_default_value != 'reject'),
                update_time TEXT, delete_flag TEXT, attr_order INTEGER DEFAULT 0
            );
            INSERT INTO ontol_feature_model VALUES ('feature-1','原名称','feature_code','',1,'','0');
            INSERT INTO ontol_feature_attr (id,feature_model_id,name,code,attr_default_value,update_time,delete_flag)
                VALUES ('a','feature-1','字段A','code_a','old','','0');
            INSERT INTO ontol_feature_attr (id,feature_model_id,name,code,attr_default_value,update_time,delete_flag)
                VALUES ('b','feature-1','字段B','code_b','old','','0');
        """)
    driver = SQLiteDriver(str(path))
    monkeypatch.setattr(feature_model, "get_driver", lambda: driver)
    monkeypatch.setattr(
        feature_model, "_feature_repo",
        BaseRepository(driver, "ontol_feature_model", pk="id", soft_delete=True),
    )
    monkeypatch.setattr(
        feature_model, "_feature_attr_repo",
        BaseRepository(driver, "ontol_feature_attr", pk="id", soft_delete=True),
    )

    with pytest.raises(sqlite3.IntegrityError):
        feature_model.save_feature_with_fields("feature-1", {
            "name": "新名称", "code": "feature_code",
        }, [
            {"id": "a", "changes": {"default": "new"}},
            {"id": "b", "changes": {"default": "reject"}},
        ])

    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT name, version FROM ontol_feature_model").fetchone() == ("原名称", 1)
        assert conn.execute("SELECT attr_default_value FROM ontol_feature_attr WHERE id='a'").fetchone() == ("old",)


def test_feature_creation_rolls_back_when_a_field_fails(monkeypatch, tmp_path):
    from business import ontology
    from business.domain_model import feature_model
    from infrastructure.db.drivers.sqlite_driver import SQLiteDriver

    path = tmp_path / "feature-create.db"
    with sqlite3.connect(path) as conn:
        conn.executescript("""
            CREATE TABLE ontol_feature_model (
                id TEXT PRIMARY KEY, name TEXT, code TEXT, feature_parent_id TEXT,
                feature_level INTEGER, feature_description TEXT, feature_synonym TEXT,
                ontol_domain_model_id TEXT, ontol_model_id TEXT, db_dynamic_source TEXT,
                relation_type TEXT, version INTEGER
            );
            CREATE TABLE ontol_feature_attr (
                id TEXT PRIMARY KEY, feature_model_id TEXT, name TEXT, code TEXT,
                attr_data_type TEXT, attr_default_value TEXT CHECK (attr_default_value != 'reject')
            );
        """)
    driver = SQLiteDriver(str(path))
    ids = iter(["feature-1", "field-a", "field-b"])
    monkeypatch.setattr(feature_model, "get_driver", lambda: driver)
    monkeypatch.setattr(feature_model, "new_id", lambda: next(ids))
    monkeypatch.setattr(feature_model, "_require_feature_ontology_type", lambda _: "M_BEHAVIOR")
    monkeypatch.setattr(feature_model, "_validate_feature_attachment", lambda **_: None)
    monkeypatch.setattr(ontology, "get_inherited_fields", lambda _: {})

    with pytest.raises(sqlite3.IntegrityError):
        feature_model.create_feature_with_fields({
            "name": "行为", "code": "behavior", "ontol_model_id": "M_BEHAVIOR",
            "ontol_domain_model_id": "entity-1",
        }, [
            {"name": "字段A", "code": "field_a", "default": "ok"},
            {"name": "字段B", "code": "field_b", "default": "reject"},
        ])

    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT count(1) FROM ontol_feature_model").fetchone()[0] == 0
        assert conn.execute("SELECT count(1) FROM ontol_feature_attr").fetchone()[0] == 0
