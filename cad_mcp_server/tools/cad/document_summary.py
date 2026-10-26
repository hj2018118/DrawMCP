"""文档 相关模块。"""

from __future__ import annotations

from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.common import bridge_result, text_result
from cad_mcp_server.tools.validation import InvalidArguments, get_str


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """向工具注册表注册本模块提供的工具。"""
    
    async def get_document_summary(_: dict[str, Any]) -> dict[str, Any]:
        """获取文档相关逻辑。"""
        
        r = await bridge.get_document_summary()
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.get_document_summary",
            description="Get document summary (counts/extents/resources if supported by backend).",
            input_schema={"type": "object", "properties": {}, "required": []},
            handler=get_document_summary,
        )
    )

    async def get_layout_info(args: dict[str, Any]) -> dict[str, Any]:
        """获取get_layout_info相关逻辑。"""
        
        try:
            name = get_str(args, "name", required=False, allow_empty=False)
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )
        r = await bridge.get_layout_info(name=name)
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.get_layout_info",
            description="Get layout info by name (if supported by backend).",
            input_schema={"type": "object", "properties": {"name": {"type": "string"}}, "required": []},
            handler=get_layout_info,
        )
    )

