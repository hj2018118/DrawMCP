"""测量 相关模块。"""

from __future__ import annotations

from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.common import bridge_result, text_result
from cad_mcp_server.tools.validation import InvalidArguments, get_float, get_int, get_str


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """向工具注册表注册本模块提供的工具。"""
    
    # 测量类的正文以前只回一句 `ok`（真机 T85 的卡面上读不到量出来的数）——
    # 「正文必须把得数写出来」这条口径原本只收了计算族与取数分页，这里补齐。
    # 不写死字段名：三种后端给的键分别是 distance/length/area/value，按实际返回摊出来。
    _META_KEYS = {"bridge_mode", "entity_id", "kind", "ok", "error", "message", "hint", "units", "unit"}

    def measure_text(tool: str, data: object) -> str:
        vals: list[str] = []

        def collect(node: object) -> None:
            if not isinstance(node, dict):
                return
            for key, val in node.items():
                if key in _META_KEYS or val is None or isinstance(val, (str, bool, list)):
                    continue
                if isinstance(val, dict):
                    # 真机 AutoCAD 会把量值再包一层 data.data（T66 卡面只剩 ok）：往里走一层
                    collect(val)
                    continue
                vals.append(f"{key}={val}")

        collect(data)
        return f"{tool}：" + ("、".join(vals[:4]) if vals else "ok")

    async def measure_distance(args: dict[str, Any]) -> dict[str, Any]:
        """执行测量相关逻辑。"""
        
        try:
            x1 = get_float(args, "x1")
            y1 = get_float(args, "y1")
            x2 = get_float(args, "x2")
            y2 = get_float(args, "y2")
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )
        r = await bridge.measure_distance(x1=float(x1 or 0), y1=float(y1 or 0), x2=float(x2 or 0), y2=float(y2 or 0))
        return bridge_result(r, ok_text=measure_text("cad.measure_distance", getattr(r, "data", None)))

    reg.register(
        ToolDef(
            name="cad.measure_distance",
            description="Measure distance between two points.",
            input_schema={
                "type": "object",
                "properties": {"x1": {"type": "number"}, "y1": {"type": "number"}, "x2": {"type": "number"}, "y2": {"type": "number"}},
                "required": ["x1", "y1", "x2", "y2"],
            },
            handler=measure_distance,
        )
    )

    async def measure_polyline_length(args: dict[str, Any]) -> dict[str, Any]:
        """执行测量相关逻辑。"""
        
        try:
            entity_id = get_str(args, "entity_id")
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )
        r = await bridge.measure_entity(entity_id=entity_id or "", kind="length")
        return bridge_result(r, ok_text=measure_text("cad.measure_polyline_length",
                                                      getattr(r, "data", None)))

    reg.register(
        ToolDef(
            name="cad.measure_polyline_length",
            description="Measure polyline length by entity id.",
            input_schema={"type": "object", "properties": {"entity_id": {"type": "string"}}, "required": ["entity_id"]},
            handler=measure_polyline_length,
        )
    )

    async def measure_area(args: dict[str, Any]) -> dict[str, Any]:
        """执行测量相关逻辑。"""
        
        try:
            entity_id = get_str(args, "entity_id")
        except InvalidArguments as e:
            return text_result(
                e.message,
                is_error=True,
                ok=False,
                error={"type": "invalid_arguments", "message": e.message, "details": e.as_details()},
            )
        r = await bridge.measure_entity(entity_id=entity_id or "", kind="area")
        return bridge_result(r, ok_text=measure_text("cad.measure_area", getattr(r, "data", None)))

    reg.register(
        ToolDef(
            name="cad.measure_area",
            description="Measure area by entity id (closed polyline/hatch/region depending on CAD).",
            input_schema={"type": "object", "properties": {"entity_id": {"type": "string"}}, "required": ["entity_id"]},
            handler=measure_area,
        )
    )

