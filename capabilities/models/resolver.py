"""
LLM 模型解析器 — 共享模块
------------------------
/chat、/upload 等所有需要解析 LLM 的模块统一通过此接口获取模型实例。

优先级：
  1. ontol_llm_config 表（DB 配置，由 /llm-config 页面管理）
  2. models.yaml 兜底

调用方式:
    from capabilities.models.resolver import resolve_llm
    llm_iface = resolve_llm(config_id)   # config_id = ontol_llm_config.id
    llm = await llm_iface.get_llm()
"""

from typing import Optional

from capabilities.models.factory import ModelFactory
from capabilities.models.interfaces import ModelInterface


def resolve_llm(config_id: str = "") -> ModelInterface:
    """
    根据 LLM 配置 ID 解析模型实例。

    Args:
        config_id: ontol_llm_config 表中的配置主键。为空时走 models.yaml 默认。

    Returns:
        ModelInterface 实例，调用方通过 await iface.get_llm() 获取 LangChain LLM。
    """
    factory = ModelFactory()

    if not config_id:
        return factory.create_llm("")

    from infrastructure.db.db_driver import get_driver
    row = get_driver().fetchone_sync(
        "SELECT * FROM ontol_llm_config WHERE id=? AND delete_flag='0'",
        (config_id,),
    )

    if not row:
        raise ValueError(f"LLM 配置 '{config_id}' 不存在或已被删除")

    from business.llm_manage.llm_config_service import resolve_api_key
    return factory.create_llm_from_config(
        base_url=row["llm_url"] or "",
        api_key=resolve_api_key(config_id),
        model_name=row["llm_model"] or row["name"],
    )
