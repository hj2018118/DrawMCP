"""模块功能封装。"""

from __future__ import annotations

from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.common import bridge_result


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """向工具注册表注册本模块提供的工具。"""
    
    async def cad_ping(_: dict[str, Any]) -> dict[str, Any]:
        """执行CAD相关逻辑。"""
        
        r = await bridge.health()
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.ping",
            description="Check MCP server to CAD bridge connectivity.",
            input_schema={"type": "object", "properties": {}, "required": []},
            handler=cad_ping,
        )
    )

    async def list_documents(_: dict[str, Any]) -> dict[str, Any]:
        """列出list_documents相关逻辑。"""
        
        r = await bridge.list_documents()
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.list_documents",
            description="List opened CAD documents.",
            input_schema={"type": "object", "properties": {}, "required": []},
            handler=list_documents,
        )
    )
