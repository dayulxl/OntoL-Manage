"""MCP 管理域的持久化与 Agent 工具授权契约。"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pytest

from business.mcp import management_service
from business.mcp.client import MCPClient
from business.mcp.config import MCPServerConfig
from infrastructure.db import db_driver
from infrastructure.db.drivers.sqlite_driver import SQLiteDriver
from infrastructure.db.sqlite_db import create_sqlite_db


def test_registered_service_and_tool_authorization_control_client_config(tmp_path):
    db_path = tmp_path / "mcp.db"
    previous = db_driver._driver_instance
    db_driver._driver_instance = SQLiteDriver(str(db_path))
    try:
        asyncio.run(create_sqlite_db(str(db_path)))
        server = management_service.create_server({
            "name": "inventory_tools",
            "description": "库存查询", "transport": "streamable_http",
            "endpoint": "https://mcp.example.test/mcp", "headers": {"Authorization": "Bearer secret"},
        })

        # 对外返回不包含密文或明文凭据。
        assert "headers_cipher" not in server
        assert server["headers_configured"] is True

        from infrastructure.db import mcp_repo
        mcp_repo.replace_tools(server["id"], [{
            "id": "tool-1", "name": "get_stock", "description": "查询库存",
            "input_schema_json": "{}", "annotations_json": "{}", "enabled": 1,
        }])
        mcp_repo.update_server(server["id"], {"discovery_completed": 1})
        assert management_service.load_enabled_server_configs()["inventory_tools"].tool_whitelist == ["get_stock"]

        management_service.set_tool_enabled(server["id"], "tool-1", False)
        assert management_service.load_enabled_server_configs()["inventory_tools"].tool_whitelist == []

        management_service.update_server(server["id"], {"enabled": False})
        assert "inventory_tools" not in management_service.load_enabled_server_configs()
        assert management_service.list_audit(server["id"])
    finally:
        db_driver._driver_instance = previous


def test_new_server_is_denied_until_discovery_and_archive_preserves_audit(tmp_path):
    db_path = tmp_path / "mcp.db"
    previous = db_driver._driver_instance
    db_driver._driver_instance = SQLiteDriver(str(db_path))
    try:
        asyncio.run(create_sqlite_db(str(db_path)))
        server = management_service.create_server({
            "name": "approval_required", "transport": "streamable_http",
            "endpoint": "https://mcp.example.test/mcp",
        }, actor_id="admin")
        assert management_service.load_enabled_server_configs()["approval_required"].tool_whitelist == []

        management_service.delete_server(server["id"], actor_id="admin")
        from infrastructure.db import mcp_repo
        raw = mcp_repo.get_server(server["id"])
        assert raw and raw["status"] == "deleted"
        assert mcp_repo.list_audit(server["id"])
    finally:
        db_driver._driver_instance = previous


def test_management_forces_tool_prefix_and_rejects_credentials_in_stdio_args(tmp_path, monkeypatch):
    db_path = tmp_path / "mcp.db"
    previous = db_driver._driver_instance
    db_driver._driver_instance = SQLiteDriver(str(db_path))
    monkeypatch.setattr(
        management_service,
        "_validate_stdio",
        lambda command, working_directory: None,
    )
    try:
        asyncio.run(create_sqlite_db(str(db_path)))
        with pytest.raises(ValueError, match="工具名前缀"):
            management_service.create_server({
                "name": "no_prefix", "transport": "streamable_http",
                "endpoint": "https://mcp.example.test/mcp", "tool_name_prefix": False,
            })
        with pytest.raises(management_service.MCPManagementError, match="命令参数不能携带凭据"):
            management_service.create_server({
                "name": "unsafe_stdio", "transport": "stdio", "command": "python",
                "args": ["-m", "server", "--api-key=secret"],
            })
    finally:
        db_driver._driver_instance = previous


@pytest.mark.asyncio
async def test_mcp_client_discovers_and_invokes_a_stdio_tool():
    fixture = Path(__file__).with_name("fixtures") / "mcp_stdio_server.py"
    config = MCPServerConfig(
        name="integration",
        transport="stdio",
        command=sys.executable,
        args=[str(fixture)],
        tool_whitelist=["echo_mcp"],
    )
    async with MCPClient({"integration": config}) as client:
        tools = client.get_tools()
        assert [tool.name for tool in tools] == ["integration__echo_mcp"]
        assert await tools[0].ainvoke({"value": "ok"}) == "echo:ok"
