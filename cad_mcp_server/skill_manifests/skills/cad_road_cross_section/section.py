"""路基标准横断面几何：把工程参数换算成实体清单，模型不参与算坐标。

单位口径跟着图纸注 1：图上 1 个绘图单位 = 1 用户单位（默认 cm），尺寸标注直接读几何，
所以改 unit 只改注记文字，不改任何坐标。
"""

from __future__ import annotations

import math
from typing import Any

LAYER_PREFIX = "CAD_MCP_"

LAYERS: tuple[dict[str, Any], ...] = (
    {"name": LAYER_PREFIX + "路基轮廓", "color_aci": 7, "linetype": None},
    {"name": LAYER_PREFIX + "路面结构", "color_aci": 5, "linetype": None},
    {"name": LAYER_PREFIX + "中心线", "color_aci": 4, "linetype": "CENTER"},
    {"name": LAYER_PREFIX + "地面线", "color_aci": 8, "linetype": None},
    {"name": LAYER_PREFIX + "尺寸", "color_aci": 3, "linetype": None},
    {"name": LAYER_PREFIX + "文字", "color_aci": 7, "linetype": None},
)

UNIT_NOTES = {"cm": "cm", "m": "m", "mm": "mm"}

DEFAULT_PAVEMENT_LAYERS = (
    {"name": "上面层", "thickness": 4},
    {"name": "下面层", "thickness": 6},
    {"name": "基层", "thickness": 20},
    {"name": "垫层", "thickness": 15},
)

VARIANT_NOTES = {
    "new": "图一适用于挖除新建路段",
    "reused": "图二适用于利用旧路路段",
}

# 规范常见区间只用来提醒，不用来拒画：用户给的是工程决定，越界要说破但图照画
SANITY_RANGES = {
    "lane_width": (300.0, 450.0, "行车道宽度"),
    "hard_shoulder_width": (0.0, 300.0, "硬路肩宽度"),
    "earth_shoulder_width": (15.0, 100.0, "土路肩宽度"),
    "pavement_slope_pct": (1.0, 3.0, "路面横坡"),
    "earth_shoulder_slope_pct": (1.0, 4.0, "土路肩横坡"),
    "side_slope_ratio": (1.0, 2.0, "边坡坡率 1:m 的 m"),
}


class SectionError(ValueError):
    """参数不成立：message 要能直接给用户看，并点名是哪个参数。"""


def _num(inputs: dict[str, Any], key: str, default: float) -> float:
    v = inputs.get(key, default)
    if v is None or v == "":
        return float(default)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise SectionError(f"{key} 要是数字，收到 {v!r}")
    f = float(v)
    if f != f or f in (float("inf"), float("-inf")):
        raise SectionError(f"{key} 不是有限数字：{v!r}")
    return f


def _r(v: float) -> float:
    """坐标留 3 位小数（cm 制图到 mm），避免浮点尾巴把尺寸标注文字撑长。"""

    return round(v + 0.0, 3)


def _mirror(pairs: list[tuple[float, float]]) -> list[tuple[float, float]]:
    return [(_r(-x), _r(y)) for x, y in pairs]


