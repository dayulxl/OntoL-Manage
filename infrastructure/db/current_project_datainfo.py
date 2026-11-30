"""
项目数据源全局内存缓存
==================
线程安全的全局 dict，按 project_id 缓存项目的完整数据源信息。

查询流程：
    1. getCurrent() → 内存命中 → 直接返回
    2. getCurrent() → 内存未命中 → 从 DB 加载项目信息 + 数据源列表 → 缓存 → 返回
    3. invalidate() → 切换项目时清空缓存，等待下次查询重新加载

数据库连接信息统一入口：
    getDbConfig() → 从当前项目数据源中提取结构化连接配置，
    供全系统各模块获取数据库连接信息（替代硬编码 / 直接读 .env）。
"""
import threading
from typing import Optional

# ── 全局内存缓存（线程安全） ──
_lock = threading.Lock()
_cache: dict[str, dict] = {}

# ── 当前活跃项目 ID（由中间件从 JWT 提取） ──
_current_project_id: str = ""


def getCurrentProjectId() -> str:
    """获取当前活跃项目 ID（由中间件/切换项目时设置）。"""
    return _current_project_id


def setCurrentProjectId(project_id: str) -> None:
    """设置当前活跃项目 ID（中间件从 JWT 提取后调用）。"""
    global _current_project_id
    with _lock:
        _current_project_id = project_id


def getCurrent() -> Optional[dict]:
    """获取当前活跃项目的数据源信息（懒加载）。

    内存命中 → 直接返回；
    内存未命中 → 从 DB 加载项目信息 + 数据源列表 → 缓存 → 返回。
    """
    pid = _current_project_id
    if not pid:
        return None
    # ── 先查缓存 ──
    with _lock:
        cached = _cache.get(pid)
    if cached:
        return cached
    # ── 缓存未命中 → 从 DB 加载 ──
    return _loadFromDb(pid)


def get(project_id: str) -> Optional[dict]:
    """按指定 project_id 读取缓存（不触发懒加载）。"""
    with _lock:
        return _cache.get(project_id)


def invalidate(new_project_id: str = "") -> None:
    """切换项目时调用：清空内存缓存，可选立即设置新的当前项目 ID。

    调用方传入新项目 ID 后，getCurrent() 下次查询会懒加载新项目数据。
    """
    global _current_project_id
    with _lock:
        _cache.clear()
        if new_project_id:
            _current_project_id = new_project_id


# ═══════════════════════════════════════════════════════════════
# 数据库连接配置（从数据源中提取）
# ═══════════════════════════════════════════════════════════════

def getDbConfig() -> dict:
    """从当前项目数据源中提取结构化数据库连接配置（全系统唯一入口）。

    返回结构：
        {
            "graph": {"url": "bolt://...", "username": "neo4j", "password": "12345678"},
            "biz":   {"path": "infrastructure/db/ontol.db"},
            "all":   [ {...}, {...} ]   # 原始数据源列表
        }

    用途：替代从 .env 硬编码读取，所有 DB 连接信息走数据源表。
    """
    data = getCurrent()
    result: dict[str, any] = {"graph": {}, "biz": {}, "all": []}

    if not data:
        return result

    dss = data.get("datasources", [])
    result["all"] = dss

    # 数据源类型固定 uuid（种子数据）—— 程序内技术关联只用 id，不用 code
    GRAPH_TYPE_ID = "a1b2c3d4e5f60718293a4b5c6d7e8f02"  # memgraph 图数据库
    BIZ_TYPE_ID = "a1b2c3d4e5f60718293a4b5c6d7e8f03"    # SQLite 业务数据库

    for ds in dss:
        dt = ds.get("ontol_datasource_type_id", "")
        name = ds.get("name", "")
        url = ds.get("url_path", "")

        # ── 图数据库（Memgraph/Neo4j） ──
        if dt == GRAPH_TYPE_ID and not result["graph"]:
            result["graph"] = {
                "id": ds.get("id"),
                "name": name,
                "url": url,
                "username": ds.get("username", ""),
                "password": ds.get("password", ""),
            }

        # ── 业务数据库（SQLite，名称含"业务"关键字） ──
        if dt == BIZ_TYPE_ID and "业务" in name and not result["biz"]:
            result["biz"] = {
                "id": ds.get("id"),
                "name": name,
                "path": url,
            }

    return result


def getGraphDbUrl() -> str:
    """获取当前项目图数据库连接 URL。"""
    cfg = getDbConfig()
    return cfg.get("graph", {}).get("url", "") or ""


def getBizDbPath() -> str:
    """获取当前项目业务 SQLite 文件路径。"""
    cfg = getDbConfig()
    return cfg.get("biz", {}).get("path", "") or ""


# ═══════════════════════════════════════════════════════════════
# 内部：DB 加载
# ═══════════════════════════════════════════════════════════════

def _loadFromDb(project_id: str) -> Optional[dict]:
    """从 DB 加载项目行 + 全量数据源 → 写入缓存 → 返回。

    若项目不存在或加载失败则返回 None，不做缓存。
    """
    from infrastructure.db.datamanage_repo import list_datasources
    from infrastructure.db.db_driver import get_driver
    from business.tool.dateUtils import DateUtils

    # ── 查项目行（ontol_project_management） ──
    backend = get_driver()
    rows = backend.fetchall_sync(
        "SELECT * FROM ontol_project_management WHERE id=? AND delete_flag='0'",
        (project_id,),
    )
    if not rows:
        return None
    project = rows[0]

    # ── 查全量数据源 ──
    datasources = list_datasources()

    # ── 写入缓存 ──
    data = {
        "project": project,
        "datasources": datasources,
        "loaded_at": DateUtils.now(),
    }
    with _lock:
        _cache[project_id] = data
    return data
