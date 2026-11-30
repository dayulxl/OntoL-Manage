"""后台壳页与对外场景内容页的访问边界。"""
from __future__ import annotations

import asyncio

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from business.security import auth_service
from gateway.middleware import auth as auth_middleware
from gateway.routes import aisupport_routes, chat_routes, page_routes, sys_routes


def _request(
    path: str = "/scene-chat-custom/page", *, authorization: str = "", cookie: str = "", query: str = ""
) -> Request:
    headers = [(b"host", b"127.0.0.1:8000")]
    if authorization:
        headers.append((b"authorization", authorization.encode()))
    if cookie:
        headers.append((b"cookie", cookie.encode()))
    return Request(
        {
            "type": "http",
            "method": "GET",
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "query_string": query.encode(),
            "headers": headers,
            "server": ("127.0.0.1", 8000),
            "client": ("127.0.0.1", 12345),
        }
    )


def test_active_request_identity_requires_active_account(monkeypatch):
    monkeypatch.setattr(auth_middleware, "verify_token", lambda _token: {"user_id": "user-1"})
    monkeypatch.setattr(auth_middleware, "find_user_by_id", lambda _user_id: {"id": "user-1", "status": "1"})

    identity = asyncio.run(auth_middleware.get_active_request_identity(_request(authorization="Bearer signed")))
    assert identity == {"user_id": "user-1"}

    monkeypatch.setattr(auth_middleware, "find_user_by_id", lambda _user_id: {"id": "user-1", "status": "0"})
    inactive_identity = asyncio.run(
        auth_middleware.get_active_request_identity(_request(cookie="ontol_access_token=signed"))
    )
    assert inactive_identity is None


def test_runtime_log_actor_uses_authenticated_user_only(monkeypatch):
    monkeypatch.setattr(auth_middleware, "verify_token", lambda _token: {"user_id": "user-1"})
    monkeypatch.setattr(auth_middleware, "find_user_by_id", lambda _user_id: {"id": "user-1", "status": "1"})
    monkeypatch.setattr(auth_middleware, "find_runtime_actor_by_id", lambda _user_id: {
        "login_user": "zhangsan", "org_department": "法务部",
    })

    assert asyncio.run(auth_middleware.get_runtime_log_actor(_request(query="loginid=untrusted"))) == (None, None)
    assert asyncio.run(auth_middleware.get_runtime_log_actor(_request(authorization="Bearer signed"))) == (
        "zhangsan", "法务部",
    )


def test_aisupport_rejects_anonymous_before_calling_external_service(monkeypatch):
    async def anonymous(_request: Request):
        return None

    async def should_not_run(_requestid: str):
        raise AssertionError("未认证请求不能转发至 AISupport")

    monkeypatch.setattr(aisupport_routes, "get_active_request_identity", anonymous)
    monkeypatch.setattr(aisupport_routes, "get_contract_structure_data", should_not_run)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(aisupport_routes.aisupport_contract_structure(_request(), "473542"))
    assert exc.value.status_code == 401


def test_public_contract_proxy_accepts_anonymous_request(monkeypatch):
    async def user_info(workcode):
        return {"workcode": workcode}

    monkeypatch.setattr(aisupport_routes, "get_user_info", user_info)
    assert asyncio.run(aisupport_routes.public_contract_user_info("23376")) == {"workcode": "23376"}
    assert auth_middleware._is_whitelisted("/api/v1/public/contract-assistant/user-info")
    assert not auth_middleware._is_whitelisted("/api/v1/aisupport/user-info")


def test_scene_shell_redirects_inactive_user_and_preserves_context(monkeypatch):
    async def anonymous(_request: Request):
        return None

    monkeypatch.setattr(page_routes, "get_active_request_identity", anonymous)
    response = asyncio.run(
        page_routes._scene_login_redirect(
            _request("/scene-chat-custom", query="tree_id=scene-1&requestid=473542&workcode=024456")
        )
    )

    assert response is not None
    assert response.status_code == 303
    assert response.headers["location"] == (
        "/login?redirect=%2Fscene-chat-custom%3Ftree_id%3Dscene-1%26requestid%3D473542%26workcode%3D024456"
    )


