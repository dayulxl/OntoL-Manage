"""运行日志中心的访问控制边界测试。"""
from __future__ import annotations

import asyncio

import pytest
from starlette.requests import Request

from gateway.routes import runtime_log_routes as routes


def _request(authorization: str = "") -> Request:
    return Request({"type": "http", "method": "GET", "path": "/api/v1/runtime-logs", "headers": [(b"authorization", authorization.encode())]})


def test_runtime_log_view_rejects_missing_or_invalid_subject(monkeypatch):
    with pytest.raises(Exception) as missing:
        asyncio.run(routes._require_runtime_log_view(_request()))
    assert missing.value.status_code == 401

    monkeypatch.setattr(routes, "verify_token", lambda _token: {"user_id": ""})
    with pytest.raises(Exception) as invalid:
        asyncio.run(routes._require_runtime_log_view(_request("Bearer signed")))
    assert invalid.value.status_code == 401


def test_runtime_log_view_requires_explicit_permission(monkeypatch):
    monkeypatch.setattr(routes, "verify_token", lambda _token: {"user_id": "log-user"})
    monkeypatch.setattr(routes, "find_user_by_id", lambda _user_id: {"id": "log-user", "status": "1"})

    async def denied(_user_id):
        return ["log:view"]

    monkeypatch.setattr(routes, "load_permissions", denied)
    with pytest.raises(Exception) as forbidden:
        asyncio.run(routes._require_runtime_log_view(_request("Bearer signed")))
    assert forbidden.value.status_code == 403

    async def allowed(_user_id):
        return ["runtime-log:view"]

    monkeypatch.setattr(routes, "load_permissions", allowed)
    asyncio.run(routes._require_runtime_log_view(_request("Bearer signed")))
