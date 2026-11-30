"""Authentication, rate limit, and ontology index rebuild regressions."""

import asyncio
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from starlette.requests import Request
from starlette.responses import JSONResponse

from business.ontology import onto_index_service
from gateway.middleware import rate_limiter
from gateway.middleware.auth import AuthMiddleware
from gateway.routes import openai_routes
from infrastructure.graph import neo4j


def test_harness_requires_a_valid_key_or_active_bearer(monkeypatch):
    monkeypatch.setattr(openai_routes, "get_settings", lambda: SimpleNamespace(harness_api_key="configured-key"))

    async def identity(request):
        valid_bearer = request.headers.get("Authorization") == "Bearer valid"
        valid_cookie = request.cookies.get("ontol_access_token") == "valid"
        return {"user_id": "active"} if valid_bearer or valid_cookie else None

    async def reason(_body):
        return {"ok": True}

    monkeypatch.setattr(openai_routes, "get_active_request_identity", identity)
    monkeypatch.setattr(openai_routes._service, "reason", reason)
    app = FastAPI()
    app.include_router(openai_routes.router, prefix="/v1")

    async def check():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.post("/v1/reason", json={})).status_code == 401
            assert (await client.post("/v1/reason", json={}, headers={"X-Ontol-API-Key": "wrong"})).status_code == 401
            assert (await client.post("/v1/reason", json={}, headers={"X-Ontol-API-Key": b"\xff"})).status_code == 401
            empty_bearer = await client.post(
                "/v1/reason", json={}, headers={"Authorization": "Bearer "}, cookies={"ontol_access_token": "valid"}
            )
            assert empty_bearer.status_code == 401
            valid_key = await client.post("/v1/reason", json={}, headers={"X-Ontol-API-Key": "configured-key"})
            assert valid_key.status_code == 200
            valid_bearer = await client.post("/v1/reason", json={}, headers={"Authorization": "Bearer valid"})
            assert valid_bearer.status_code == 200

    asyncio.run(check())


def test_local_rate_limit_applies_when_redis_is_unavailable(monkeypatch):
    monkeypatch.setattr(rate_limiter, "get_settings", lambda: SimpleNamespace(rate_limit_per_minute=2))

    async def unavailable(*_args):
        return None

    async def response(_request):
        return JSONResponse({"ok": True})

    monkeypatch.setattr(rate_limiter, "rate_limit_hit", unavailable)
    middleware = rate_limiter.RateLimiterMiddleware(app=None)
    request = Request({
        "type": "http", "method": "POST", "path": "/api/v1/sys/auth/login",
        "headers": [], "client": ("192.0.2.1", 1234),
    })

    async def check():
        assert (await middleware.dispatch(request, response)).status_code == 200
        assert (await middleware.dispatch(request, response)).status_code == 200
        blocked = await middleware.dispatch(request, response)
        assert blocked.status_code == 429
        assert blocked.headers["Retry-After"] == "60"

    asyncio.run(check())


def test_rate_limit_counts_rejected_auth_requests(monkeypatch):
    monkeypatch.setattr(rate_limiter, "get_settings", lambda: SimpleNamespace(rate_limit_per_minute=2))

    async def unavailable(*_args):
        return None

    monkeypatch.setattr(rate_limiter, "rate_limit_hit", unavailable)
    app = FastAPI()
    app.add_middleware(AuthMiddleware)
    app.add_middleware(rate_limiter.RateLimiterMiddleware)

    @app.get("/api/v1/private")
    def private():
        return {"ok": True}

    async def check():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get("/api/v1/private")).status_code == 401
            assert (await client.get("/api/v1/private")).status_code == 401
            assert (await client.get("/api/v1/private")).status_code == 429

    asyncio.run(check())