def test_standalone_scene_page_does_not_require_login(monkeypatch):
    async def scene(_scene_id):
        return {"id": "scene-1"}

    async def render(_request, _template, found_scene):
        return found_scene

    async def should_not_authenticate(_request):
        raise AssertionError("独立场景内容页不应检查系统登录")

    monkeypatch.setattr(page_routes, "_get_scene_by_id", scene)
    monkeypatch.setattr(page_routes, "_get_scene_test_template_name", lambda _id: "pages/scene-1.html")
    monkeypatch.setattr(page_routes, "_render_scene_chat_test_page", render)
    monkeypatch.setattr(page_routes, "get_active_request_identity", should_not_authenticate)

    response = asyncio.run(page_routes.scene_chat_custom_content_page(_request(), "scene-1"))
    assert response == {"id": "scene-1"}


def test_public_chat_is_limited_to_existing_standalone_scene(monkeypatch):
    monkeypatch.setattr(chat_routes, "has_scene_test_page", lambda scene_id: scene_id == "scene-1")
    monkeypatch.setattr(chat_routes, "scene_exists", lambda scene_id: scene_id == "scene-1")

    async def accepted(request, _req):
        return request.scene_ids

    monkeypatch.setattr(chat_routes, "chat", accepted)
    valid = chat_routes.ChatRequest(messages=[{"role": "user", "content": "hello"}], model="model-1", scene_ids=["scene-1"])
    assert asyncio.run(chat_routes.public_scene_chat(valid, _request())) == ["scene-1"]

    for scene_ids in ([], ["scene-1", "scene-2"], ["missing"]):
        invalid = valid.model_copy(update={"scene_ids": scene_ids})
        with pytest.raises(HTTPException):
            asyncio.run(chat_routes.public_scene_chat(invalid, _request()))

    assert auth_middleware._is_whitelisted("/api/v1/public/scene-chat/chat")
    assert not auth_middleware._is_whitelisted("/api/v1/chat")


def test_public_chat_runtime_actor_prefers_caller_fields(monkeypatch):
    request = chat_routes.ChatRequest(
        messages=[{"role": "user", "content": "hello"}], model="model-1",
        login_user=" 外部用户 ", org_department=" 外部部门 ",
    )

    async def anonymous(_req):
        return None, None

    monkeypatch.setattr(auth_middleware, "get_runtime_log_actor", anonymous)
    assert asyncio.run(chat_routes._runtime_actor(
        request, _request("/api/v1/public/scene-chat/chat")
    )) == ("外部用户", "外部部门")
    assert asyncio.run(chat_routes._runtime_actor(
        request, _request("/api/v1/chat")
    )) == (None, None)

    async def authenticated(_req):
        return "系统用户", "系统部门"

    monkeypatch.setattr(auth_middleware, "get_runtime_log_actor", authenticated)
    assert asyncio.run(chat_routes._runtime_actor(
        request, _request("/api/v1/public/scene-chat/chat")
    )) == ("外部用户", "外部部门")

    empty = request.model_copy(update={"login_user": None, "org_department": None})
    assert asyncio.run(chat_routes._runtime_actor(
        empty, _request("/api/v1/public/scene-chat/chat")
    )) == ("系统用户", "系统部门")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("/scene-chat-custom/page?tree_id=scene-1", "/scene-chat-custom/page?tree_id=scene-1"),
        ("https://example.com", "/"),
        ("//example.com", "/"),
        ("/%2f%2fevil.example", "/"),
        ("/\\evil.example", "/"),
    ],
)
def test_login_redirect_accepts_only_same_site_paths(value, expected):
    assert page_routes._safe_login_redirect(value) == expected


def test_login_sets_http_only_cookie(monkeypatch):
    monkeypatch.setattr(
        auth_service,
        "authenticate",
        lambda _username, _password: {"token": "signed", "user": {"username": "tester"}},
    )
    request = _request("/api/v1/sys/auth/login")
    request.scope["method"] = "POST"

    response = asyncio.run(sys_routes.login(sys_routes.LoginRequest(username="tester", password="password"), request))
    cookie = response.headers["set-cookie"]
    assert "ontol_access_token=signed" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert "Secure" not in cookie
