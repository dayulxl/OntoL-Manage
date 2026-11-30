"""
Alpine 通用组件后端服务
=====================
为 alpineGrid / alpineForm 提供 RESTful JSON API，支持任意已注册表的列表/详情/保存/删除。

设计原则：
- 表名白名单，防 SQL 注入
- 所有 SQL 通过 BaseRepository 参数化查询
- 列表支持分页、搜索、排序
- 保存时自动区分新增/更新（有 id 则 update）
"""

from typing import Optional
from business.tool.dateUtils import DateUtils
from business.tool.uuid_gen import new_id
from infrastructure.db.base_repo import BaseRepository
from infrastructure.db.db_driver import get_driver

# ═══════════════════════════════════════════════════════════════
# 表名白名单 — 只有在此注册的表才能通过 API 访问
# key: URL 中使用的别名, value: (实际表名, 主键列名, 是否软删除)
# ═══════════════════════════════════════════════════════════════

TABLE_REGISTRY: dict[str, tuple[str, str, bool]] = {
    # 语义转换
    "semantic-mapping-types":     ("ontol_semantic_mapping_type",   "id", True),
    "semantic-mappings":          ("ontol_semantic_mapping",        "id", True),
    "scene-semantic-relations":   ("ontol_scene_semantic_relation", "id", True),
    # 系统管理
    "llm-configs":                ("ontol_llm_config",              "id", True),
    "llm-type-configs":           ("ontol_llm_config_type",         "id", True),
    # 数据管理
    "data-sources":               ("ontol_data_source",             "id", True),
    "api-endpoints":              ("ontol_api_endpoint",            "id", True),
    # 任务管理
    "tasks":                      ("ontol_task",                    "id", True),
    # 场景/提示词
    "scenes":                     ("ontol_scene",                   "id", True),
    "scene-prompts":              ("ontol_scene_prompt",            "id", True),
    # 编码设置
    "code-configs":               ("ontol_code_config",             "id", True),
    "code-config-relations":      ("ontol_code_config_relation",    "id", True),
    # 领域模板（只读查询）
    "domain-models":              ("ontol_domain_model",            "id", True),
    # 动态函数
    "dynamic-apis":               ("ontol_dynamic_api",                "id", True),
    # AI 记忆
    "long-term-facts":            ("ontol_long_term_facts",         "id", True),
    "episodic-memories":          ("ontol_episodic_memories",       "id", True),
    # 审计
    "audit-logs":                 ("ontol_audit_log",               "id", False),
    # 更新记录 — 模型修改
    "model-change-logs":          ("ontol_model_change_log",        "id", True),
    "model-change-details":       ("ontol_model_change_detail",     "id", True),
    # 更新记录 — 副本调整
    "cope-change-logs":           ("ontol_cope_change_log",         "id", True),
    "cope-change-details":        ("ontol_cope_change_detail",      "id", True),
    # 更新记录 — 管道修改（数据操作日志）
    "pipeline-change-logs":       ("ontol_pipeline_change_log",     "id", True),
    "pipeline-change-details":    ("ontol_pipeline_change_detail",  "id", True),
    # 更新记录 — 管道画布变更（画布保存日志）
    "pipeline-canvas-change-logs":    ("ontol_pipeline_canvas_change_log",    "id", True),
    "pipeline-canvas-change-details": ("ontol_pipeline_canvas_change_detail", "id", True),
}


def _repo_for(table_alias: str) -> BaseRepository:
    """根据别名获取 BaseRepository 实例。"""
    entry = TABLE_REGISTRY.get(table_alias)
    if entry is None:
        raise ValueError(f"未注册的表别名: {table_alias}")
    tbl, pk, soft = entry
    return BaseRepository(get_driver(), tbl, pk=pk, soft_delete=soft)


# ═══════════════════════════════════════════════════════════════
# AlpineService — 统一入口
# ═══════════════════════════════════════════════════════════════

