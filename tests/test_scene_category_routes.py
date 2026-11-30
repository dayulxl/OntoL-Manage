"""场景分类接口的独立认证边界测试。"""
from __future__ import annotations

import asyncio

import pytest
from starlette.requests import Request

from gateway.routes import ontology_routes as routes


def _request(authorization: str = "") -> Request:
    return Request({
        "type": "http", "method": "GET", "path": "/api/v1/scene-categories/tree",
        "headers": [(b"authorization", authorization.encode())],
    })


def test_scene_actor_rejects_missing_token():
    with pytest.raises(Exception) as error:
        asyncio.run(routes._scene_actor(_request(), "scene:view"))
    assert error.value.status_code == 401


def test_scene_actor_enforces_required_permission(monkeypatch):
    monkeypatch.setattr(routes, "verify_token", lambda _token: {"user_id": "scene-user"})
    monkeypatch.setattr(routes, "find_user_by_id", lambda _user_id: {"id": "scene-user", "status": "1"})

    async def permissions(_user_id):
        return ["scene:view"]

    monkeypatch.setattr(routes, "load_permissions", permissions)
    assert asyncio.run(routes._scene_actor(_request("Bearer signed"), "scene:view")) == "scene-user"
    with pytest.raises(Exception) as error:
        asyncio.run(routes._scene_actor(_request("Bearer signed"), "scene:edit"))
    assert error.value.status_code == 403
