"""模块功能封装。"""

from __future__ import annotations

import math
from typing import Any

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.common import bridge_result, validated
from cad_mcp_server.tools.validation import InvalidArguments, get_float, get_str

DIMENSION_MODES = {"aligned", "horizontal", "vertical"}
# 给定点到底是「字的左边线」还是「字的视觉中心」，两家 CAD 默认都是前者；
# 把坐标对齐到块中心时这两种写法差半个字宽，必须让调用方显式选。
TEXT_ALIGN_MODES = {"left", "center"}


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """向工具注册表注册本模块提供的工具。"""
    
    async def add_text(args: dict[str, Any]) -> dict[str, Any]:
        """添加文字相关逻辑。"""
        
        # x/y 不再无条件必填：给了 on_entity_id 还要凑一对坐标，等于让调用方去抄它抄不准的数
        x = get_float(args, "x", required=False)
        y = get_float(args, "y", required=False)
        text = get_str(args, "text", allow_empty=True)
        height = get_float(args, "height", positive=True)
        if "rotation" in args:
            # 旧键名不能当没看见：静默忽略会让文字按 0° 画出去，调用方收到 ok
            raise InvalidArguments(
                "rotation 已改名 rotation_deg（单位：度）",
                field="rotation",
                details={"use": "rotation_deg"},
            )
        rotation_deg = get_float(args, "rotation_deg", required=False)
        layer = get_str(args, "layer", required=False)
        # 不传就是让插件按中文兜底挑样式，服务端不许替它填默认名
        style = get_str(args, "style", required=False)
        align = get_str(args, "align", required=False)
        if align is not None:
            key = align.strip().lower()
            if key not in TEXT_ALIGN_MODES:
                raise InvalidArguments(
                    "align 只认 left 或 center（center：你给的 x,y 是字的视觉中心；"
                    f"left：x,y 是字的左边线，字会整体偏右半个字宽），你给的是 {align}",
                    field="align",
                    details={"use": "left 或 center"},
                )
            align = key
        # 锚到某个对象的中心：坐标由这张图自己算。实测模型抄 500 个中心坐标时是拿等差数列
        # 外推的（0/50 命中、中位偏 161 个单位），所以给它一条不用写坐标的路。
        on_entity_id = get_str(args, "on_entity_id", required=False)
        xy_ignored: dict[str, Any] | None = None
        if on_entity_id:
            if args.get("x") is not None or args.get("y") is not None:
                # 真机 22:30 那一轮：模型找到了 on_entity_id，却把它和 x,y 一起发来。
                # 我当时是硬拒，连拒三次被断路器判死整轮——加能力不该顺手把入口收紧。
                # 现在按对象算中心（它要的就是这个），被丢掉的坐标原样点名，不许静默。
                xy_ignored = {"x": args.get("x"), "y": args.get("y")}
            x = None
            y = None
        elif x is None or y is None:
            raise InvalidArguments(
                "cad.add_text 要定位就得给 x 与 y，或者改给 on_entity_id（文字中心自动落在该对象的中心上）",
                field="x" if x is None else "y",
                details={"use": "x + y，或 on_entity_id"},
            )
        r = await bridge.add_text(
            x=None if x is None else float(x),
            y=None if y is None else float(y),
            text=str(text),
            height=float(height),
            rotation_deg=0.0 if rotation_deg is None else float(rotation_deg),
            layer=layer,
            style=style,
            align=align,
            on_entity_id=on_entity_id,
        )
        out = bridge_result(r)
        if xy_ignored is not None and out.get("ok") is True:
            data = out.get("data") if isinstance(out.get("data"), dict) else {}
            data["xy_ignored"] = xy_ignored
            data["xy_ignored_note"] = (
                f"你同时写了 x,y 与 on_entity_id：中心按 {on_entity_id} 这个对象算，"
                f"你写的坐标 {xy_ignored} 没有生效（要按你写的点放就别传 on_entity_id）")
            out["data"] = data
        # 锚点模式下桥端整键不发 x/y：老插件按 body["x"] 直取会抛 KeyNotFound。
        # 那句 .NET 原话（"给定关键字不在字典中"）谁都推不出是插件版本旧，这里点名出路；
        # 只认这一种错误，句柄不存在（entity not found）不套这条hint——那是另一回事。
        if on_entity_id and out.get("ok") is not True:
            data = out.get("data") if isinstance(out.get("data"), dict) else {}
            low = str(data.get("error") or "").lower()
            if "keynotfound" in low and not str(data.get("hint") or "").strip():
                out["data"] = {**data, "hint": (
                    "这次没有落图。on_entity_id 需要插件构建：旧插件读不到 x/y 就抛这个异常。"
                    "要么重启 CAD 重新 NETLOAD 新 DLL，要么退回自己传 x/y"
                    "（坐标从 cad.list_entities 回传的 bounds 里取，别自己算）")}
        return out

    reg.register(
        ToolDef(
            name="cad.add_text",
            description="Add single-line text.",
            input_schema={
                "type": "object",
                "properties": {
                    "x": {"type": "number", "description": "Insert X（与 on_entity_id 二选一）"},
                    "y": {"type": "number", "description": "Insert Y（与 on_entity_id 二选一）"},
                    "text": {"type": "string", "description": "Text content"},
                    "height": {"type": "number", "description": "Text height"},
                    "on_entity_id": {"type": "string",
                                     "description": "把文字定位到**这个对象的中心**：坐标由 CAD 按该对象的几何范围算，"
                                                    "调用方不写 x/y，align 默认 center。"
                                                    "句柄用 cad.list_entities 查，别凭记忆编"},
                    "rotation_deg": {"type": "number", "description": "Rotation in degrees", "default": 0.0},
                    "layer": {"type": "string", "description": "Optional layer name"},
                    "style": {"type": "string", "description": "Optional existing text style name; omit to let the CAD side pick a Chinese-capable style"},
                    "align": {"type": "string", "enum": ["left", "center"], "default": "left", "description": "Which end of the text the given x,y anchors: left means x,y is the left edge on the baseline; center means x,y is the visual middle of the text (use center when labelling the centre of a block or shape)"},
                },
                "required": ["text", "height"],
            },
            handler=validated(add_text),
        )
    )

    async def add_dimension(args: dict[str, Any]) -> dict[str, Any]:
        """添加标注相关逻辑。"""
        
        x1 = get_float(args, "x1")
        y1 = get_float(args, "y1")
        x2 = get_float(args, "x2")
        y2 = get_float(args, "y2")
        raw_offset = get_float(args, "offset", required=False)
        if raw_offset is None:
            dist = math.hypot(x2 - x1, y2 - y1)
            offset = dist * 0.1 if dist > 0 else 1.0
        else:
            offset = float(raw_offset)
        mode = (get_str(args, "mode", required=False) or "aligned").strip().lower()
        if mode not in DIMENSION_MODES:
            raise InvalidArguments("mode must be one of: aligned, horizontal, vertical", field="mode")
        text_height = get_float(args, "text_height", required=False)
        layer = get_str(args, "layer", required=False)
        r = await bridge.add_dimension(
            x1=float(x1),
            y1=float(y1),
            x2=float(x2),
            y2=float(y2),
            offset=float(offset),
            mode=mode,
            text_height=float(text_height) if text_height is not None else None,
            layer=layer,
        )
        return bridge_result(r)

    reg.register(
        ToolDef(
            name="cad.add_dimension",
            description="Add a linear dimension (aligned/horizontal/vertical) between two points.",
            input_schema={
                "type": "object",
                "properties": {
                    "x1": {"type": "number", "description": "Start X"},
                    "y1": {"type": "number", "description": "Start Y"},
                    "x2": {"type": "number", "description": "End X"},
                    "y2": {"type": "number", "description": "End Y"},
                    "offset": {"type": "number", "description": "Optional offset distance from the measured line to the dimension line (can be negative). If omitted, a reasonable offset will be chosen automatically."},
                    "mode": {"type": "string", "description": "Dimension type: aligned | horizontal | vertical", "default": "aligned"},
                    "text_height": {"type": "number", "description": "Optional text height override"},
                    "layer": {"type": "string", "description": "Optional layer name"},
                },
                "required": ["x1", "y1", "x2", "y2"],
            },
            handler=validated(add_dimension),
        )
    )
