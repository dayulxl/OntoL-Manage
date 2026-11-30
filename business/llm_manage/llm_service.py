"""
LLM 通用服务 — 统一 LLM 实例获取入口
===================================
业务层唯一合法入口，从 ontol_llm_config 表（由 /llm-config 页面管理）解析 LLM 实例。

禁止直接从 capabilities/models/resolver.py 或 models.yaml 获取 LLM ——
所有页面（/chat、/upload 等）必须通过本模块获取 LLM，确保使用 DB 中配置的 Key。

对外暴露通用函数：
  - list_active_llm_configs()     → 获取所有启用的 LLM 配置列表
  - get_llm(config_id, **params)  → 获取 LangChain LLM 实例（参数传了就生效，不传走默认）
  - invoke_llm(messages, **opts)  → 一键调用 LLM（async）
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from infrastructure.db.base_repo import BaseRepository
from infrastructure.db.db_driver import get_driver

_repo = BaseRepository(get_driver(), "ontol_llm_config", pk="id", soft_delete=True)


# ═══════════════════════════════════════════════════════════════════════════
# 通用函数 ① — 获取所有启用的 LLM 配置列表
# ═══════════════════════════════════════════════════════════════════════════

def list_active_llm_configs() -> list[dict]:
    """获取所有启用的 LLM 配置列表（含类型分组信息）。"""
    return _repo.execute_raw_sync(
        "SELECT c.id, c.name, c.llm_model, c.llm_url, c.llm_description, c.is_default, "
        "c.llm_type_config_id, t.name AS type_name "
        "FROM ontol_llm_config c "
        "LEFT JOIN ontol_llm_type_config t ON c.llm_type_config_id = t.id "
        "WHERE c.delete_flag='0' "
        "ORDER BY CASE WHEN c.is_default='1' THEN 0 ELSE 1 END, c.create_time"
    )


# ═══════════════════════════════════════════════════════════════════════════
# 通用函数 ② — 获取 LangChain LLM 实例（参数传了就生效，不传走默认）
# ═══════════════════════════════════════════════════════════════════════════

def get_default_config_id() -> str:
    """获取预设模型 ID；兼容存量数据时回退到最早创建的有效模型。"""
    rows = _repo.execute_raw_sync(
        "SELECT id FROM ontol_llm_config WHERE delete_flag='0' "
        "ORDER BY CASE WHEN is_default='1' THEN 0 ELSE 1 END, create_time ASC LIMIT 1"
    )
    if not rows:
        raise RuntimeError("ontol_llm_config 中无有效 LLM 配置，请先在 /llm-config 页面配置")
    return rows[0]["id"]


def get_llm(
    config_id: str = "",
    *,
    temperature: float | None = None,
    max_tokens: int | None = None,
    top_p: float | None = None,
    timeout: int | None = None,
):
    """从 DB 配置获取 LangChain LLM 实例（ChatOpenAI）。

    参数传了就生效，不传走默认值（temperature=0, max_tokens=8192, timeout=120s）。

    内部调用方式（不走 HTTP，直接 import）：
        from business.llm_manage.llm_service import get_llm

        # 最简调用
        llm = get_llm()

        # 指定配置 + 覆盖参数
        llm = get_llm("xxx", temperature=0.3, max_tokens=4096)

        # 只覆盖参数，配置自动取第一个
        llm = get_llm(temperature=0.7, max_tokens=16384)

    Args:
        config_id: ontol_llm_config 表的配置 id，空则用默认
        temperature: 生成温度 (0-2)，None=不覆盖（默认0）
        max_tokens: 最大输出 token 数，None=不覆盖（默认8192）
        top_p: 核采样 top_p，None=不覆盖
        timeout: 请求超时秒数，None=使用默认 120s

    Returns:
        langchain_openai.ChatOpenAI 实例（同步，直接调用 llm.ainvoke()）

    Raises:
        RuntimeError: DB 不存在或无有效配置
        ValueError: config_id 在 DB 中不存在
    """
    from business.llm_manage.llm_config_service import resolve_api_key
    from langchain_openai import ChatOpenAI

    cid = config_id.strip() if config_id else get_default_config_id()

    row = _repo.get_by_id_sync(cid)
    if not row:
        raise ValueError(f"LLM 配置 '{cid}' 不存在或已被删除")

    base_url = row["llm_url"] or ""
    api_key = resolve_api_key(cid)
    model_name = row["llm_model"] or row["name"]

    db_temperature = row.get("temperature", 0)
    db_max_tokens = row.get("max_tokens", 8192)
    db_timeout = row.get("timeout", 120)

    kw: dict = {
        "model": model_name,
        "base_url": base_url,
        "api_key": api_key or "not-needed",
        "temperature": temperature if temperature is not None else (float(db_temperature) if db_temperature is not None else 0),
        "max_tokens": max_tokens if max_tokens is not None else (int(db_max_tokens) if db_max_tokens is not None else 8192),
    }
    if top_p is not None:
        kw["top_p"] = top_p
    # [FEAT] 默认超时从 DB 读取，防止 DeepSeek API 间歇性无响应导致请求挂死
    kw["timeout"] = float(timeout) if timeout is not None else (float(db_timeout) if db_timeout is not None else 120.0)

    return ChatOpenAI(**kw)


# ═══════════════════════════════════════════════════════════════════════════
# 通用函数 ③ — LLM 错误提示翻译
# ═══════════════════════════════════════════════════════════════════════════

def translate_llm_error(error: Exception) -> str:
    """[FEAT] 将 LLM 调用异常翻译为中文友好提示，供前端直接展示。

    覆盖场景：超时、连接失败、限流、配置错误、JSON 解析失败等。
    未匹配的异常返回原文，不做静默吞并。
    """
    msg = str(error).lower()

    # 超时类
    if any(kw in msg for kw in ("timeout", "timed out", "read timed out", "connect timed out")):
        return (
            "LLM API 响应超时（默认等待 120 秒）。"
            "可能原因：① DeepSeek 等服务端负载高、间歇性无响应；"
            "② 上传文件较大，LLM 处理耗时超过阈值。"
            "建议：稍后重试，或拆分文件后分批导入。"
        )

    # 连接失败类
    if any(kw in msg for kw in ("connection", "connect", "refused", "unreachable", "network", "dns", "name resolution")):
        return (
            "无法连接到 LLM API 服务器。"
            "请检查：① llm_url 地址是否正确（/llm-config 页面）；"
            "② 网络是否可达（防火墙/代理）；"
            "③ DeepSeek 等服务端是否正常运行。"
        )

    # 限流 / 并发超限
    if any(kw in msg for kw in ("rate limit", "too many requests", "429", "quota", "insufficient")):
        return (
            "LLM API 请求被限流（并发超限或配额不足）。"
            "可能原因：① DeepSeek 账户配额用尽；② 短时间内请求过多。"
            "建议：等待片刻后重试，或检查 DeepSeek 平台账户余额。"
        )

    # 认证/Key 错误
    if any(kw in msg for kw in ("unauthorized", "401", "403", "invalid api key", "authentication")):
        return (
            "LLM API 认证失败（Key 无效或已过期）。"
            "请前往 /llm-config 页面检查并更新 API Key。"
        )

    # JSON 解析失败（LLM 返回了非 JSON 文本）
    if any(kw in msg for kw in ("json", "decode", "parse")):
        return (
            "LLM 返回内容无法解析为 JSON。"
            "可能原因：LLM 输出了非结构化文本（对话体/代码块格式异常）。"
            "建议：重试一次，或切换到其他模型。"
        )

    # 其他 — 返回原文，不做吞并
    return f"LLM 调用异常: {str(error)}"


# ═══════════════════════════════════════════════════════════════════════════
# 通用函数 ④ — 一键调用 LLM（async）
# ═══════════════════════════════════════════════════════════════════════════

async def invoke_llm(
    messages: list,
    config_id: str = "",
    *,
    system_prompt: str | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    top_p: float | None = None,
    timeout: int | None = None,
) -> str:
    """一键调用 LLM，发送消息并返回文本响应。

    比 get_llm() + llm.ainvoke() 更简洁：创建实例 → 组装消息 → 调用 → 返回文本。

    Usage:
        from business.llm_manage.llm_service import invoke_llm

        # 只发一条消息
        text = await invoke_llm([HumanMessage(content="你好")])

        # 带 system prompt + 参数覆盖
        text = await invoke_llm(
            [HumanMessage(content="翻译成英文")],
            system_prompt="你是专业翻译",
            temperature=0.3,
        )

    Args:
        messages: LangChain Message 列表 [HumanMessage, AIMessage, ...]
        config_id: LLM 配置 id，空则取默认
        system_prompt: 可选的 SystemMessage，有则插入队首
        temperature: 生成温度，None=不覆盖
        max_tokens: 最大输出 token，None=不覆盖
        top_p: 核采样，None=不覆盖
        timeout: 请求超时，None=使用默认 120s

    Returns:
        LLM 响应的文本内容 (str)

    Raises:
        RuntimeError: LLM 调用失败（含中文提示）
    """
    from langchain_core.messages import SystemMessage

    llm = get_llm(
        config_id,
        temperature=temperature,
        max_tokens=max_tokens,
        top_p=top_p,
        timeout=timeout,
    )
    msg_list = list(messages)
    if system_prompt:
        msg_list.insert(0, SystemMessage(content=system_prompt))
    try:
        response = await llm.ainvoke(msg_list)
    except Exception as e:
        raise RuntimeError(translate_llm_error(e)) from e
    return response.content if hasattr(response, "content") else str(response)


def get_llm_info(config_id: str = "") -> dict:
    """获取 LLM 配置信息（不含 key 明文），供日志/调试使用。

    Returns:
        {id, name, model, url}
    """
    cid = config_id.strip() if config_id else get_default_config_id()
    row = _repo.get_by_id_sync(cid)
    if not row:
        return {}
    return {"id": row["id"], "name": row["name"], "model": row["llm_model"], "url": row["llm_url"]}
