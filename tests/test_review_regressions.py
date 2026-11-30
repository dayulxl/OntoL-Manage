"""Regression tests for failures found during the platform review."""

import asyncio
import json

from business import i18n
from business.audit import audit_service
from business.tool import graph_deleter
from business.upload import import_service


def test_default_locale_uses_declared_constant():
    assert i18n.default_locale() == i18n.DEFAULT_LOCALE


def test_graph_snapshot_uses_requested_id_and_formats_outgoing_neighbor(monkeypatch):
    calls = []

    class Result:
        def __init__(self, rows):
            self.rows = rows

        async def single(self):
            return self.rows[0] if self.rows else None

        def __aiter__(self):
            async def rows():
                for row in self.rows:
                    yield row

            return rows()

    class Session:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            pass

        async def run(self, query, **params):
            calls.append(params)
            if "labels(n)" in query:
                return Result([{"sf": 42, "labels": ["M_ENTITY"], "props": {"name": "A"}}])
            if "MATCH (n)-[e]->(m)" in query:
                return Result([{
                    "etype": "R_LINK", "eid": 7, "eprops": {}, "neighbor_sf": 43,
                    "neighbor_name": "B", "neighbor_type": "M_ENTITY", "neighbor_cv": None,
                }])
            return Result([])

    class Driver:
        def session(self):
            return Session()

    async def get_driver():
        return Driver()

    monkeypatch.setattr(graph_deleter, "get_driver", get_driver)
    snapshot = asyncio.run(graph_deleter._query_node_snapshot(42))

    assert calls == [{"sf": 42}] * 3
    assert snapshot["out_edges"][0]["neighbor_sf"] == 43
    assert "#42 --[R_LINK]--> #43" in graph_deleter._format_snapshot([snapshot])


def test_failed_audit_import_returns_error_without_masking_it(monkeypatch):
    monkeypatch.setattr(audit_service, "get_audit_log", lambda _id: {
        "audit_status": audit_service.AUDIT_STATUS_PENDING,
        "input_snapshot": json.dumps({"entity": {"name": "A"}}),
    })

    async def fail_import(*_args, **_kwargs):
        raise RuntimeError("graph unavailable")

    monkeypatch.setattr(import_service, "import_entities_to_graph", fail_import)
    result = asyncio.run(audit_service.approve_pending_import("audit-1"))

    assert result == {"ok": False, "message": "导入失败: graph unavailable"}
