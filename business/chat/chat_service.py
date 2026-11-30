"""
对话元数据业务服务
-----------------
所有 ontol_char 表的 CRUD 逻辑集中于此。
路由层只做参数解析 + 调用本模块 + 格式化响应。

数据分工：
- ontol_char 表（DB）：对话 ID、名称、创建/更新时间
- localStorage（浏览器）：消息内容、场景绑定 ID 等运行时数据
"""
import contextvars
from typing import Any, Optional

from infrastructure.db.base_repo import BaseRepository
from infrastructure.db.db_driver import get_driver

_repo = BaseRepository(get_driver(), "ontol_char", pk="id", soft_delete=True)

# [FEAT] 当前对话的副本版本 ID — ContextVar 跨协程传递
_current_cope_version: contextvars.ContextVar[str] = contextvars.ContextVar("current_cope_version", default="")
_current_chat_id: contextvars.ContextVar[str] = contextvars.ContextVar("current_chat_id", default="")


def set_current_cope_version(cope_version_id: str) -> None:
    """设置当前对话的副本版本 ID（在 SSE 流开始前调用）。"""
    _current_cope_version.set(cope_version_id)


def get_current_cope_version() -> str:
    """获取当前对话的副本版本 ID（call_reasoner 工具读取）。"""
    return _current_cope_version.get()


def set_current_chat_id(chat_id: str) -> None:
    """设置当前对话 ID（在 SSE 流开始前调用）。"""
    _current_chat_id.set(chat_id)


def get_current_chat_id() -> str:
    """获取当前对话 ID（call_reasoner 工具读取）。"""
    return _current_chat_id.get()


# ═══════════════════════════════════════════════════════════════════
# 查询
# ═══════════════════════════════════════════════════════════════════

def list_chats() -> list[dict[str, Any]]:
    """查询所有未删除的对话，按更新时间降序。"""
    return _repo.list_rows_sync(order_by="update_time DESC")


def get_chat(chat_id: str) -> Optional[dict[str, Any]]:
    """获取单条对话记录，不存在返回 None。"""
    return _repo.get_by_id_sync(chat_id)


# ═══════════════════════════════════════════════════════════════════
# 写
# ═══════════════════════════════════════════════════════════════════

def create_chat(chat_id: str, name: str = "新对话", code: str = "") -> str:
    """创建对话记录，返回 chat_id。"""
    _repo.upsert_sync(
        {"id": chat_id, "name": name, "code": code},
        conflict_columns=["id"],
        update_columns=["name", "code", "update_time"],
    )
    return chat_id


def update_chat(chat_id: str, name: Optional[str] = None) -> bool:
    """更新对话名称。返回 False 表示不存在。"""
    if not _repo.get_by_id_sync(chat_id):
        return False
    if name is not None:
        _repo.update_sync(chat_id, {"name": name})
    return True


def touch_chat(chat_id: str) -> None:
    """更新对话的 update_time（每次发送消息时调用）。"""
    if not chat_id:
        return
    _repo.update_sync(chat_id, {})


def delete_chat(chat_id: str) -> None:
    """软删除对话记录。"""
    _repo.delete_sync(chat_id)


# ═══════════════════════════════════════════════════════════════════
# 内部推理引擎调用
# ═══════════════════════════════════════════════════════════════════

def list_reasoning_rules() -> list[dict[str, Any]]:
    """[FEAT] 列出内部推理引擎的所有可用规则。"""
    from business.reasoning.forward_reason.rules import RuleRegistry
    reg = RuleRegistry.with_defaults()
    return [
        {"name": r.name, "description": r.description,
         "enabled": r.enabled, "validation_level": r.validation_level.value}
        for r in reg.rules.values()
    ]


async def run_chat_reasoning(
    init_node_id: str, copy_version: str,
    confidence_threshold: float = 0.5, rules: list[str] | None = None,
) -> dict:
    """[FEAT] 调用内部推理引擎执行推理管线（全链路模式 BFS 全展开）。"""
    if not copy_version:
        raise ValueError("副本ID（copy_version）不能为空，请先为对话创建或选择推演副本")
    from business.reasoning.forward_reason.forward_target_chain_reason import walk_edge_chain_by_mode
    result = {
        "copy_version": "", "clone_count": 0,
        "log": [], "nodes": [], "edge_cards": [], "error": None,
    }
    try:
        async for event in walk_edge_chain_by_mode(
            copy_version=copy_version,
            cope_mode="02",
            init_node_id=init_node_id,
            confidence_threshold=confidence_threshold,
        ):
            result["log"].append(event.message)
            if event.event == "done":
                result["copy_version"] = copy_version
            elif event.event == "edge_card":
                result["edge_cards"].append(event.data)
            elif event.event == "node_done":
                result["nodes"].append(event.data)
            elif event.event == "error":
                result["error"] = event.message
    except Exception as e:
        result["error"] = str(e)
    result["ok"] = result["error"] is None
    return result
