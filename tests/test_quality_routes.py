"""质量预检路由的独立 JWT/RBAC 边界测试。"""
from __future__ import annotations

import asyncio

import pytest
from starlette.requests import Request

from gateway.routes import quality_routes as routes


def _request(authorization: str = "") -> Request:
    return Request({"type": "http", "method": "GET", "path": "/api/v1/quality/report", "headers": [(b"authorization", authorization.encode())]})


def test_quality_report_rejects_missing_or_subjectless_token(monkeypatch):
    with pytest.raises(Exception) as missing:
        asyncio.run(routes._require_governance_view(_request()))
    assert missing.value.status_code == 401

    monkeypatch.setattr(routes, "verify_token", lambda _token: {"user_id": ""})
    with pytest.raises(Exception) as subjectless:
        asyncio.run(routes._require_governance_view(_request("Bearer signed")))
    assert subjectless.value.status_code == 401


def test_quality_report_requires_governance_view(monkeypatch):
    monkeypatch.setattr(routes, "verify_token", lambda _token: {"user_id": "quality-user"})
    monkeypatch.setattr(routes, "find_user_by_id", lambda _user_id: {"id": "quality-user", "status": "1"})

    async def only_view(_user_id):
        return ["governance:view"]

    monkeypatch.setattr(routes, "load_permissions", only_view)
    assert asyncio.run(routes._require_governance_view(_request("Bearer signed"))) is None
