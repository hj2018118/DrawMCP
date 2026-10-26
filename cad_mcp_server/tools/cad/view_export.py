"""视图、导出 相关模块。"""

from __future__ import annotations

from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.common import bridge_result, validated
from cad_mcp_server.tools.validation import get_str


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """向工具注册表注册本模块提供的工具。"""
    
    async def zoom_extents(_: dict[str, Any]) -> dict[str, Any]:
        """缩放zoom_extents相关逻辑。"""
        
        r = await bridge.zoom_extents()
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.zoom_extents",
            description="Zoom to extents.",
            input_schema={"type": "object", "properties": {}, "required": []},
            handler=zoom_extents,
        )
    )

    async def export_pdf(args: dict[str, Any]) -> dict[str, Any]:
        """导出导出相关逻辑。"""
        
        output_path = get_str(args, "output_path")
        layout = get_str(args, "layout", required=False)
        r = await bridge.export_pdf(output_path=str(output_path), layout=layout)
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.export_pdf",
            description="Export current drawing to PDF.",
            input_schema={
                "type": "object",
                "properties": {
                    "output_path": {"type": "string", "description": "Output pdf path"},
                    "layout": {"type": "string", "description": "Optional layout name"},
                },
                "required": ["output_path"],
            },
            handler=validated(export_pdf),
        )
    )
