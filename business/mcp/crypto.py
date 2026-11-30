"""MCP 凭据加密。

MCP 凭据不能使用代码内置的固定密钥。优先使用独立的
``MCP_ENCRYPTION_KEY``；为兼容已有部署，缺省时从已经由部署环境管理的
JWT 密钥派生，避免把凭据密钥写入源码。
"""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet

from config.settings import get_settings


def _cipher() -> Fernet:
    settings = get_settings()
    secret = (settings.mcp_encryption_key or "").strip()
    if not secret:
        secret = settings.jwt_secret
    key = base64.urlsafe_b64encode(hashlib.sha256(secret.encode("utf-8")).digest())
    return Fernet(key)


def encrypt(value: str) -> str:
    return _cipher().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt(value: str) -> str:
    return _cipher().decrypt(value.encode("utf-8")).decode("utf-8")
