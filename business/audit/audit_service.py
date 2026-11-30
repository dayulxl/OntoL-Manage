"""
审核记录业务服务
---------------
所有 ontol_audit_log 表的 CRUD + 便捷函数集中于此。
其他模块调用入口：`from business.audit import submit_audit, record_audit_result`

数据流向：
- 调用方 → submit_audit(node_id, batch_id, input_data) → 创建一条 REVIEW 记录
- LLM 审核完成 → record_audit_result(log_id, status, score, ...) → 更新结果
- 前端页面 → GET /api/v1/audit-logs → list_audit_logs()
"""
from business.tool.uuid_gen import new_id
from typing import Any, Optional
from business.dynamic_constant.audit_status_const import (
    AUDIT_STATUS_PENDING, AUDIT_STATUS_APPROVED, AUDIT_STATUS_REJECTED,
    AUDIT_STATUS_DEFAULT,
)

from pydantic import BaseModel, Field

from common.utils.logger import get_logger
from infrastructure.db.base_repo import BaseRepository
from infrastructure.db.db_driver import get_driver

# ── 单表 repo，统一走 BaseRepository ──
_repo = BaseRepository(get_driver(), "ontol_audit_log", pk="id", soft_delete=True)
logger = get_logger(__name__)


# ═══════════════════════════════════════════════════════════════════
# Pydantic 模型 — 其他模块调用时的入参契约
# ═══════════════════════════════════════════════════════════════════

class AuditLogCreate(BaseModel):
    """创建审核记录 — 新建一笔待审核记录时使用。"""
    node_id: str = Field(..., description="被审核的图节点 ID")
    batch_id: str = Field(..., description="审核批次号，同一批次多条记录用同一个 batch_id")
    trigger_source: str = Field(default="MANUAL", description="触发来源：MANUAL=人工, AUTO_LOOP=自动巡检")
    prompt_template: Optional[str] = Field(default=None, description="审核规则/提示词模板")
    audit_status: str = Field(default=AUDIT_STATUS_DEFAULT, description="审核状态，对齐 audit_status_const.py：00=待审核/01=已通过/02=已驳回/03=已撤回/04=已取消")
    input_snapshot: Optional[str] = Field(default=None, description="输入数据快照（JSON 字符串）")
    create_user: str = Field(default="", description="创建人标识")


class AuditLogResult(BaseModel):
    """审核结果 — LLM 审核完成后回写结果时使用。"""
    audit_status: str = Field(..., description="审核结果，对齐 audit_status_const.py：00/01/02/03/04")
    llm_score: Optional[float] = Field(default=None, description="LLM 置信度评分 0.0~1.0")
    fail_reason: Optional[str] = Field(default=None, description="未通过时的违规/异常原因")
    suggested_data: Optional[str] = Field(default=None, description="LLM 建议修正的数据（JSON 字符串）")
    llm_raw_output: Optional[str] = Field(default=None, description="LLM 原始输出全文")
    token_usage: Optional[str] = Field(default=None, description="Token 消耗统计（JSON 字符串）")
    model_version: Optional[str] = Field(default=None, description="使用的 LLM 模型版本/名称")
    duration_ms: Optional[int] = Field(default=None, description="审核耗时（毫秒）")


class AuditLogUpdate(BaseModel):
    """人工复核更新 — 仅允许修改复核相关字段。"""
    audit_status: Optional[str] = Field(default=None, description="审核状态")
    reviewer_id: Optional[str] = Field(default=None, description="复核人 ID")
    review_comment: Optional[str] = Field(default=None, description="复核意见")
    fail_reason: Optional[str] = Field(default=None, description="违规原因")
    suggested_data: Optional[str] = Field(default=None, description="建议修正数据")
    update_user: Optional[str] = Field(default=None, description="更新人")


# ═══════════════════════════════════════════════════════════════════
# 查询
# ═══════════════════════════════════════════════════════════════════

