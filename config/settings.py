"""
配置管理（基于 Pydantic Settings）
-------------------------------
支持从 config/.env 文件加载配置，所有敏感信息通过环境变量注入。
启动时自动加载 config-setting.conf → 注入 os.environ，供 Pydantic 读取。
"""
import os
from functools import lru_cache
from pathlib import Path
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


def _load_config_setting() -> dict[str, str]:
    """从项目根目录 config-setting.conf 加载系统数据库配置。

    格式: KEY=VALUE（# 注释跳过，空行跳过）。
    仅设置尚未定义的环境变量（已有环境变量不覆盖）。

    config-setting.conf 字段 → Settings 字段映射:
        DB_TYPE     → sys_db_type
        DB_HOST     → sys_db_host
        DB_USERNAME → sys_db_username
        DB_PASSWORD → sys_db_password
    """
    # 配置文件放在项目根目录（ARCHITECTURE.md 旁边）
    conf = Path(__file__).parent.parent / "config-setting.conf"
    if not conf.exists():
        return {}

    # config-setting.conf 键 → Pydantic Settings 字段名（即环境变量名）
    _key_map = {
        "DB_TYPE":     "sys_db_type",
        "DB_HOST":     "sys_db_host",
        "DB_USERNAME": "sys_db_username",
        "DB_PASSWORD": "sys_db_password",
    }

    result: dict[str, str] = {}
    text = conf.read_text(encoding="utf-8")
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" in line:
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            mapped = _key_map.get(k, k)  # 映射到 Pydantic 字段名，未识别的保持原样
            if mapped and v:
                result[mapped] = v
    return result


def _inject_config_setting() -> None:
    """启动时调用一次：将 config-setting.conf 注入 os.environ。"""
    for k, v in _load_config_setting().items():
        if k not in os.environ and v:
            os.environ[k] = v


# ── 模块加载时注入 ──
_inject_config_setting()


class Settings(BaseSettings):
    """
    应用配置。

    所有字段可通过同名环境变量覆盖。
    敏感信息（API Key 等）不设默认值，必须通过环境变量提供。
    """

    model_config = SettingsConfigDict(
        env_file="config/.env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ------------------------------------------------------------------
    # 应用
    # ------------------------------------------------------------------
    app_version: str = "0.0.0"
    # 版本发布日期（年-月-日）— 与 app_version 成对维护，界面在版本号下方展示
    app_version_date: str = ""
    debug: bool = False
    cors_origins: list[str] = ["*"]
    aisupport_base_url: str = "https://cmstest.etransfar.com"

    # ------------------------------------------------------------------
    # 模型
    # ------------------------------------------------------------------
    anthropic_api_key: Optional[str] = None
    openai_api_key: Optional[str] = None
    custom_llm_base_url: Optional[str] = None
    custom_llm_api_key: Optional[str] = None

    # ------------------------------------------------------------------
    # 鉴权
    # ------------------------------------------------------------------
    jwt_secret: str = "ontol-dev-secret-change-in-production"
    jwt_expire_minutes: int = 480  # 8 小时
    mcp_encryption_key: Optional[str] = None
    mcp_allow_private_network: bool = False
    mcp_stdio_allowed_commands: list[str] = []
    mcp_stdio_allowed_workdirs: list[str] = []
    harness_api_key: Optional[str] = None

    # ------------------------------------------------------------------
    # Redis
    # ------------------------------------------------------------------
    redis_uri: str = "redis://localhost:6379/0"          # 完整 Redis URL（含密码: redis://:password@host:port/db）
    redis_password: str = ""                              # 单独指定密码（优先级高于 URI 中的密码）
    redis_db: int = 0                                     # 数据库编号（未在 URI 中指定时生效）

    # ------------------------------------------------------------------
    # 限流
    # ------------------------------------------------------------------
    rate_limit_per_minute: int = 60

    # ------------------------------------------------------------------
    # Neo4j
    # ------------------------------------------------------------------
    neo4j_uri: str = "bolt://127.0.0.1:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: Optional[str] = "12345678"

    # ------------------------------------------------------------------
    # 数据库
    # ------------------------------------------------------------------
    db_type: str = "sqlite"                              # 数据库类型：sqlite | mysql | oracle
    sqlite_db_path: str = "infrastructure/db/ontol.db"   # SQLite 文件路径（本体业务表）
    sqlite_sys_db_path: str = "infrastructure/db/ontol_sys.db"  # SQLite 文件路径（系统管理表）
    mysql_host: str = "localhost"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = ""
    mysql_database: str = "ontol"
    oracle_host: str = "localhost"
    oracle_port: int = 1521
    oracle_user: str = ""
    oracle_password: str = ""
    oracle_service_name: str = ""                        # Oracle 服务名（优先）
    oracle_sid: str = ""                                  # Oracle SID（service_name 为空时用）

    # ------------------------------------------------------------------
    # 系统数据库（从 config-setting.conf 加载，由 DB_TYPE/DB_HOST/DB_USERNAME/DB_PASSWORD 覆盖）
    # ------------------------------------------------------------------
    sys_db_type: str = "sqlite"
    sys_db_host: str = "infrastructure/db/ontol_sys.db"
    sys_db_username: str = ""
    sys_db_password: str = ""

    # ------------------------------------------------------------------
    # 日志
    # ------------------------------------------------------------------
    log_level: str = "INFO"


@lru_cache()
def get_settings() -> Settings:
    """获取全局配置单例（线程安全）。"""
    return Settings()


def reload_config_setting() -> dict[str, str]:
    """运行时重新加载 config-setting.conf，注入 os.environ + 清除缓存。

    修改配置文件后调用此函数即可生效，无需重启服务。
    返回本次加载的配置字典。
    """
    # ── 重新注入环境变量 ──
    updated = _load_config_setting()
    for k, v in updated.items():
        if v:
            os.environ[k] = v
    # ── 清除 Pydantic Settings 缓存，下次 get_settings() 重新读 ──
    get_settings.cache_clear()
    return updated


def get_db_path() -> str:
    """获取 SQLite 数据库文件路径（便捷函数）。"""
    return get_settings().sqlite_db_path
