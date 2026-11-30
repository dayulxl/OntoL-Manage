"""治理路由的本地 JWT/RBAC 边界测试。"""
from __future__ import annotations

import asyncio

import pytest
from starlette.requests import Request

from gateway.routes import governance_routes as routes


def _request(authorization: str = "") -> Request:
    return Request({"type": "http", "method": "GET", "path": "/api/v1/governance/releases", "headers": [(b"authorization", authorization.encode())]})


def test_governance_actor_rejects_missing_or_subjectless_token(monkeypatch):
    with pytest.raises(Exception) as missing:
        asyncio.run(routes._actor(_request(), "governance:view"))
    assert missing.value.status_code == 401

    monkeypatch.setattr(routes, "verify_token", lambda _token: {"user_id": ""})
    with pytest.raises(Exception) as subjectless:
        asyncio.run(routes._actor(_request("Bearer signed"), "governance:view"))
    assert subjectless.value.status_code == 401


def test_governance_actor_uses_token_subject_and_rbac(monkeypatch):
    monkeypatch.setattr(routes, "verify_token", lambda _token: {"user_id": "immutable-user"})
    monkeypatch.setattr(routes, "find_user_by_id", lambda _user_id: {"id": "immutable-user", "status": "1"})

    async def only_view(_user_id):
        return ["governance:view"]

    monkeypatch.setattr(routes, "load_permissions", only_view)
    assert asyncio.run(routes._actor(_request("Bearer signed"), "governance:view")) == "immutable-user"
    with pytest.raises(Exception) as forbidden:
        asyncio.run(routes._actor(_request("Bearer signed"), "governance:approve"))
    assert forbidden.value.status_code == 403


def test_governance_actor_rejects_disabled_user(monkeypatch):
    monkeypatch.setattr(routes, "verify_token", lambda _token: {"user_id": "disabled-user"})
    monkeypatch.setattr(routes, "find_user_by_id", lambda _user_id: {"id": "disabled-user", "status": "0"})
    with pytest.raises(Exception) as disabled:
        asyncio.run(routes._actor(_request("Bearer signed"), "governance:view"))
    assert disabled.value.status_code == 401


def test_governance_bodies_reject_forged_actor():
    with pytest.raises(Exception):
        routes.ReleaseCreateBody(name="release", actor="forged")