def list_audit_logs(
    *,
    audit_status: Optional[str] = None,
    trigger_source: Optional[str] = None,
    node_id: Optional[str] = None,
    batch_id: Optional[str] = None,
    keyword: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    """分页查询审核记录，返回 {rows, stats, total}。"""
    where = {}
    if audit_status:
        where["audit_status"] = audit_status
    if trigger_source:
        where["trigger_source"] = trigger_source

    # 复杂条件走 raw SQL
    conds = ["delete_flag='0'"]
    params: list = []
    if audit_status:
        conds.append("audit_status=?"); params.append(audit_status)
    if trigger_source:
        conds.append("trigger_source=?"); params.append(trigger_source)
    if node_id:
        conds.append("node_id LIKE ?"); params.append(f"%{node_id}%")
    if batch_id:
        conds.append("batch_id LIKE ?"); params.append(f"%{batch_id}%")
    if keyword:
        conds.append("(id LIKE ? OR node_id LIKE ? OR batch_id LIKE ? "
                     "OR fail_reason LIKE ? OR model_version LIKE ? OR reviewer_id LIKE ?)")
        kw = f"%{keyword}%"
        params.extend([kw, kw, kw, kw, kw, kw])
    wc = " AND ".join(conds)

    # 统计
    stat_rows = _repo.execute_raw_sync(
        f"SELECT audit_status, COUNT(*) AS cnt FROM ontol_audit_log WHERE {wc} GROUP BY audit_status",
        *params,
    )
    # 统计维度：走常量数字编码（00=待审核/01=已通过/02=已驳回/03=已撤回/04=已取消）
    stats = {"total": 0, AUDIT_STATUS_PENDING: 0, AUDIT_STATUS_APPROVED: 0,
             AUDIT_STATUS_REJECTED: 0}
    for sr in stat_rows:
        key = sr["audit_status"]
        if key in stats:
            stats[key] = sr["cnt"]
        stats["total"] += sr["cnt"]

    total = _repo.count_sync(where=where)

    rows = _repo.execute_raw_sync(
        f"SELECT * FROM ontol_audit_log WHERE {wc} ORDER BY create_time DESC LIMIT ? OFFSET ?",
        *params, limit, offset,
    )
    return {"rows": rows, "stats": stats, "total": total}


def get_audit_log(log_id: str) -> Optional[dict[str, Any]]:
    return _repo.get_by_id_sync(log_id)


def query_by_batch(batch_id: str) -> list[dict[str, Any]]:
    return _repo.list_rows_sync(where={"batch_id": batch_id}, order_by="create_time")


def query_by_node(node_id: str, limit: int = 50) -> list[dict[str, Any]]:
    return _repo.list_rows_sync(where={"node_id": node_id}, order_by="create_time DESC", limit=limit)


# ═══════════════════════════════════════════════════════════════════
# ══ 便捷函数 — 其他模块调用入口 ══
# ═══════════════════════════════════════════════════════════════════

def submit_audit(
    node_id: str, batch_id: str = "", input_snapshot: str = "",
    *, trigger_source: str = "MANUAL", prompt_template: Optional[str] = None,
    audit_status: str = AUDIT_STATUS_DEFAULT, create_user: str = "",
) -> str:
    """创建审核记录。audit_status 默认 "00"=待审核。"""
    if not batch_id:
        batch_id = new_id()[:12]
    log_id = new_id()
    _repo.insert_sync({
        "id": log_id, "node_id": node_id, "batch_id": batch_id,
        "trigger_source": trigger_source, "prompt_template": prompt_template,
        "audit_status": audit_status, "input_snapshot": input_snapshot,
        "create_user": create_user,
    })
    return log_id


def record_audit_result(
    log_id: str, audit_status: str, *,
    llm_score: Optional[float] = None, fail_reason: Optional[str] = None,
    suggested_data: Optional[str] = None, llm_raw_output: Optional[str] = None,
    token_usage: Optional[str] = None, model_version: Optional[str] = None,
    duration_ms: Optional[int] = None,
) -> bool:
    if not get_audit_log(log_id):
        return False
    updates = {"audit_status": audit_status}
    for col, val in [
        ("llm_score", llm_score), ("fail_reason", fail_reason),
        ("suggested_data", suggested_data), ("llm_raw_output", llm_raw_output),
        ("token_usage", token_usage), ("model_version", model_version),
        ("duration_ms", duration_ms),
    ]:
        if val is not None:
            updates[col] = val
    _repo.update_sync(log_id, updates)
    return True


def create_audit_log(data: AuditLogCreate) -> str:
    log_id = new_id()
    _repo.insert_sync({
        "id": log_id, "node_id": data.node_id, "batch_id": data.batch_id,
        "trigger_source": data.trigger_source, "prompt_template": data.prompt_template,
        "audit_status": data.audit_status, "input_snapshot": data.input_snapshot,
        "create_user": data.create_user,
    })
    return log_id


# ═══════════════════════════════════════════════════════════════════
# 冲突实体审批 — 全自动导入 Step 1 检测到 ont_type 冲突后的人工审批
# ═══════════════════════════════════════════════════════════════════

async def approve_pending_import(log_id: str) -> dict[str, Any]:
    """[FEAT] 审批通过冲突实体 → 导入图数据库 + 更新审计状态为 APPROVED。

    从 input_snapshot 中解析实体和关系，调用 import_entities_to_graph 写入 Memgraph。
    成功 → audit_status='APPROVED'；失败 → audit_status 不变，返回错误信息。

    Returns:
        {ok, nodes_created, edges_created, message}
    """
    import json as _json

    entry = get_audit_log(log_id)
    if not entry:
        return {"ok": False, "message": f"审核记录 {log_id} 不存在"}
    if entry.get("audit_status") != AUDIT_STATUS_PENDING:
        return {"ok": False, "message": f"记录状态为 {entry.get('audit_status')}，不可审批"}

    snapshot_str = entry.get("input_snapshot") or "{}"
    try:
        snapshot = _json.loads(snapshot_str)
    except _json.JSONDecodeError:
        return {"ok": False, "message": "input_snapshot JSON 解析失败"}

    entity = snapshot.get("entity")
    relationships = snapshot.get("relationships") or []
    if not entity:
        return {"ok": False, "message": "快照中无实体数据"}

    try:
        # 清理内部元数据，防止泄漏到图数据库
        for key in ("_graph_status", "_existing_node_id", "_existing_props",
                    "_conflict_reason", "_diff", "_field_template"):
            entity.pop(key, None)
            (entity.get("properties") or {}).pop(key, None)

        from business.upload.import_service import import_entities_to_graph
        batch_id = entry.get("batch_id", "")

        result = await import_entities_to_graph(
            [entity], relationships, filename=batch_id,
        )
        # 更新审计状态为已通过
        _repo.update_sync(log_id, {
            "audit_status": AUDIT_STATUS_APPROVED,
            "review_comment": f"审批通过，已导入 {result.get('nodes_created', 0)} 节点 / {result.get('edges_created', 0)} 边",
        })
        return {
            "ok": True,
            "nodes_created": result.get("nodes_created", 0),
            "edges_created": result.get("edges_created", 0),
            "message": "审批通过，已导入图数据库",
        }
    except Exception as e:
        logger.warning(f"审批导入失败 ({log_id}): {e}")
        return {"ok": False, "message": f"导入失败: {e}"}


def reject_pending_import(log_id: str, reason: str = "") -> dict[str, Any]:
    """[FEAT] 拒绝冲突实体导入 → audit_status='REJECTED'。

    Returns:
        {ok, message}
    """
    entry = get_audit_log(log_id)
    if not entry:
        return {"ok": False, "message": f"审核记录 {log_id} 不存在"}
    if entry.get("audit_status") != AUDIT_STATUS_PENDING:
        return {"ok": False, "message": f"记录状态为 {entry.get('audit_status')}，不可审批"}

    _repo.update_sync(log_id, {
        "audit_status": AUDIT_STATUS_REJECTED,
        "review_comment": reason or "已拒绝导入",
    })
    return {"ok": True, "message": "已拒绝"}


# ═══════════════════════════════════════════════════════════════════
# 更新 & 删除
# ═══════════════════════════════════════════════════════════════════

def update_audit_log(log_id: str, data: AuditLogUpdate) -> bool:
    if not get_audit_log(log_id):
        return False
    updatable = ["audit_status", "reviewer_id", "review_comment",
                 "fail_reason", "suggested_data", "update_user"]
    updates = {}
    data_dict = data.model_dump(exclude_none=True)
    for key in updatable:
        if key in data_dict:
            updates[key] = data_dict[key]
    if updates:
        _repo.update_sync(log_id, updates)
    return True


def delete_audit_log(log_id: str) -> None:
    _repo.delete_sync(log_id)
