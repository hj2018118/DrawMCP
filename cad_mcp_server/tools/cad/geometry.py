"""几何 相关模块。"""

from __future__ import annotations

from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.common import bridge_result, validated
from cad_mcp_server.tools.validation import (
    InvalidArguments,
    get_bool,
    get_float,
    get_polyline_points,
    get_str,
)


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """向工具注册表注册本模块提供的工具。"""
    
    async def draw_line(args: dict[str, Any]) -> dict[str, Any]:
        """绘制draw_line相关逻辑。"""
        
        x1 = get_float(args, "x1")
        y1 = get_float(args, "y1")
        x2 = get_float(args, "x2")
        y2 = get_float(args, "y2")
        if (float(x2) - float(x1)) ** 2 + (float(y2) - float(y1)) ** 2 < 1e-12:
            # 起终点重合的零长度线会被 CAD 接受成脏数据（实测 ok:true 落图）
            raise InvalidArguments("x1,y1 与 x2,y2 重合，零长度直线没有意义", field="x2")
        layer = get_str(args, "layer", required=False)
        r = await bridge.draw_line(x1=float(x1), y1=float(y1), x2=float(x2), y2=float(y2), layer=layer)
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.draw_line",
            description="Draw a line.",
            input_schema={
                "type": "object",
                "properties": {
                    "x1": {"type": "number", "description": "Start X"},
                    "y1": {"type": "number", "description": "Start Y"},
                    "x2": {"type": "number", "description": "End X"},
                    "y2": {"type": "number", "description": "End Y"},
                    "layer": {"type": "string", "description": "Optional layer name"},
                },
                "required": ["x1", "y1", "x2", "y2"],
            },
            handler=validated(draw_line),
        )
    )

    async def draw_polyline(args: dict[str, Any]) -> dict[str, Any]:
        """绘制draw_polyline相关逻辑。"""
        
        points = get_polyline_points(args, "points")
        closed = bool(get_bool(args, "closed", required=False) or False)
        if closed and len({tuple(p) for p in points}) < 3:
            # 只有两个不同顶点的"闭合"多段线是零面积闭环：它能骗过 hatch 的闭合边界闸门，
            # 而 measure_area 会返回 0
            raise InvalidArguments("闭合多段线至少需要 3 个不同顶点，否则面积为 0", field="points")
        layer = get_str(args, "layer", required=False)
        r = await bridge.draw_polyline(points=points, closed=closed, layer=layer)
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.draw_polyline",
            description="Draw a 2D polyline.",
            input_schema={
                "type": "object",
                "properties": {
                    "points": {
                        "type": "array",
                        "description": "Vertices as [[x,y], [x,y,bulge], ...] (bulge optional)",
                        "items": {"type": "array", "minItems": 2, "maxItems": 3, "items": {"type": "number"}},
                        "minItems": 2,
                    },
                    "closed": {"type": "boolean", "description": "Close polyline", "default": False},
                    "layer": {"type": "string", "description": "Optional layer name"},
                },
                "required": ["points"],
            },
            handler=validated(draw_polyline),
        )
    )

    async def draw_circle(args: dict[str, Any]) -> dict[str, Any]:
        """绘制draw_circle相关逻辑。"""
        
        center_x = get_float(args, "center_x")
        center_y = get_float(args, "center_y")
        radius = get_float(args, "radius", positive=True)
        layer = get_str(args, "layer", required=False)
        r = await bridge.draw_circle(center_x=float(center_x), center_y=float(center_y), radius=float(radius), layer=layer)
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.draw_circle",
            description="Draw a circle.",
            input_schema={
                "type": "object",
                "properties": {
                    "center_x": {"type": "number", "description": "Center X"},
                    "center_y": {"type": "number", "description": "Center Y"},
                    "radius": {"type": "number", "description": "Radius"},
                    "layer": {"type": "string", "description": "Optional layer name"},
                },
                "required": ["center_x", "center_y", "radius"],
            },
            handler=validated(draw_circle),
        )
    )

    async def draw_rectangle(args: dict[str, Any]) -> dict[str, Any]:
        """绘制draw_rectangle相关逻辑。"""
        
        x = get_float(args, "x")
        y = get_float(args, "y")
        width = get_float(args, "width", positive=True)
        height = get_float(args, "height", positive=True)
        rotation_deg = get_float(args, "rotation_deg", required=False)
        layer = get_str(args, "layer", required=False)
        r = await bridge.draw_rectangle(
            x=float(x),
            y=float(y),
            width=float(width),
            height=float(height),
            rotation_deg=0.0 if rotation_deg is None else float(rotation_deg),
            layer=layer,
        )
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.draw_rectangle",
            description="Draw a rectangle (x,y,width,height).",
            input_schema={
                "type": "object",
                "properties": {
                    "x": {"type": "number", "description": "Insert X"},
                    "y": {"type": "number", "description": "Insert Y"},
                    "width": {"type": "number", "description": "Width"},
                    "height": {"type": "number", "description": "Height"},
                    "rotation_deg": {"type": "number", "description": "Rotation in degrees", "default": 0.0},
                    "layer": {"type": "string", "description": "Optional layer name"},
                },
                "required": ["x", "y", "width", "height"],
            },
            handler=validated(draw_rectangle),
        )
    )

    async def draw_arc(args: dict[str, Any]) -> dict[str, Any]:
        """绘制draw_arc相关逻辑。"""
        
        center_x = get_float(args, "center_x")
        center_y = get_float(args, "center_y")
        radius = get_float(args, "radius", positive=True)
        start_angle_deg = get_float(args, "start_angle_deg")
        end_angle_deg = get_float(args, "end_angle_deg")
        layer = get_str(args, "layer", required=False)
        r = await bridge.draw_arc(
            center_x=float(center_x),
            center_y=float(center_y),
            radius=float(radius),
            start_angle_deg=float(start_angle_deg),
            end_angle_deg=float(end_angle_deg),
            layer=layer,
        )
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.draw_arc",
            description="Draw an arc by center+radius+start/end angles (degrees, CCW).",
            input_schema={
                "type": "object",
                "properties": {
                    "center_x": {"type": "number", "description": "Center X"},
                    "center_y": {"type": "number", "description": "Center Y"},
                    "radius": {"type": "number", "description": "Radius"},
                    "start_angle_deg": {"type": "number", "description": "Start angle in degrees"},
                    "end_angle_deg": {"type": "number", "description": "End angle in degrees"},
                    "layer": {"type": "string", "description": "Optional layer name"},
                },
                "required": ["center_x", "center_y", "radius", "start_angle_deg", "end_angle_deg"],
            },
            handler=validated(draw_arc),
        )
    )
