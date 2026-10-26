"""模块功能封装。"""

from __future__ import annotations

from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.common import bridge_result


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """向工具注册表注册本模块提供的工具。"""
    
    async def list_linetypes(_: dict[str, Any]) -> dict[str, Any]:
        """列出list_linetypes相关逻辑。"""
        
        r = await bridge.list_linetypes()
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.list_linetypes",
            description="List linetypes (if supported by backend).",
            input_schema={"type": "object", "properties": {}, "required": []},
            handler=list_linetypes,
        )
    )

    async def list_text_styles(_: dict[str, Any]) -> dict[str, Any]:
        """列出文字相关逻辑。"""
        
        r = await bridge.list_text_styles()
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.list_text_styles",
            description="List text styles (if supported by backend).",
            input_schema={"type": "object", "properties": {}, "required": []},
            handler=list_text_styles,
        )
    )

    async def list_dim_styles(_: dict[str, Any]) -> dict[str, Any]:
        """列出list_dim_styles相关逻辑。"""
        
        r = await bridge.list_dim_styles()
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.list_dim_styles",
            description="List dimension styles (if supported by backend).",
            input_schema={"type": "object", "properties": {}, "required": []},
            handler=list_dim_styles,
        )
    )