class AlpineService:
    """通用表 CRUD 服务 — 前端 alpineGrid / alpineForm 的后端。"""

    # ── 列表查询 ──

    def list_rows(
        self,
        table: str,
        *,
        page: int = 0,
        page_size: int = 20,
        search: str = "",
        search_keys: str = "",
        order_by: str = "",
        order_dir: str = "asc",
    ) -> dict:
        """分页列表查询。

        Returns: {rows: [...], total: N, page: 0, page_size: 20}
        """
        repo = _repo_for(table)
        # 搜索条件 — LIKE 模糊匹配
        where = None
        params_list: list = []
        if search and search_keys:
            keys = [k.strip() for k in search_keys.split(",") if k.strip()]
            if keys:
                clauses = [f'"{k}" LIKE ?' for k in keys]
                where_sql = " OR ".join(clauses)
                like_val = f"%{search}%"
                params_list = [like_val] * len(keys)
                # 构造 where dict 不直接支持 OR，用原始 SQL
                where = None  # 走下面的自定义查询

        offset = page * page_size

        # 排序
        order_clause = ""
        if order_by:
            direction = "DESC" if order_dir.lower() == "desc" else "ASC"
            order_clause = f'"{order_by}" {direction}'

        # 执行查询
        if search and search_keys and params_list:
            # 带 OR 搜索的自定义查询
            keys = [k.strip() for k in search_keys.split(",") if k.strip()]
            clause_parts = [f'"{k}" LIKE ?' for k in keys]
            where_sql = " WHERE delete_flag='0'" if repo._soft_delete else ""
            where_sql += (" WHERE " if not where_sql else " AND ") + "(" + " OR ".join(clause_parts) + ")"
            count_sql = f"SELECT count(*) AS cnt FROM {repo._table}{where_sql}"
            order = f" ORDER BY {order_clause}" if order_clause else ""
            list_sql = f"SELECT * FROM {repo._table}{where_sql}{order} LIMIT {page_size} OFFSET {offset}"
            like_val = f"%{search}%"
            all_params = [like_val] * len(keys)
            cnt_row = repo._backend.fetchone_sync(count_sql, tuple(all_params))
            total = cnt_row["cnt"] if cnt_row else 0
            rows = repo._backend.fetchall_sync(list_sql, tuple(all_params))
        else:
            total = repo.count_sync(where=where)
            rows = repo.list_rows_sync(
                where=where, order_by=order_clause if order_clause else None,
                limit=page_size, offset=offset,
            )

        return {"rows": rows, "total": total, "page": page, "page_size": page_size}

    # ── 详情 / 空表单 ──

    def get_row(self, table: str, row_id: str) -> Optional[dict]:
        """按主键获取单行。"""
        repo = _repo_for(table)
        return repo.get_by_id_sync(row_id)

    # ── 保存 (新增/更新合一) ──

    def save_row(self, table: str, data: dict) -> dict:
        """保存一行 — data 含 id 则更新，否则新增。Returns 完整的行。"""
        repo = _repo_for(table)
        pk = repo._pk
        now = DateUtils.now()
        row_id = data.get(pk) or data.get("id")
        data.pop("_mode", None)  # 去掉前端标记字段

        if row_id:
            # 更新
            updates = {k: v for k, v in data.items() if k != pk and k != "id"}
            updates["update_time"] = now
            repo.update_sync(row_id, updates)
            return repo.get_by_id_sync(row_id) or data
        else:
            # 新增
            rid = data.get("id") or new_id()
            data["id"] = rid
            data.setdefault("create_time", now)
            data.setdefault("update_time", now)
            repo.insert_sync(data)
            return repo.get_by_id_sync(rid) or data

    # ── 删除 ──

    def delete_row(self, table: str, row_id: str) -> bool:
        """软删除一行。"""
        repo = _repo_for(table)
        return repo.delete_sync(row_id, soft=repo._soft_delete)


# ── 单例工厂 ──

_svc: Optional[AlpineService] = None


def create_service() -> AlpineService:
    """获取 AlpineService 单例。"""
    global _svc
    if _svc is None:
        _svc = AlpineService()
    return _svc
