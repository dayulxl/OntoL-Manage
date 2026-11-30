"""Regression coverage for authentication and user data boundaries."""

import asyncio

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from business.security import sys_service
from business.security import auth_service
from gateway.app import app
from gateway.middleware.auth import AuthMiddleware, _can_access_management_api
from gateway.routes import sys_routes


def _request() -> Request:
    return Request({"type": "http", "method": "PUT", "path": "/api/v1/sys/users/target", "headers": []})


def test_application_installs_auth_middleware():
    assert any(item.cls is AuthMiddleware for item in app.user_middleware)


def test_user_list_does_not_return_password_hash(monkeypatch):
    monkeypatch.setattr(sys_service._repo, "list_users", lambda **_kwargs: [{"id": "u1", "password": "hash"}])
    monkeypatch.setattr(sys_service._repo, "count_users", lambda **_kwargs: 1)
    assert "password" not in sys_service.list_users()["rows"][0]


def test_user_detail_does_not_return_password_hash(monkeypatch):
    monkeypatch.setattr(sys_service._repo, "get_user", lambda _id: {"id": "u1", "password": "hash"})
    monkeypatch.setattr(sys_service._repo, "get_user_roles", lambda _id: [])
    monkeypatch.setattr(sys_service._repo, "get_user_depts", lambda _id: [])
    assert "password" not in sys_service.get_user("u1")


def test_user_update_cannot_mint_another_users_token(monkeypatch):
    async def identity(_request):
        return {"user_id": "actor"}

    async def permissions(_user_id, *, fresh=False):
        return ["user:edit"]

    monkeypatch.setattr(sys_routes, "get_active_request_identity", identity, raising=False)
    monkeypatch.setattr(sys_routes, "load_permissions", permissions, raising=False)
    monkeypatch.setattr(sys_service, "update_user", lambda _id, _body: {"id": "target", "name": "target"})

    with pytest.raises(HTTPException) as exc:
        asyncio.run(sys_routes.update_user("target", {"current_project": "project-1"}, _request()))
    assert exc.value.status_code == 403


def test_admin_update_of_another_user_never_returns_their_token(monkeypatch):
    async def identity(_request):
        return {"user_id": "admin"}

    async def permissions(_user_id, *, fresh=False):
        return ["*"]

    monkeypatch.setattr(sys_routes, "get_active_request_identity", identity)
    monkeypatch.setattr(sys_routes, "load_permissions", permissions)
    monkeypatch.setattr(sys_service, "update_user", lambda _id, _body: {"id": "target", "name": "target"})

    result = asyncio.run(sys_routes.update_user("target", {"current_project": "project-1"}, _request()))
    assert "token" not in result


def test_user_update_rejects_non_admin_changes_to_other_users(monkeypatch):
    async def identity(_request):
        return {"user_id": "actor"}

    async def permissions(_user_id, *, fresh=False):
        return []

    monkeypatch.setattr(sys_routes, "get_active_request_identity", identity, raising=False)
    monkeypatch.setattr(sys_routes, "load_permissions", permissions, raising=False)
    monkeypatch.setattr(sys_service, "update_user", lambda *_args: pytest.fail("must not mutate user"))

    with pytest.raises(HTTPException) as exc:
        asyncio.run(sys_routes.update_user("target", {"name": "changed"}, _request()))
    assert exc.value.status_code == 403


def test_management_policy_blocks_role_assignment_and_project_changes_without_admin():
    assert not _can_access_management_api("/api/v1/sys/users/target/roles", "POST", "actor", ["role:assign"])
    assert not _can_access_management_api("/api/v1/projects/project-1", "DELETE", "actor", [])
    assert _can_access_management_api("/api/v1/sys/users/actor", "PUT", "actor", [])
    assert _can_access_management_api("/api/v1/sys/menus", "GET", "actor", [])
    assert not _can_access_management_api("/api/v1/alpine/llm-configs", "POST", "actor", [])
    assert not _can_access_management_api("/api/v1/datamanage/datasources", "POST", "actor", [])
    assert not _can_access_management_api("/api/v1/task-flows/task-1", "POST", "actor", [])
    assert _can_access_management_api("/api/v1/alpine/llm-configs", "POST", "admin", ["*"])


def test_fresh_permissions_ignore_stale_cache(monkeypatch):
    auth_service._MEM_CACHE["actor"] = (auth_service.DateUtils.timestamp(), ["*"])
    monkeypatch.setattr(auth_service.user_repo, "get_user_role_codes", lambda _id: [])
    monkeypatch.setattr(auth_service.user_repo, "get_user_permission_codes", lambda _id: [])
    try:
        assert asyncio.run(auth_service.load_permissions("actor", fresh=True)) == []
    finally:
        auth_service._MEM_CACHE.pop("actor", None)


def test_project_switch_refreshes_page_cookie(monkeypatch):
    async def identity(_request):
        return {"user_id": "actor"}

    async def permissions(_user_id, *, fresh=False):
        return []

    monkeypatch.setattr(sys_routes, "get_active_request_identity", identity)
    monkeypatch.setattr(sys_routes, "load_permissions", permissions)
    monkeypatch.setattr(sys_service, "update_user", lambda _id, _body: {"id": "actor", "name": "actor"})
    monkeypatch.setattr(auth_service, "create_token", lambda *_args: "renewed-token")
    response = asyncio.run(sys_routes.update_user("actor", {"current_project": "project-1"}, _request()))
    assert "ontol_access_token=renewed-token" in response.headers["set-cookie"]
    assert "httponly" in response.headers["set-cookie"].lower()