def _symmetric(right_side: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """右半（自中心向外）镜像成整条线，并去掉接缝与区段边界上的重复顶点。

    重复点会画成零长度线段：多段线里它让 measure_polyline_length 虚高，
    而 draw_polyline 的闭合校验正是靠「不同顶点数」判面积，重复点会把它骗过去。
    """

    out: list[tuple[float, float]] = []
    for x, y in _mirror(right_side[::-1]) + list(right_side):
        if out and out[-1] == (x, y):
            continue
        out.append((x, y))
    return out


def _op(tool: str, name: str, arguments: dict[str, Any], *, on_error: str = "") -> dict[str, Any]:
    step = {"tool": tool, "name": name, "arguments": arguments}
    if on_error:
        step["on_error"] = on_error
    return step


def _text(x: float, y: float, value: str, height: float, *, rotation: float = 0.0, layer: str = "文字") -> dict[str, Any]:
    return _op(
        "cad.add_text",
        f"文字：{value}",
        {"x": _r(x), "y": _r(y), "text": value, "height": height, "rotation_deg": _r(rotation), "layer": LAYER_PREFIX + layer},
    )


def _line(p1: tuple[float, float], p2: tuple[float, float], *, layer: str, name: str) -> dict[str, Any]:
    return _op(
        "cad.draw_line",
        name,
        {"x1": _r(p1[0]), "y1": _r(p1[1]), "x2": _r(p2[0]), "y2": _r(p2[1]), "layer": LAYER_PREFIX + layer},
    )


def _poly(points: list[tuple[float, float]], *, layer: str, name: str, closed: bool = False) -> dict[str, Any]:
    return _op(
        "cad.draw_polyline",
        name,
        {"points": [[_r(x), _r(y)] for x, y in points], "closed": closed, "layer": LAYER_PREFIX + layer},
    )


def _dim(p1: tuple[float, float], p2: tuple[float, float], *, offset: float, text_height: float, name: str) -> dict[str, Any]:
    return _op(
        "cad.add_dimension",
        name,
        {"x1": _r(p1[0]), "y1": _r(p1[1]), "x2": _r(p2[0]), "y2": _r(p2[1]), "mode": "horizontal", "offset": _r(offset), "text_height": text_height, "layer": LAYER_PREFIX + "尺寸"},
    )


def _zones(inputs: dict[str, Any]) -> list[dict[str, Any]]:
    """自中心向外：行车道（可多车道）→ 硬路肩 → 土路肩。"""

    lanes = int(inputs.get("_lanes_per_side"))
    lane_w = inputs["_lane_width"]
    zones = []
    if lanes > 0 and lane_w > 0:
        zones.append({"name": "行车道", "width": lane_w * lanes, "slope": inputs["_pavement_slope_pct"], "paved": True})
    if inputs["_hard_shoulder_width"] > 0:
        zones.append({"name": "硬路肩", "width": inputs["_hard_shoulder_width"], "slope": inputs["_pavement_slope_pct"], "paved": True})
    if inputs["_earth_shoulder_width"] > 0:
        zones.append({"name": "土路肩", "width": inputs["_earth_shoulder_width"], "slope": inputs["_earth_shoulder_slope_pct"], "paved": False})
    if not zones:
        raise SectionError("行车道、硬路肩、土路肩宽度全是 0，断面无从成立")
    return zones


def _validate(inputs: dict[str, Any]) -> None:
    if inputs["_unit"] not in UNIT_NOTES:
        raise SectionError(f"unit 只认 {'、'.join(UNIT_NOTES)}，收到 {inputs['_unit']!r}")
    if inputs["_variant"] not in VARIANT_NOTES:
        raise SectionError(f"variant 只认 {'、'.join(VARIANT_NOTES)}（new=挖除新建，reused=利用旧路），收到 {inputs['_variant']!r}")
    if inputs["_lanes_per_side"] < 1:
        raise SectionError(f"lanes_per_side 至少 1 条车道，收到 {inputs['_lanes_per_side']}")
    if inputs["_ground_offset"] == 0:
        raise SectionError("ground_offset 不能是 0：原地面与中桩路面顶同高就没有边坡了")
    for key, (lo, hi, label) in SANITY_RANGES.items():
        v = inputs["_" + key]
        if v < 0:
            raise SectionError(f"{label}不能是负数，收到 {v}")
    if inputs["_side_slope_ratio"] <= 0:
        raise SectionError(f"边坡坡率 1:m 的 m 必须大于 0，收到 {inputs['_side_slope_ratio']}")


def _warnings(inputs: dict[str, Any], half_width: float) -> list[str]:
    out: list[str] = []
    for key, (lo, hi, label) in SANITY_RANGES.items():
        v = inputs["_" + key]
        if v > 0 and not (lo <= v <= hi):
            out.append(f"{label} {v:g} 在常见区间 {lo:g}~{hi:g} 之外，按你给的值画了，请复核")
    if half_width * 2 > 6000:
        out.append(f"路基总宽 {half_width * 2:g} 偏大，确认单位是不是 {inputs['_unit']}")
    if inputs["_earth_shoulder_slope_pct"] < inputs["_pavement_slope_pct"]:
        out.append("土路肩横坡小于路面横坡，雨水会往路面侧排，请复核")
    return out


def compute(inputs: dict[str, Any] | None = None) -> dict[str, Any]:
    """把工程参数算成 ops（一串 MCP 调用）+ 可核对的派生量。"""

    raw = inputs if isinstance(inputs, dict) else {}
    p = {("_" + k): v for k, v in raw.items()}
    for key, default in (
        ("unit", "cm"),
        ("variant", "new"),
        ("lane_width", 350.0),
        ("lanes_per_side", 1),
        ("hard_shoulder_width", 50.0),
        ("earth_shoulder_width", 25.0),
        ("pavement_slope_pct", 1.5),
        ("earth_shoulder_slope_pct", 1.5),
        ("side_slope_ratio", 1.5),
        ("ground_offset", 300.0),
        ("land_marker_offset", 100.0),
        ("ground_extend", 60.0),
        ("text_height", 25.0),
        ("title_height", 35.0),
        ("dim_text_height", 22.0),
        ("chain_dim_offset", 60.0),
        ("total_dim_offset", 115.0),
        ("zone_label_offset", 175.0),
        ("centerline_below", 120.0),
        ("old_pavement_depth", 26.0),
    ):
        if "_" + key not in p or p["_" + key] in (None, ""):
            p["_" + key] = default
    for key in ("unit", "variant"):
        p["_" + key] = str(p["_" + key]).strip().lower()
    for key in ("lane_width", "hard_shoulder_width", "earth_shoulder_width", "pavement_slope_pct",
                "earth_shoulder_slope_pct", "side_slope_ratio", "ground_offset", "land_marker_offset",
                "ground_extend", "text_height", "title_height", "dim_text_height", "chain_dim_offset",
                "total_dim_offset", "zone_label_offset", "centerline_below", "old_pavement_depth"):
        p["_" + key] = _num(p, "_" + key, p["_" + key])
    try:
        p["_lanes_per_side"] = int(p["_lanes_per_side"])
    except Exception:
        raise SectionError(f"lanes_per_side 要是整数，收到 {p['_lanes_per_side']!r}") from None
    if isinstance(raw.get("pavement_layers"), list):
        p["_pavement_layers"] = raw["pavement_layers"]
    else:
        p["_pavement_layers"] = list(DEFAULT_PAVEMENT_LAYERS)

    _validate(p)
    zones = _zones(p)
    ops: list[dict[str, Any]] = []

    for layer in LAYERS:
        args: dict[str, Any] = {"name": layer["name"]}
        if layer["color_aci"] is not None:
            args["color_aci"] = layer["color_aci"]
        if layer["linetype"]:
            args["linetype"] = layer["linetype"]
        ops.append(_op("cad.create_layer", f"建图层 {layer['name']}", args, on_error="continue"))
    ops.append(_op("cad.set_current_layer", "切到路基轮廓层", {"name": LAYER_PREFIX + "路基轮廓"}))

    # 右半：从中桩路面顶起，逐区段向外、向下落水；左半按 x 取反镜像
    right: list[tuple[float, float]] = [(0.0, 0.0)]
    x = 0.0
    y = 0.0
    segs: list[dict[str, Any]] = []
    for z in zones:
        drop = z["width"] * z["slope"] / 100.0
        x0, y0 = x, y
        x = x + z["width"]
        y = y - drop
        segs.append({**z, "x0": x0, "y0": y0, "x1": x, "y1": y, "mid_x": (x0 + x) / 2.0, "mid_y": (y0 + y) / 2.0})
        right.append((x, y))

    edge_x, edge_y = x, y
    half_width = edge_x
    want_total = raw.get("subgrade_width")
    if want_total not in (None, ""):
        try:
            want = float(want_total)
        except Exception:
            raise SectionError(f"subgrade_width 要是数字，收到 {want_total!r}") from None
        got = half_width * 2
        if abs(got - want) > 1e-6:
            # 尺寸链之和与用户点名的总宽对不上时必须当场停下：静默按其中一个画，
            # 出来的就是「标注 850、实际 860」这种图上看不出错、放样才爆的账
            raise SectionError(
                f"尺寸链加起来是 {got:g}，与用户点名的路基总宽 {want:g} 差 {got - want:+g}；"
                f"当前半幅分段为 {' + '.join(str(s['width']) for s in segs)} ×2。请确认哪一项给错了。"
            )
    m = p["_side_slope_ratio"]
    ground_y = -p["_ground_offset"]
    # 水平距离恒为 m×|高差|，且恒向外：挖方时若写成带符号的 (edge_y-ground_y)，坡会朝路中倒过来
    slope_run = m * abs(edge_y - ground_y)
    ground_x = edge_x + slope_run
    marker_x = ground_x + p["_land_marker_offset"]
    fill = ground_y < edge_y

    outline_r = right + [(ground_x, ground_y)]
    ops.append(_poly(_symmetric(outline_r), layer="路基轮廓", name="路基断面轮廓（含边坡与原地面交点）"))

    # 路面结构层：每条分层线跟着所在区段的横坡走，只铺在行车道+硬路肩下方
    layer_lines: list[dict[str, Any]] = []
    paved = [s for s in segs if s["paved"]]
    depth = 0.0
    for lay in p["_pavement_layers"]:
        try:
            t = float(lay.get("thickness"))
        except Exception:
            raise SectionError(f"pavement_layers 里 {lay!r} 的 thickness 要是数字") from None
        if t <= 0:
            raise SectionError(f"pavement_layers 里 {lay.get('name') or lay!r} 的厚度必须大于 0，收到 {t}")
        depth += t
        pts: list[tuple[float, float]] = []
        for s in paved:
            pts.append((s["x0"], s["y0"] - depth))
            pts.append((s["x1"], s["y1"] - depth))
        if pts:
            ops.append(_poly(_symmetric(pts), layer="路面结构", name=f"结构分层线：{lay.get('name') or ''} 底（累计 {depth:g}）"))
            layer_lines.append({"name": str(lay.get("name") or ""), "thickness": t, "cumulative_depth": depth})
    total_structure_depth = depth

    if p["_variant"] == "reused" and paved:
        d = p["_old_pavement_depth"]
        old_r = [(s["x0"], s["y0"] - d) for s in paved] + [(paved[-1]["x1"], paved[-1]["y1"] - d)]
        ops.append(_poly(_symmetric(old_r), layer="路面结构", name="旧路面顶面线（利用旧路）"))
        ops.append(_text(marker_x * 0.55, ground_y - p["_text_height"] * 1.6, "旧路面", p["_text_height"], layer="文字"))

    # 设计中心线：竖点划线 + 竖排文字
    top_y = p["_total_dim_offset"] + p["_text_height"] * 3
    bottom_y = min(ground_y, -p["_centerline_below"]) - p["_centerline_below"]
    ops.append(_line((0.0, top_y), (0.0, bottom_y), layer="中心线", name="设计中心线"))
    ops.append(_text(p["_text_height"] * 0.4, (0.0 + bottom_y) / 2.0, "设计中心线", p["_text_height"], rotation=90.0, layer="文字"))

    # 原地面线 + 地面符号 + 用地界碑
    for sign in (1.0, -1.0):
        gx = ground_x * sign
        mx = marker_x * sign
        ex = (ground_x + p["_ground_extend"]) * sign
        ops.append(_line((gx, ground_y), (ex, ground_y), layer="地面线", name="原地面线"))
        for step in range(3):
            bx = gx + sign * p["_ground_extend"] * 0.12 * step
            ops.append(_line((bx, ground_y), (bx - sign * 6.0, ground_y - 9.0), layer="地面线", name="原地面符号"))
        ops.append(_text(gx + sign * p["_ground_extend"] * 0.5, ground_y + p["_text_height"] * 0.6, "原地面", p["_text_height"], layer="文字"))
        ops.append(_poly([(mx - 4.0, ground_y), (mx + 4.0, ground_y), (mx + 4.0, ground_y + 18.0), (mx - 4.0, ground_y + 18.0)],
                         layer="地面线", name="用地界碑", closed=True))
        ops.append(_text(mx + sign * p["_text_height"] * 0.6, ground_y + 22.0, "用地界碑", p["_text_height"], layer="文字"))
        ops.append(_dim((gx, ground_y), (mx, ground_y), offset=p["_text_height"] * 1.2,
                        text_height=p["_dim_text_height"], name="界碑至坡脚尺寸"))

    # 边坡坡率：沿坡线斜注 1:m
    for sign in (1.0, -1.0):
        p1 = (edge_x * sign, edge_y)
        p2 = (ground_x * sign, ground_y)
        ang = math.degrees(math.atan2(p2[1] - p1[1], p2[0] - p1[0]))
        mid = ((p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0)
        label = f"1:{m:g}"
        out = p["_text_height"] * 1.1
        ops.append(_text(mid[0] + (out if sign > 0 else -out) * 0.9, mid[1] + out * 0.55, label,
                         p["_text_height"], rotation=ang if sign > 0 else ang + 180.0, layer="文字"))

    # 双道尺寸线：第一道分段、第二道路基总宽
    chain_pts = [(0.0, 0.0)] + [(s["x1"], s["y1"]) for s in segs]
    for i in range(len(chain_pts) - 1):
        x_lo, x_hi = chain_pts[i][0], chain_pts[i + 1][0]
        ops.append(_dim((x_lo, 0.0), (x_hi, 0.0), offset=p["_chain_dim_offset"],
                        text_height=p["_dim_text_height"], name=f"分段尺寸 {x_hi - x_lo:g}"))
    for sign in (1.0, -1.0):
        for s in segs:
            ops.append(_line((s["x1"] * sign, s["y1"]), (s["x1"] * sign, p["_chain_dim_offset"] * 0.92),
                             layer="尺寸", name="尺寸界线"))
    ops.append(_dim((-half_width, 0.0), (half_width, 0.0), offset=p["_total_dim_offset"],
                    text_height=p["_dim_text_height"], name="路基总宽尺寸"))

    # 部位名称：竖排 + 引出线
    for sign in (1.0, -1.0):
        for s in segs:
            cx = s["mid_x"] * sign
            ops.append(_line((cx, s["mid_y"]), (cx, p["_zone_label_offset"] * 0.9), layer="文字", name=f"部位引出线：{s['name']}"))
            ops.append(_text(cx, p["_zone_label_offset"], s["name"], p["_text_height"], rotation=90.0, layer="文字"))
            ops.append(_text(cx, s["mid_y"] + p["_text_height"] * 0.5, f"{s['slope']:g}%", p["_text_height"] * 0.85, layer="文字"))

    # 公路用地范围：底部贯通尺寸线
    land_y = bottom_y - p["_text_height"] * 2.5
    for sign in (1.0, -1.0):
        ops.append(_line((marker_x * sign, ground_y + 18.0), (marker_x * sign, land_y + p["_text_height"] * 0.6),
                         layer="尺寸", name="用地范围尺寸界线"))
    ops.append(_dim((-marker_x, land_y), (marker_x, land_y), offset=0.0,
                    text_height=p["_dim_text_height"], name="公路用地范围尺寸"))
    ops.append(_text(0.0, land_y - p["_text_height"] * 1.8, "公路用地范围", p["_text_height"], layer="文字"))

    # 图名（双下划线）+ 注
    title = str(raw.get("title") or f"路基标准横断面图（{'一' if p['_variant'] == 'new' else '二'}）")
    ty = land_y - p["_text_height"] * 6.0
    ops.append(_text(0.0, ty, title, p["_title_height"], layer="文字"))
    tw = max(half_width * 0.5, len(title) * p["_title_height"] * 1.1)
    ops.append(_line((-tw / 2.0, ty - p["_title_height"] * 0.5), (tw / 2.0, ty - p["_title_height"] * 0.5), layer="文字", name="图名下划线一"))
    ops.append(_line((-tw / 2.0, ty - p["_title_height"] * 0.95), (tw / 2.0, ty - p["_title_height"] * 0.95), layer="文字", name="图名下划线二"))

    note_lines = [str(n) for n in (raw.get("notes") or [])]
    if not note_lines:
        note_lines = [f"本图尺寸以{UNIT_NOTES[p['_unit']]}计。", VARIANT_NOTES[p["_variant"]] + "。"]
    nx = marker_x + p["_ground_extend"] + p["_text_height"] * 2
    ny = ty + p["_text_height"] * 1.5
    ops.append(_text(nx, ny, "注：", p["_text_height"], layer="文字"))
    for i, n in enumerate(note_lines, start=1):
        ops.append(_text(nx, ny - i * p["_text_height"] * 1.6, f"{i}. {n}", p["_text_height"], layer="文字"))

    applied = {
        "unit": p["_unit"],
        "variant": p["_variant"],
        "subgrade_width": _r(half_width * 2),
        "half_chain": [_r(s["width"]) for s in segs],
        "crown_at_centerline": True,
        "side_slope": f"1:{m:g}",
        "fill_or_cut": "填方" if fill else "挖方",
        "ground_offset": _r(p["_ground_offset"]),
        "slope_toe_x": _r(ground_x),
        "land_use_width": _r(marker_x * 2),
        "structure_layers": layer_lines,
        "structure_depth_total": _r(total_structure_depth),
        "title": title,
    }
    defaulted = sorted(k for k in ("unit", "variant", "lane_width", "lanes_per_side", "hard_shoulder_width",
                                   "earth_shoulder_width", "pavement_slope_pct", "earth_shoulder_slope_pct",
                                   "side_slope_ratio", "ground_offset", "land_marker_offset") if k not in raw)
    return {
        "ok": True,
        "ops": ops,
        "derived": applied,
        "defaults_applied": defaulted,
        "warnings": _warnings(p, half_width),
        "layers": [l["name"] for l in LAYERS],
    }
