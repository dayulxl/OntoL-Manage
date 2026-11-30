"""场景分类和场景分配的服务层回归测试。"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from uuid import uuid4

import pytest

from infrastructure.db.drivers.sqlite_driver import SQLiteDriver


def _test_db_path() -> Path:
    """使用工作区私有测试库，规避受限 Windows 临时目录。"""
    return Path.cwd() / f".scene-category-test-{uuid4().hex}.db"


@pytest.fixture()
def scene_category_service(monkeypatch):
    """提供与生产表结构一致的最小独立 SQLite 数据库。"""
    db_path = _test_db_path()
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE ontol_model_scene (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            scene_desc TEXT NOT NULL DEFAULT '',
            code TEXT NOT NULL DEFAULT '',
            scene_is_system TEXT NOT NULL DEFAULT '0',
            create_time TEXT NOT NULL DEFAULT (datetime('now')),
            delete_flag TEXT NOT NULL DEFAULT '0'
        );
        CREATE TABLE ontol_scene_node (
            id TEXT PRIMARY KEY,
            scene_id TEXT NOT NULL,
            delete_flag TEXT NOT NULL DEFAULT '0'
        );
        CREATE TABLE ontol_scene_category (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL DEFAULT '',
            code TEXT NOT NULL DEFAULT '',
            parent_id TEXT NOT NULL DEFAULT '',
            category_desc TEXT NOT NULL DEFAULT '',
            sort_order INTEGER NOT NULL DEFAULT 0,
            create_time TEXT NOT NULL DEFAULT (datetime('now')),
            update_time TEXT NOT NULL DEFAULT '',
            delete_flag TEXT NOT NULL DEFAULT '0'
        );
        CREATE TABLE ontol_scene_category_assignment (
            id TEXT PRIMARY KEY,
            scene_id TEXT NOT NULL,
            category_id TEXT NOT NULL,
            create_time TEXT NOT NULL DEFAULT (datetime('now')),
            update_time TEXT NOT NULL DEFAULT '',
            delete_flag TEXT NOT NULL DEFAULT '0',
            UNIQUE(scene_id, category_id)
        );
        """
    )
    conn.execute("INSERT INTO ontol_model_scene(id, name) VALUES('scene-1', '场景一')")
    conn.commit()
    conn.close()

    from business.scene_category import scene_category_service as service

    driver = SQLiteDriver(str(db_path))
    monkeypatch.setattr(service, "get_driver", lambda: driver)
    yield service, driver
    db_path.unlink(missing_ok=True)


def test_replace_assignments_is_atomic_and_deleted_category_is_unassigned(scene_category_service):
    service, driver = scene_category_service
    first = service.create_category({"name": "作战"})
    second = service.create_category({"name": "保障"})

    assert service.replace_scene_categories("scene-1", [first["id"], second["id"], first["id"]]) == [first["id"], second["id"]]
    assert set(service.get_scene_category_ids("scene-1")) == {first["id"], second["id"]}

    service.delete_category(first["id"])
    assert service.get_scene_category_ids("scene-1") == [second["id"]]
    assignment = driver.fetchall_sync(
        "SELECT delete_flag FROM ontol_scene_category_assignment WHERE scene_id=? AND category_id=?",
        ("scene-1", first["id"]),
    )
    assert assignment == [{"delete_flag": "1"}]


def test_rejects_deleted_or_missing_scene_assignments(scene_category_service):
    service, driver = scene_category_service
    category = service.create_category({"name": "测试"})
    driver.execute_sync("UPDATE ontol_model_scene SET delete_flag='1' WHERE id='scene-1'")

    with pytest.raises(ValueError, match="场景不存在"):
        service.get_scene_category_ids("scene-1")
    with pytest.raises(ValueError, match="场景不存在"):
        service.replace_scene_categories("scene-1", [category["id"]])


def test_tree_counts_only_active_scene_assignments(scene_category_service):
    service, driver = scene_category_service
    category = service.create_category({"name": "态势"})
    service.replace_scene_categories("scene-1", [category["id"]])
    assert service.list_category_tree()[0]["scene_count"] == 1

    driver.execute_sync("UPDATE ontol_model_scene SET delete_flag='1' WHERE id='scene-1'")
    assert service.list_category_tree()[0]["scene_count"] == 0


def test_transaction_rolls_back_all_statements():
    db_path = _test_db_path()
    try:
        driver = SQLiteDriver(str(db_path))
        driver.execute_sync("CREATE TABLE probe (id TEXT PRIMARY KEY)")

        with pytest.raises(sqlite3.OperationalError):
            driver.execute_transaction_sync([
                ("INSERT INTO probe(id) VALUES(?)", ("first",)),
                ("INSERT INTO missing_table(id) VALUES(?)", ("second",)),
            ])

        assert driver.fetchall_sync("SELECT id FROM probe") == []
    finally:
        db_path.unlink(missing_ok=True)


def test_soft_delete_scene_removes_active_assignments(scene_category_service):
    service, driver = scene_category_service
    category = service.create_category({"name": "联合作战"})
    service.replace_scene_categories("scene-1", [category["id"]])

    service.soft_delete_scene_with_categories("scene-1")

    assert driver.fetchall_sync("SELECT delete_flag FROM ontol_model_scene WHERE id='scene-1'") == [{"delete_flag": "1"}]
    assert driver.fetchall_sync(
        "SELECT delete_flag FROM ontol_scene_category_assignment WHERE scene_id='scene-1'"
    ) == [{"delete_flag": "1"}]


def test_scene_page_returns_limited_rows_and_total(scene_category_service, monkeypatch):
    _service, driver = scene_category_service
    driver.execute_sync("INSERT INTO ontol_model_scene(id, name) VALUES('scene-2', '场景二')")
    driver.execute_sync("INSERT INTO ontol_model_scene(id, name) VALUES('scene-3', '场景三')")
    from infrastructure.db import scene_repo

    monkeypatch.setattr(scene_repo, "get_driver", lambda: driver)
    result = scene_repo.list_scenes_page(page=1, page_size=2)

    assert result["total"] == 3
    assert len(result["rows"]) == 2
    assert result["page_size"] == 2
