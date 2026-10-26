"""模块功能封装。"""

from __future__ import annotations

from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.common import bridge_result, validated
from cad_mcp_server.tools.validation import InvalidArguments, get_bool, get_float, get_int, get_str


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """向工具注册表注册本模块提供的工具。"""
    
    async def hatch(args: dict[str, Any]) -> dict[str, Any]:
        """执行hatch相关逻辑。"""
        
        boundary_entity_id = get_str(args, "boundary_entity_id")
        pattern = get_str(args, "pattern")
        scale = get_float(args, "scale", required=False, positive=True)
        angle_deg = get_float(args, "angle_deg", required=False)
        color_aci = get_int(args, "color_aci", required=False, minimum=0, maximum=256)
        layer = get_str(args, "layer", required=False)
        r = await bridge.hatch(
            boundary_entity_id=str(boundary_entity_id),
            pattern=str(pattern),
            scale=1.0 if scale is None else float(scale),
            angle_deg=0.0 if angle_deg is None else float(angle_deg),
            color_aci=color_aci,
            layer=layer,
        )
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.hatch",
            description="Hatch a closed boundary entity. Returns hatch entity_id.",
            input_schema={
                "type": "object",
                "properties": {
                    "boundary_entity_id": {"type": "string", "description": "Boundary entity id (Handle)"},
                    "pattern": {"type": "string", "description": "Hatch pattern name (e.g. ANSI31, SOLID)"},
                    "scale": {"type": "number", "description": "Pattern scale", "default": 1.0},
                    "angle_deg": {"type": "number", "description": "Pattern angle in degrees", "default": 0.0},
                    "color_aci": {"type": "integer", "description": "ACI color index (0-256)"},
                    "layer": {"type": "string", "description": "Optional layer name"},
                },
                "required": ["boundary_entity_id", "pattern"],
            },
            handler=validated(hatch),
        )
    )

    async def fillet_lines(args: dict[str, Any]) -> dict[str, Any]:
        """执行fillet_lines相关逻辑。"""
        
        line1_entity_id = get_str(args, "line1_entity_id")
        line2_entity_id = get_str(args, "line2_entity_id")
        radius = get_float(args, "radius", positive=True)
        trim = get_bool(args, "trim", required=False)
        r = await bridge.fillet_lines(
            line1_entity_id=str(line1_entity_id),
            line2_entity_id=str(line2_entity_id),
            radius=float(radius),
            trim=True if trim is None else trim,
        )
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.fillet_lines",
            description="Fillet two LINE entities. Returns fillet ARC entity_id.",
            input_schema={
                "type": "object",
                "properties": {
                    "line1_entity_id": {"type": "string", "description": "Line1 entity id (Handle)"},
                    "line2_entity_id": {"type": "string", "description": "Line2 entity id (Handle)"},
                    "radius": {"type": "number", "description": "Fillet radius"},
                    "trim": {"type": "boolean", "description": "Trim lines to fillet", "default": True},
                },
                "required": ["line1_entity_id", "line2_entity_id", "radius"],
            },
            handler=validated(fillet_lines),
        )
    )

    async def chamfer_lines(args: dict[str, Any]) -> dict[str, Any]:
        """执行chamfer_lines相关逻辑。"""
        
        line1_entity_id = get_str(args, "line1_entity_id")
        line2_entity_id = get_str(args, "line2_entity_id")
        d1 = get_float(args, "d1", minimum=0)
        d2 = get_float(args, "d2", minimum=0)
        if d1 <= 0 and d2 <= 0:
            # d1=d2=0 会让插件画出一条零长度的倒角线（起终点都是交点）
            raise InvalidArguments("d1 与 d2 不能同时为 0，否则倒角退化成零长度线", field="d1")
        trim = get_bool(args, "trim", required=False)
        r = await bridge.chamfer_lines(
            line1_entity_id=str(line1_entity_id),
            line2_entity_id=str(line2_entity_id),
            d1=float(d1),
            d2=float(d2),
            trim=True if trim is None else trim,
        )
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.chamfer_lines",
            description="Chamfer two LINE entities. Returns chamfer LINE entity_id.",
            input_schema={
                "type": "object",
                "properties": {
                    "line1_entity_id": {"type": "string", "description": "Line1 entity id (Handle)"},
                    "line2_entity_id": {"type": "string", "description": "Line2 entity id (Handle)"},
                    "d1": {"type": "number", "description": "Distance on line1"},
                    "d2": {"type": "number", "description": "Distance on line2"},
                    "trim": {"type": "boolean", "description": "Trim lines to chamfer", "default": True},
                },
                "required": ["line1_entity_id", "line2_entity_id", "d1", "d2"],
            },
            handler=validated(chamfer_lines),
        )
    )