def test_rebuild_keeps_old_index_on_graph_or_write_failure(monkeypatch):
    class Collection:
        def __init__(self, name, fail=False):
            self.name = name
            self.ids = ["old"] if name == onto_index_service._COLLECTION_NAME else []
            self.fail = fail
            self.calls = 0

        def upsert(self, *, ids, **_kwargs):
            self.calls += 1
            if self.fail and self.calls == 2:
                raise RuntimeError("write failed")
            self.ids.extend(ids)

        def count(self):
            return len(self.ids)

        def modify(self, *, name):
            self.name = name

    class Client:
        def __init__(self):
            self.collections = {}

        def create_collection(self, name):
            collection = Collection(name, fail=True)
            self.collections[name] = collection
            return collection

        def delete_collection(self, name):
            key = next(key for key, collection in self.collections.items() if collection.name == name)
            del self.collections[key]

    collection = Collection(onto_index_service._COLLECTION_NAME)
    client = Client()
    monkeypatch.setattr(onto_index_service, "_col", lambda: collection)
    monkeypatch.setattr(onto_index_service, "get_client", lambda: client)

    async def unavailable_graph():
        raise RuntimeError("graph unavailable")

    monkeypatch.setattr(neo4j, "get_driver", unavailable_graph)
    with pytest.raises(RuntimeError, match="graph unavailable"):
        asyncio.run(onto_index_service.rebuildIndex())
    assert collection.ids == ["old"]

    class Result:
        async def data(self):
            return [{"snowflake_id": index, "name": "node"} for index in range(1, 502)]

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            pass

        async def run(self, *_args, **_kwargs):
            return Result()

    class Driver:
        def session(self):
            return Session()

    async def available_graph():
        return Driver()

    monkeypatch.setattr(neo4j, "get_driver", available_graph)
    calls = 0

    async def paged_run(self, *_args, **_kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            return Result()

        class EmptyResult:
            async def data(self):
                return []

        return EmptyResult()

    monkeypatch.setattr(Session, "run", paged_run)
    with pytest.raises(RuntimeError, match="write failed"):
        asyncio.run(onto_index_service.rebuildIndex())
    assert collection.ids == ["old"]
    assert collection.name == onto_index_service._COLLECTION_NAME
    assert client.collections == {}


def test_rebuild_pages_graph_and_swaps_complete_index(monkeypatch):
    nodes = [{"snowflake_id": index, "name": str(index)} for index in range(1, 502)]

    class Collection:
        def __init__(self, name):
            self.name = name
            self.ids = ["stale"] if name == onto_index_service._COLLECTION_NAME else []

        def upsert(self, *, ids, **_kwargs):
            self.ids.extend(ids)

        def count(self):
            return len(self.ids)

        def modify(self, *, name):
            self.name = name

    class Client:
        def __init__(self):
            self.collections = {}

        def create_collection(self, name):
            collection = Collection(name)
            self.collections[name] = collection
            return collection

        def delete_collection(self, name):
            key = next(key for key, collection in self.collections.items() if collection.name == name)
            del self.collections[key]

    collection = Collection(onto_index_service._COLLECTION_NAME)
    client = Client()
    client.collections[collection.name] = collection
    monkeypatch.setattr(onto_index_service, "_col", lambda: collection)
    monkeypatch.setattr(onto_index_service, "get_client", lambda: client)

    class Result:
        def __init__(self, batch):
            self.batch = batch

        async def data(self):
            return self.batch

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            pass

        async def run(self, *_args, last_id):
            return Result([node for node in nodes if node["snowflake_id"] > last_id][:500])

    class Driver:
        def session(self):
            return Session()

    async def get_driver():
        return Driver()

    monkeypatch.setattr(neo4j, "get_driver", get_driver)
    assert asyncio.run(onto_index_service.rebuildIndex()) == 501
    promoted = next(iter(client.collections.values()))
    assert promoted.name == onto_index_service._COLLECTION_NAME
    assert len(promoted.ids) == 501
    assert "stale" not in promoted.ids
