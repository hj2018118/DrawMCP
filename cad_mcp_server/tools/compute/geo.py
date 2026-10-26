"""几何与坐标计算工具（不碰 CAD）：33 个把「模型该算但常算错」的量交给确定性代码。

为什么要这一族：真机上让它照 500 个对象的 bounds 算中心，它交回固定步长的等差数列；
让它说交点、切点、圆角弧参、偏距边桩坐标，它就编坐标。算术挪到这里，它只要说清要算什么。

与 `calc.evaluate` / `calc.map` 的分工：那两把算一条式子和一列数；这一族算**构造**
（相交、相切、偏移、闭合差）。形状判据只在 `geo.py` 这一处，图元算法只在 `geo_math.py` 那一处。

回话口径（全部 33 个共用）：正文把那一句得数写出来；`data.input` 原样回显入参；
约定类字段一律回显生效值（`*_applied`）；形状错就点名是哪个字段并给一条正确写法；
**几何无解不算失败**——`ok:true` 并把判据数字摆出来，免得模型拿着「失败」原地重试。
"""

from __future__ import annotations

import math
from typing import Any, Sequence

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolDef, ToolRegistry
from cad_mcp_server.tools.common import text_result, unquote_keys, validated
from cad_mcp_server.tools.compute import geo_math as G
from cad_mcp_server.tools.compute.safe_math import CalcError
from cad_mcp_server.tools.validation import (
    InvalidArguments,
    get_bool,
    get_float,
    get_int,
    get_polyline_points,
)

POINTS_MAX = 2000
BOXES_MAX = 2000
GRID_POINTS_MAX = 5000
PAIRS_MAX = 200
GAP_PRODUCT_MAX = 2_000_000
TRAVERSE_MAX_LEGS = 200
SELF_INT_MAX = 50
MITER_LIMIT_DEFAULT = 4.0
TOLERANCE_DENOM_DEFAULT = 2000.0
BATCH_WAY_OUT = "要给几百个对象做同一件事，用 cad.batch 的 from+each，别把清单搬到这里"


def _tool(reg: ToolRegistry, name: str, description: str, input_schema: dict[str, Any],
          handler: Any) -> None:
    """注册一处：工具名、说明、入参形状、处理函数四件一体，少一样都注册不上。"""
    reg.register(ToolDef(name=name, description=description, input_schema=input_schema,
                         handler=validated(handler)))


def _clean(args: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """键名被多包一层引号是纯形状问题：与批量展开共用 `unquote_keys` 那一份判据，剥掉并说破。"""
    notes: list[str] = []
    return unquote_keys(args, "arguments", notes), notes


def _num(args: dict[str, Any], key: str, **kw: Any) -> float | None:
    """取数字，但把 `expected number` 这类裸文案翻成人话：小模型看不懂字段名外的提示。"""
    try:
        return get_float(args, key, **kw)
    except InvalidArguments as ex:
        raise InvalidArguments(f"{key} 要写成一个数字（本次没用好：{ex.message}）",
                               field=key, details=ex.as_details()) from None


def _int(args: dict[str, Any], key: str, **kw: Any) -> int | None:
    try:
        return get_int(args, key, **kw)
    except InvalidArguments as ex:
        raise InvalidArguments(f"{key} 要写成一个整数（本次没用好：{ex.message}）",
                               field=key, details=ex.as_details()) from None


def _flag(args: dict[str, Any], key: str, default: bool) -> bool:
    try:
        v = get_bool(args, key, required=False)
    except InvalidArguments as ex:
        raise InvalidArguments(f"{key} 要写成 true 或 false（本次没用好：{ex.message}）",
                               field=key, details=ex.as_details()) from None
    return default if v is None else v


def _choice(args: dict[str, Any], key: str, allowed: Sequence[str], default: str) -> str:
    raw = args.get(key)
    if raw is None:
        return default
    if not isinstance(raw, str):
        raise InvalidArguments(f"{key} 要从 {', '.join(allowed)} 里选一个写清楚", field=key,
                               details={"allowed": list(allowed), "got": str(raw)[:60]})
    value = raw.strip().lower()
    if value not in allowed:
        raise InvalidArguments(f"{key} 只认 {'、'.join(allowed)}（本次写的是 {value}）",
                               field=key, details={"allowed": list(allowed), "got": value})
    return value


def _xy(args: dict[str, Any], key: str, *, required: bool = True) -> tuple[float, float] | None:
    """一个点：`[x, y]` 或 `{x, y}` 都收；第三项若是数字当 z 读出来（只有明说支持 3D 的工具用）。"""
    raw = args.get(key)
    if raw is None:
        if required:
            raise InvalidArguments(f"{key} 要写成一个点，例如 [499650.8, 3781214.5]", field=key)
        return None
    if isinstance(raw, dict):
        xs, ys = raw.get("x"), raw.get("y")
        seq = [xs, ys] + ([raw.get("z")] if raw.get("z") is not None else [])
    elif isinstance(raw, (list, tuple)):
        seq = list(raw)
    else:
        raise InvalidArguments(f"{key} 要写成 [x, y]（或带 z 的 [x, y, z]）", field=key)
    if len(seq) < 2 or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in seq[:2]):
        raise InvalidArguments(f"{key} 的前两项要写成数字坐标 [x, y]（本次给的是 {str(raw)[:80]}）",
                               field=key)
    x, y = float(seq[0]), float(seq[1])
    if x != x or y != y or x in (float("inf"), float("-inf")) or y in (float("inf"), float("-inf")):
        raise InvalidArguments(f"{key} 的坐标不能是 NaN 或无穷大", field=key)
    return (x, y)


def _xy3(args: dict[str, Any], key: str, **kw: Any) -> tuple[float, float, float | None]:
    raw = args.get(key)
    p = _xy(args, key, **kw)
    if p is None:
        return (0.0, 0.0, None)
    z = None
    if isinstance(raw, (list, tuple)) and len(raw) > 2 and raw[2] is not None:
        if isinstance(raw[2], bool) or not isinstance(raw[2], (int, float)):
            raise InvalidArguments(f"{key} 的第三项 z 要写成数字", field=key)
        z = float(raw[2])
    elif isinstance(raw, dict) and raw.get("z") is not None:
        z = float(raw["z"])
    return (p[0], p[1], z)


def _exactly_one(args: dict[str, Any], names: Sequence[str], tool: str) -> tuple[str, float]:
    """「恰好给一种已知量」的唯一判据处：给少了点名缺哪项，给多了点名多余项，绝不自挑。"""
    name = _pick_one_key(args, names, tool)
    value = args[name]
    if isinstance(value, str) and name == "dms":
        return (name, _dms_degrees(value))
    if name == "dms":
        return (name, _dms_degrees(value))
    num = _num(args, name)
    assert num is not None
    return (name, float(num))


def _pick_one_key(args: dict[str, Any], names: Sequence[str], tool: str, hint: str = "") -> str:
    """非数字形状的同一条判据：与 `_exactly_one` 共用文案，两处不许分家。

    `hint` 是「每种读法各配哪个入参」的出路句：只报 allowed 列表不够，真机 T91 被拒后
    不知道 point 就是另一条路，直接放弃对比。
    """
    given = [n for n in names if args.get(n) is not None]
    if not given:
        raise InvalidArguments(f"{tool} 要在 {'、'.join(names)} 里恰好给一个（这次一个都没给）"
                               + (f"。{hint}" if hint else ""),
                               details={"allowed": list(names), **({"hint": hint} if hint else {})})
    if len(given) > 1:
        raise InvalidArguments(f"{tool} 一次只认一种读法，这次给了 {len(given)} 个："
                               f"多余的是 {'、'.join(given[1:])}。"
                               "去掉多余项，留下你确实知道的那一个——不自挑，也不由我替你挑",
                               field=given[1], details={"given": given, "allowed": list(names)})
    return given[0]


def _side_word(offset: float) -> str:
    """侧别的统一念法（左手为正）：正文只印坐标、不印侧别时，模型会把左侧照抄成右侧。"""
    return "左手侧" if offset > G.REL_EPS else ("右手侧" if offset < -G.REL_EPS else "零偏移")


def _offsets(args: dict[str, Any], key: str, *, max_count: int = 8) -> tuple[list[float], bool]:
    """读偏距：一个数字或一串数字都收，返回 (值列表, 当初是不是数组)。

    「左右各偏 3」本来就该一发问完，不该逼调用方发两次调用，所以这里是把入参**放宽**：
    单值的老形状一字不变；多值时逐条回显，符号仍由调用方自己给，服务端不自挑也不补。
    """
    raw = args.get(key)
    if isinstance(raw, (list, tuple)):
        if not raw:
            raise InvalidArguments(f"{key} 给的是空数组：要么写一个偏距，要么把要的几个都写出来"
                                   f"（如 {key}: [3, -3]）", field=key)
        if len(raw) > max_count:
            raise InvalidArguments(f"{key} 一次最多 {max_count} 个偏距，这次给了 {len(raw)} 个",
                                   field=key, details={"count": len(raw), "max": max_count})
        vals: list[float] = []
        for i, v in enumerate(raw):
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise InvalidArguments(f"{key}[{i}] 要写成数字（左手侧为正、右偏写负数），"
                                       f"实际是 {type(v).__name__}；正确写法如 {key}: [3, -3]",
                                       field=f"{key}[{i}]")
            vals.append(float(v))
        return vals, True
    one = _num(args, key)
    if one is None:
        raise InvalidArguments(f"{key} 要写成一个数字或一串数字（沿前进方向的左手侧为正，右偏就写负数）",
                               field=key)
    return [one], False


def _offset_walks(base: Sequence[float], tangent_deg: float, offs: Sequence[float],
                  angle_deg: float | None = None) -> list[dict[str, Any]]:
    """按每个偏距各走一步：默认沿法向，给了 angle_deg 就沿那个方向。

    偏距公式只在 `geo_math.normal_offset` 一处，这里只负责把多个偏距逐个摆出来。
    """
    rows: list[dict[str, Any]] = []
    for off in offs:
        if abs(off) <= G.REL_EPS:
            raise InvalidArguments("偏距里有一个是 0：偏距为 0 就还在中线上，不必再算边桩",
                                   field="offset")
        if angle_deg is None:
            rad = math.radians(tangent_deg)
            moved = G.normal_offset(base[0], base[1], math.cos(rad), math.sin(rad), off)
            kind = "normal"
            deg = G.norm_deg(tangent_deg + 90.0) if off >= 0 else G.norm_deg(tangent_deg - 90.0)
        else:
            rad = math.radians(angle_deg)
            moved = (base[0] + off * math.cos(rad), base[1] + off * math.sin(rad))
            kind, deg = "angle_deg", G.norm_deg(angle_deg)
        rows.append({"offset_applied": _r(off), "point": [_r(moved[0]), _r(moved[1])],
                     "side_applied": "left" if off > 0 else "right",
                     "direction_applied": kind, "direction_deg_applied": _r(deg),
                     "dist_moved": _r(abs(off))})
    return rows


def _dms_degrees(value: Any) -> float:
    """度分秒：收 「36 21 12」／「36°21′12″」／[36,21,12]／{deg,min,sec}。"""
    if isinstance(value, (list, tuple)):
        parts = list(value)
    elif isinstance(value, dict):
        parts = [value.get("deg", value.get("degrees")), value.get("min", value.get("minutes")),
                 value.get("sec", value.get("seconds"), 0)]
    else:
        text = str(value).replace("：", ":")
        for ch in ("°", "º", "度", "′", "'", "分", "″", "\"", "秒", "：", ":"):
            text = text.replace(ch, " ")
        parts = text.split()
    nums: list[float] = []
    for p in parts:
        if p is None or (isinstance(p, str) and not p.strip()):
            continue
        try:
            nums.append(float(p))
        except (TypeError, ValueError):
            raise InvalidArguments("度分秒要写成 「36 21 12」或 [36, 21, 12] 这种三个数字的形状",
                                   field="dms") from None
    if not nums:
        raise InvalidArguments("度分秒一个数字都没读到：写 「36 21 12」或 [36, 21, 12]", field="dms")
    while len(nums) < 3:
        nums.append(0.0)
    return G.dms_to_deg(nums[0], nums[1], nums[2])


def _pts(args: dict[str, Any], key: str, *, min_count: int = 2, cap: int = POINTS_MAX
         ) -> list[tuple[float, float, float]]:
    return get_polyline_points(args, key, min_count=min_count, max_count=cap)


def _r(v: float | None) -> float | None:
    return None if v is None else G.r(v)


def _done(tool: str, headline: str, args: dict[str, Any], keys: Sequence[str],
          data: dict[str, Any], notes: list[str] | None = None, ok: bool = True) -> dict[str, Any]:
    """统一出口：得数进正文，入参进 `data.input`，理解到的形状进 `interpreted`。"""
    out: dict[str, Any] = {"tool": tool, "precision": G.PRECISION}
    out.update(data)
    echoed = {k: args[k] for k in keys if k in args and args[k] is not None}
    if echoed:
        out["input"] = echoed
    merged = list(notes or [])
    extra = out.pop("interpreted", None)
    if extra:
        merged = list(dict.fromkeys(list(extra) + merged))
    if merged:
        out["interpreted"] = merged
    return text_result(headline, is_error=not ok, ok=ok, data=out)


def _schema(props: dict[str, Any], required: Sequence[str] = ()) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": list(required)}


def _n(desc: str) -> dict[str, str]:
    return {"type": "number", "description": desc}


def _pt_prop(desc: str) -> dict[str, Any]:
    return {"type": ["array", "object"], "description": desc}


def _arr(desc: str) -> dict[str, Any]:
    return {"type": "array", "description": desc, "items": {"type": ["array", "object"]}}


def _b(desc: str) -> dict[str, Any]:
    return {"type": "boolean", "description": desc}


def _s(desc: str) -> dict[str, str]:
    return {"type": "string", "description": desc}


def _common_arc_props(extra: dict[str, Any]) -> dict[str, Any]:
    props = {"x1": _n("弧的起点 X"), "y1": _n("弧的起点 Y"), "x2": _n("弧的终点 X"),
             "y2": _n("弧的终点 Y")}
    props.update(extra)
    return props


def register(reg: ToolRegistry, bridge: CadBridge) -> None:
    """注册这一族工具；bridge 用不上——它们一个都不碰后端，所以也不需要插件配合。"""
    _register_points(reg)
    _register_angles(reg)
    _register_intersections(reg)
    _register_circles_arcs(reg)
    _register_polylines(reg)
    _register_polygons_grids(reg)
    _register_fillet_tangents(reg)
    _register_transform_fit(reg)
    _register_sections_units(reg)
    _register_coordination(reg)


# --------------------------------------------------------------------- A 点·距离·方向


def _distance_of(x1: float, y1: float, x2: float, y2: float, z1: float | None, z2: float | None
                 ) -> dict[str, Any]:
    dx, dy = x2 - x1, y2 - y1
    dz = None if (z1 is None or z2 is None) else z2 - z1
    flat = math.hypot(dx, dy)
    out = {"dx": _r(dx), "dy": _r(dy), "length_2d": _r(flat),
           "angle_deg": _r(G.math_angle_deg(dx, dy)), "azimuth_deg": _r(G.azimuth_deg(dx, dy)),
           "dms": G.dms_text(G.math_angle_deg(dx, dy)),
           "midpoint": (_r((x1 + x2) / 2.0), _r((y1 + y2) / 2.0))}
    if dz is not None:
        out["dz"] = _r(dz)
        out["length_3d"] = _r(math.sqrt(flat * flat + dz * dz))
    if flat <= G.REL_EPS * max(1.0, abs(x1), abs(y1)):
        out["degenerate"] = ["两点重合：长度为 0，方向没有定义"]
    return out


def _register_points(reg: ToolRegistry) -> None:
    async def calc_distance(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        pairs = args.get("pairs")
        if pairs is not None:
            if not isinstance(pairs, list) or not pairs:
                raise InvalidArguments("pairs 要写成对象数组，例如 "
                                       "[{x1: 0, y1: 0, x2: 3, y2: 4}]", field="pairs")
            if len(pairs) > PAIRS_MAX:
                raise InvalidArguments(f"pairs 一次最多 {PAIRS_MAX} 对（这次 {len(pairs)} 对）：{BATCH_WAY_OUT}",
                                       field="pairs", details={"max": PAIRS_MAX, "got": len(pairs)})
            rows = []
            for i, raw in enumerate(pairs):
                if not isinstance(raw, dict):
                    raise InvalidArguments(f"pairs 第 {i + 1} 条要写成 {{x1, y1, x2, y2}} 这种对象",
                                           field="pairs", details={"index": i})
                row = unquote_keys(raw, f"pairs 第 {i + 1} 条", notes)
                vals = {}
                for k in ("x1", "y1", "x2", "y2", "z1", "z2"):
                    if row.get(k) is not None:
                        vals[k] = _num(row, k)
                for k in ("x1", "y1", "x2", "y2"):
                    if k not in vals:
                        raise InvalidArguments(f"pairs 第 {i + 1} 条缺 {k}：每条都要有 x1,y1,x2,y2",
                                               field="pairs", details={"index": i, "missing": k})
                entry = {"index": i + 1}
                entry.update(_distance_of(vals["x1"], vals["y1"], vals["x2"], vals["y2"],
                                          vals.get("z1"), vals.get("z2")))
                rows.append(entry)
            first = rows[0]
            head = (f"calc.distance：{len(rows)} 对算完，第 1 对平距 {first['length_2d']}、"
                    f"ΔX {first['dx']}、ΔY {first['dy']}、方位角 {first['azimuth_deg']}°")
            return _done("calc.distance", head, args, ["pairs"],
                         {"count": len(rows), "results": rows, "method": "hypot+atan2"}, notes)
        # schema 里 x1..y2 不再是必填（否则产品路径会把 pairs-only 拦在门外），缺字段在这点名
        missing = [k for k in ("x1", "y1", "x2", "y2") if args.get(k) is None]
        if missing:
            raise InvalidArguments(
                "calc.distance 两种写法二选一：单对给 x1/y1/x2/y2，批量给 "
                "pairs=[{x1,y1,x2,y2},…]。这次既没给 pairs，也缺 " + "、".join(missing),
                field=missing[0], details={"missing": missing, "pairs_max": PAIRS_MAX})
        x1 = _num(args, "x1")
        y1 = _num(args, "y1")
        x2 = _num(args, "x2")
        y2 = _num(args, "y2")
        z1 = _num(args, "z1", required=False)
        z2 = _num(args, "z2", required=False)
        d = _distance_of(x1, y1, x2, y2, z1, z2)
        extra = f"、Δz {d['dz']}" if "dz" in d else ""
        head = (f"calc.distance：平距 {d['length_2d']}，方位角 {d['azimuth_deg']}°"
                f"（数学角 {d['angle_deg']}°），ΔX {d['dx']}、ΔY {d['dy']}，"
                f"中点 {d['midpoint']}{extra}")
        deg = d.pop("degenerate", None)
        data = {"method": "hypot+atan2", **d}
        if deg:
            data["degenerate"] = deg
        return _done("calc.distance", head, args,
                     ["x1", "y1", "x2", "y2", "z1", "z2"], data, notes)

    _tool(reg, 
        name="calc.distance",
        handler=calc_distance,
        description=("Distance and direction between two points, 2D or with Z, or many pairs at "
                     "once. Coincident points are a success with a degenerate note."),
        input_schema=_schema({
            "x1": _n("起点 X"), "y1": _n("起点 Y"), "x2": _n("终点 X"), "y2": _n("终点 Y"),
            "z1": _n("起点 Z（可选，给了就连 length_3d 一起算）"),
            "z2": _n("终点 Z（可选）"),
            "pairs": _arr(f"多对点，每条是 {{x1,y1,x2,y2,z1?,z2?}} 对象，一次最多 {PAIRS_MAX} 对"),
        })
    )

    async def calc_coord(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        axis = _choice(args, "axis_convention", ("cad", "survey"), "cad")
        bx, by = _xy(args, "base")
        forward_keys = ("distance", "angle_deg", "azimuth_deg", "dms")
        has_forward = any(args.get(k) is not None for k in forward_keys)
        has_target = args.get("target") is not None
        if has_target and has_forward:
            raise InvalidArguments("calc.coord 一次只做一件事：正算给 base+distance+一个角，"
                                   "反算给 base+target。这次两边都给了，我不替你选",
                                   field="target", details={"given": [k for k in
                                                                      ("target",) + forward_keys
                                                                      if args.get(k) is not None]})
        if not has_target and not has_forward:
            raise InvalidArguments("calc.coord 要么正算（base + distance + angle_deg/azimuth_deg/dms 之一），"
                                   "要么反算（base + target）", field="distance")
        # 测量口径 X 北 Y 东，CAD 口径 X 东 Y 北：内部统一成 (东, 北)，出口换回去，并回显用了哪一种
        be, bn = (by, bx) if axis == "survey" else (bx, by)
        bz = None
        if isinstance(args.get("base"), (list, tuple)) and len(args["base"]) > 2:
            bz = float(args["base"][2])
        if has_target:
            tx, ty = _xy(args, "target")
            tz = None
            if isinstance(args.get("target"), (list, tuple)) and len(args["target"]) > 2:
                tz = float(args["target"][2])
            te, tn = (ty, tx) if axis == "survey" else (tx, ty)
            inv = G.coord_inverse(be, bn, te, tn, bz, tz)
            out_dx, out_dy = (inv["dy"], inv["dx"]) if axis == "survey" else (inv["dx"], inv["dy"])
            data = {"mode": "inverse", "axis_convention_applied": axis,
                    "dx": _r(out_dx), "dy": _r(out_dy), "dz": _r(inv["dz"]) if inv["dz"] else None,
                    "length_2d": _r(inv["length_2d"]), "length_3d": _r(inv["length_3d"]),
                    "angle_deg": _r(inv["angle_deg"]), "azimuth_deg": _r(inv["azimuth_deg"]),
                    "dms": inv["dms"], "method": "hypot+atan2"}
            head = (f"calc.coord 反算：平距 {data['length_2d']}，方位角 {data['azimuth_deg']}°"
                    f"（{inv['dms']}），数学角 {data['angle_deg']}°，"
                    f"ΔX {data['dx']}、ΔY {data['dy']}")
            return _done("calc.coord", head, args, ["base", "target", "axis_convention"], data, notes)
        which, value = _exactly_one(args, ("angle_deg", "azimuth_deg", "dms"), "calc.coord")
        distance = _num(args, "distance")
        if distance is None:
            raise InvalidArguments("正算要 distance：calc.coord 只知道起点和目标点时用反算，"
                                   "知道距离和方向时才用正算", field="distance")
        if which == "azimuth_deg":
            rad, kind = math.radians(value), True
        elif which == "angle_deg":
            rad, kind = math.radians(value), False
        else:
            rad, kind = math.radians(value), False
        ex, ey = G.coord_forward(be, bn, distance, rad, kind)
        px, py = (ey, ex) if axis == "survey" else (ex, ey)
        data = {"mode": "forward", "axis_convention_applied": axis, "angle_kind_applied": which,
                "point": (_r(px), _r(py)), "distance": _r(distance),
                "dx": _r(px - bx), "dy": _r(py - by),
                "angle_deg": _r(G.math_angle_deg(ex - be, ey - bn)),
                "azimuth_deg": _r(G.azimuth_deg(ex - be, ey - bn)),
                "dms": G.dms_text(G.math_angle_deg(ex - be, ey - bn)),
                "method": "base+distance+direction"}
        head = (f"calc.coord 正算：从 ({bx}, {by}) 走 {G.r(distance)} 到 "
                f"({G.r(px)}, {G.r(py)})，方位角 {data['azimuth_deg']}°，"
                f"ΔX {data['dx']}、ΔY {data['dy']}")
        return _done("calc.coord", head, args,
                     ["base", "distance", "angle_deg", "azimuth_deg", "dms", "axis_convention"],
                     data, notes)

    _tool(reg, 
        name="calc.coord",
        handler=calc_coord,
        description=("Forward: base + distance + exactly one of angle_deg / azimuth_deg / dms. "
                     "Inverse: base + target. axis_convention cad (X=east, default) or survey "
                     "(X=north); the one used is echoed."),
        input_schema=_schema({
            "base": _pt_prop("起点 [x, y] 或 [x, y, z]"),
            "target": _pt_prop("终点（反算时给这个，别和 distance 同时给）"),
            "distance": _n("正算的水平距离"),
            "angle_deg": _n("数学角：+X 为 0，逆时针为正"),
            "azimuth_deg": _n("方位角：从北顺时针"),
            "dms": {"type": ["string", "array", "object"], "description": "度分秒，如 「36 21 12」或 [36,21,12]"},
            "axis_convention": _s("cad（默认，X 东 Y 北）或 survey（X 北 Y 东）"),
        }, ["base"])
    )

    async def calc_gap(args: dict[str, Any]) -> dict[str, Any]:
        a = _pts(args, "a", min_count=1)
        b = _pts(args, "b", min_count=1)
        fa, dev_a = G.arc_flatten(a, _flag(args, "a_closed", False))
        fb, dev_b = G.arc_flatten(b, _flag(args, "b_closed", False))
        product = len(fa) * len(fb)
        if product > GAP_PRODUCT_MAX:
            raise InvalidArguments(f"calc.gap 这次要比 {len(fa)}×{len(fb)} = {product} 对顶点，"
                                   f"超过上限 {GAP_PRODUCT_MAX}：把两边各自裁剪到更少的顶点再算",
                                   field="a", details={"a_vertices": len(fa), "b_vertices": len(fb),
                                                       "max_product": GAP_PRODUCT_MAX})
        res = G.seg_seg_gap(fa, fb)
        data = {"method": "segment_pair_closest", "min_distance": _r(res["min_distance"]),
                "point_a": [_r(res["point_a"][0]), _r(res["point_a"][1])] if res["point_a"] else None,
                "point_b": [_r(res["point_b"][0]), _r(res["point_b"][1])] if res["point_b"] else None,
                "a_index": res["a_index"], "b_index": res["b_index"],
                "a_kind": res["a_kind"], "b_kind": res["b_kind"],
                "intersecting": res["intersecting"],
                "compared_vertices": product,
                "flattened": {"a_max_deviation": _r(dev_a), "b_max_deviation": _r(dev_b)}}
        if res["intersecting"]:
            data["warning"] = "两条折线本身已经相交，最近距离是 0——要的是让位距离就别用这条结果"
        head = (f"calc.gap：最近距离 {data['min_distance']}"
                f"（A 侧第 {res['a_index']} 段 ↔ B 侧第 {res['b_index']} 段，"
                f"{'已经相交' if res['intersecting'] else '不相交'}）")
        return _done("calc.gap", head, args, ["a", "b", "a_closed", "b_closed"], data,
                     notes=[f"带凸度的边按弦逼近（最大弦高 {G.r(dev_a)}/{G.r(dev_b)}）"] if (dev_a or dev_b) else [])

    _tool(reg, 
        name="calc.gap",
        handler=calc_gap,
        description=("Closest distance between two primitives, each read as a point (1 vertex), a "
                     "segment (2) or a polyline (3+), and whether they touch. Bulges are "
                     "chord-flattened."),
        input_schema=_schema({
            "a": _arr("第一侧点列 [x,y] 或 [x,y,bulge]"),
            "b": _arr("第二侧点列"),
            "a_closed": _b("第一侧是否闭合（默认 false）"),
            "b_closed": _b("第二侧是否闭合（默认 false）"),
        }, ["a", "b"])
    )


# ----------------------------------------------------------------------- B 角与格式


def _register_angles(reg: ToolRegistry) -> None:
    async def calc_angle(args: dict[str, Any]) -> dict[str, Any]:
        ax = _num(args, "ax")
        ay = _num(args, "ay")
        vx = _num(args, "vx")
        vy = _num(args, "vy")
        bx = _num(args, "bx")
        by = _num(args, "by")
        u = (ax - vx, ay - vy)
        w = (bx - vx, by - vy)
        lu, lw = math.hypot(*u), math.hypot(*w)
        scale = max(1.0, abs(vx), abs(vy))
        if lu <= G.REL_EPS * scale:
            raise InvalidArguments("顶点 V 与 A 重合（这条边长度为 0），夹角没有定义",
                                   field="vx", details={"arm_a": lu})
        if lw <= G.REL_EPS * scale:
            raise InvalidArguments("顶点 V 与 B 重合（这条边长度为 0），夹角没有定义",
                                   field="vx", details={"arm_b": lw})
        interior = G.angle_between(u, w)
        cross = u[0] * w[1] - u[1] * w[0]
        dot = u[0] * w[0] + u[1] * w[1]
        turn = math.degrees(math.atan2(cross, dot))
        bis = (u[0] / lu + w[0] / lw, u[1] / lu + w[1] / lw)
        data = {"method": "atan2(cross,dot)", "interior_deg": _r(interior),
                "interior_rad": _r(math.radians(interior)), "exterior_deg": _r(180.0 - interior),
                "reflex_deg": _r(360.0 - interior),
                "bisector_deg": _r(G.math_angle_deg(*bis)),
                "bisector_reflex_deg": _r(G.math_angle_deg(-bis[0], -bis[1])),
                "turn_deg": _r(turn),
                "side": "left" if cross > 0 else ("right" if cross < 0 else "collinear"),
                "arm_a": _r(lu), "arm_b": _r(lw),
                "azimuth_a_deg": _r(G.azimuth_deg(*u)), "azimuth_b_deg": _r(G.azimuth_deg(*w))}
        head = (f"calc.angle：内角 {data['interior_deg']}°，从 A 到 B 转向 "
                f"{data['turn_deg']}°（{data['side']}），角平分线 {data['bisector_deg']}°")
        return _done("calc.angle", head, args,
                     ["ax", "ay", "vx", "vy", "bx", "by"], data)

    _tool(reg, 
        name="calc.angle",
        handler=calc_angle,
        description=("Angle at a vertex (ax,ay)-(vx,vy)-(bx,by): interior / exterior / reflex, both "
                     "bisectors, the signed turn with its side. A zero-length arm names the "
                     "coincident points."),
        input_schema=_schema({"ax": _n("A 点 X"), "ay": _n("A 点 Y"), "vx": _n("顶点 X"),
                              "vy": _n("顶点 Y"), "bx": _n("B 点 X"), "by": _n("B 点 Y")},
                             ["ax", "ay", "vx", "vy", "bx", "by"])
    )

    async def calc_angle_convert(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        which, value = _exactly_one(args, ("deg", "rad", "grad", "dms"), "calc.angle_convert")
        deg = float(value)
        if which == "rad":
            deg = math.degrees(float(value))
        elif which == "grad":
            deg = float(value) * 0.9
        d, m, s = G.deg_to_dms(deg)
        data = {"method": f"from_{which}", "input_kind_applied": which,
                "deg": _r(deg), "deg_normalized": _r(G.norm_deg(deg)),
                "deg_signed": _r(G.wrap_signed(deg)), "rad": _r(math.radians(deg)),
                "grad": _r(deg / 0.9), "dms": [d, m, s], "dms_text": G.dms_text(deg),
                "total_seconds": _r(deg * 3600.0)}
        if which == "dms":
            notes.append("dms 的符号只作用于整个角度，分秒恒取正")
        # 正文要带上百分度：真机 T37 问的就是 grad，而原来只写 dms/deg/rad，
        # 卡面与存档上读不到用户要的那个数（模型当时靠完整返回体答对了，换个只读正文的模型就会自己凑）
        head = (f"calc.angle_convert：{data['dms_text']} = {data['deg']}° = {data['rad']} rad "
                f"= {data['grad']} gon")
        return _done("calc.angle_convert", head, args,
                     ["deg", "rad", "grad", "dms"], data, notes)

    _tool(reg, 
        name="calc.angle_convert",
        handler=calc_angle_convert,
        description=("Angle units: exactly one of deg / rad / grad / dms in, all four plus the 0..360 "
                     "and -180..180 forms out. dms accepts 「36 21 12」, [36,21,12] or {deg,min,sec}."),
        input_schema=_schema({"deg": _n("十进制度"), "rad": _n("弧度"), "grad": _n("百分度"),
                              "dms": {"type": ["string", "array", "object"],
                                      "description": "度分秒：「36 21 12」或 [36,21,12]"}})
    )


# -------------------------------------------------------------------------- C 相交


def _register_intersections(reg: ToolRegistry) -> None:
    async def calc_line_intersect(args: dict[str, Any]) -> dict[str, Any]:
        vals = [args.get(k) for k in ("x1", "y1", "x2", "y2", "x3", "y3", "x4", "y4")]
        if any(v is None for v in vals):
            missing = [k for k, v in zip(("x1", "y1", "x2", "y2", "x3", "y3", "x4", "y4"), vals)
                       if v is None]
            raise InvalidArguments(f"两条线各要四个数，缺 {'、'.join(missing)}："
                                   "x1,y1,x2,y2 是第一条，x3,y3,x4,y4 是第二条", field=missing[0])
        nums = [float(v) for v in vals]
        hit = G.line_line(*nums)
        seg = (hit.t is not None and hit.u is not None and 0.0 <= hit.t <= 1.0
               and 0.0 <= hit.u <= 1.0)
        data = {"method": "cross_parameter", "relation": hit.relation,
                "segments_intersect": seg, "angle_deg": _r(hit.angle_deg),
                "t": _r(hit.t) if hit.t is not None else None,
                "u": _r(hit.u) if hit.u is not None else None}
        if hit.point is not None:
            data["point"] = [_r(hit.point[0]), _r(hit.point[1])]
        if hit.gap is not None:
            data["gap"] = _r(hit.gap)
        if hit.relation == "collinear":
            data["no_solution"] = True
            data["reason"] = "两条线重合（在同一条直线上），交点是整段而不是一个点"
            head = "calc.line_intersect：这两条线在同一条直线上，没有唯一交点（重合）"
        elif hit.relation == "parallel":
            data["no_solution"] = True
            data["reason"] = f"两条线平行，间距 {G.r(hit.gap)}，夹角 {G.r(hit.angle_deg)}°"
            head = f"calc.line_intersect：平行不相交，间距 {data['gap']}"
        elif seg:
            head = (f"calc.line_intersect：交于 ({data['point'][0]}, {data['point'][1]})，"
                    f"夹角 {data['angle_deg']}°，两条线段都真的碰到了")
        else:
            data["warning"] = ("交点在延长线上：t 或 u 不在 0 到 1 之间，"
                               f"t={data['t']}、u={data['u']}——要把这两条线接上就得先延长")
            head = (f"calc.line_intersect：延长线交于 ({data['point'][0]}, {data['point'][1]})，"
                    f"但线段本身没碰到（t={data['t']}, u={data['u']}）")
        return _done("calc.line_intersect", head, args,
                     ["x1", "y1", "x2", "y2", "x3", "y3", "x4", "y4"], data)

    _tool(reg, 
        name="calc.line_intersect",
        handler=calc_line_intersect,
        description=("Intersection of two lines from raw endpoints, with the parameters t/u (inside "
                     "0..1 means the segments really touch) and the angle; a parallel pair also gives "
                     "the gap."),
        input_schema=_schema({"x1": _n("第一条起点 X"), "y1": _n("第一条起点 Y"),
                              "x2": _n("第一条终点 X"), "y2": _n("第一条终点 Y"),
                              "x3": _n("第二条起点 X"), "y3": _n("第二条起点 Y"),
                              "x4": _n("第二条终点 X"), "y4": _n("第二条终点 Y")},
                             ["x1", "y1", "x2", "y2", "x3", "y3", "x4", "y4"])
    )

    async def calc_circle_intersect(args: dict[str, Any]) -> dict[str, Any]:
        c1x = _num(args, "c1x")
        c1y = _num(args, "c1y")
        r1 = _num(args, "r1", positive=True)
        c2x = _num(args, "c2x")
        c2y = _num(args, "c2y")
        r2 = _num(args, "r2", positive=True)
        rel, pts, d, gap = G.circle_circle(c1x, c1y, r1, c2x, c2y, r2)
        data = {"method": "radical_line", "relation": rel, "center_distance": _r(d),
                "gap_or_overlap": _r(gap), "radius_sum": _r(r1 + r2), "radius_diff": _r(abs(r1 - r2)),
                "points": [[_r(p[0]), _r(p[1])] for p in pts]}
        if not pts:
            data["no_solution"] = True
            data["reason"] = (f"两圆{rel}：圆心距 {G.r(d)}，半径和 {G.r(r1 + r2)}，"
                              f"半径差 {G.r(abs(r1 - r2))}，间隙 {G.r(gap)}")
            head = f"calc.circle_intersect：{data['reason']}"
        else:
            # 交点坐标是这道题的得数，必须进正文（真机 T39 模型答对靠的是完整返回体，卡面上没有）
            shown = [[G.r(p[0]), G.r(p[1])] for p in pts[:2]]
            head = (f"calc.circle_intersect：{rel}，{len(pts)} 个交点 {shown}，"
                    f"圆心距 {data['center_distance']}")
        return _done("calc.circle_intersect", head, args,
                     ["c1x", "c1y", "r1", "c2x", "c2y", "r2"], data)

    _tool(reg, 
        name="calc.circle_intersect",
        handler=calc_circle_intersect,
        description=("Two circles: relation (separate / external tangent / intersect / internal "
                     "tangent / inside / concentric), the points, the centre distance and how far "
                     "apart or overlapped."),
        input_schema=_schema({"c1x": _n("圆1 圆心 X"), "c1y": _n("圆1 圆心 Y"), "r1": _n("圆1 半径（>0）"),
                              "c2x": _n("圆2 圆心 X"), "c2y": _n("圆2 圆心 Y"), "r2": _n("圆2 半径（>0）")},
                             ["c1x", "c1y", "r1", "c2x", "c2y", "r2"])
    )

    async def calc_arc_intersect(args: dict[str, Any]) -> dict[str, Any]:
        a = args.get("a")
        b = args.get("b")
        for name, raw in (("a", a), ("b", b)):
            if not isinstance(raw, (list, tuple)) or len(raw) < 4:
                raise InvalidArguments(f"{name} 要写成 [x1, y1, x2, y2] 或 [x1, y1, x2, y2, bulge]："
                                       "一段直线或圆弧（凸度缺省为 0）", field=name)
        aa = [float(v) for v in a[:4]] + [float(a[4]) if len(a) > 4 and a[4] is not None else 0.0]
        bb = [float(v) for v in b[:4]] + [float(b[4]) if len(b) > 4 and b[4] is not None else 0.0]
        res = G.arc_arc_intersect(aa, bb)
        acc = []
        for e in res["accepted"]:
            p = e.pop("point")
            e2 = {"point": [_r(p[0]), _r(p[1])]}
            for k, v in e.items():
                e2[k] = _r(v) if isinstance(v, float) else v
            acc.append(e2)
        rej = []
        for e in res["rejected"]:
            p = e.pop("point")
            e2 = {"point": [_r(p[0]), _r(p[1])], "why_rejected": e.pop("why_rejected")}
            for k, v in e.items():
                e2[k] = _r(v) if isinstance(v, float) else v
            rej.append(e2)
        data = {"method": "carrier_then_sweep_test", "carrier_a": res["carrier_a"],
                "carrier_b": res["carrier_b"], "accepted": acc, "rejected": rej,
                "notes": res["notes"], "tangent": res["tangent"]}
        if not acc:
            data["no_solution"] = True
        if acc:
            head = (f"calc.arc_intersect：{len(acc)} 个交点，第一个 "
                    f"({acc[0]['point'][0]}, {acc[0]['point'][1]})")
        else:
            why = (rej[0]["why_rejected"] if rej else (res["notes"][0] if res["notes"] else "不相交"))
            head = f"calc.arc_intersect：这两段弧没有交点——{why}"
        return _done("calc.arc_intersect", head, args, ["a", "b"], data)

    _tool(reg, 
        name="calc.arc_intersect",
        handler=calc_arc_intersect,
        description=("Intersect two arc-or-segment primitives, each written the way polylines are: "
                     "[x1, y1, x2, y2, bulge] (bulge 0 or omitted = straight). Candidates outside "
                     "either sweep come back with the reason. Entity reads drop the bulge."),
        input_schema=_schema({"a": _arr("第一段 [x1,y1,x2,y2] 或 [x1,y1,x2,y2,bulge]"),
                              "b": _arr("第二段 [x1,y1,x2,y2] 或 [x1,y1,x2,y2,bulge]")}, ["a", "b"])
    )


# ---------------------------------------------------------------------- D 圆与弧


def _arc_center_form(args: dict[str, Any]) -> G.Arc | None:
    """圆心式写法：cx, cy, radius, start_angle_deg, end_angle_deg 全给才成立。"""
    need = ("cx", "cy", "radius", "start_angle_deg", "end_angle_deg")
    if any(args.get(k) is None for k in need):
        return None
    cx, cy = float(args["cx"]), float(args["cy"])
    radius = float(args["radius"])
    a0 = math.radians(float(args["start_angle_deg"]))
    sweep = math.radians(float(args["end_angle_deg"]) - float(args["start_angle_deg"]))
    while sweep <= -math.pi:
        sweep += 2 * math.pi
    while sweep > math.pi:
        sweep -= 2 * math.pi
    chord = 2.0 * radius * abs(math.sin(sweep / 2.0))
    return G.Arc((cx, cy), radius, sweep, a0, a0 + sweep, chord,
                 radius * (1.0 - math.cos(sweep / 2.0)), radius * abs(sweep),
                 G.bulge_from_sweep(sweep))


def _arc_payload(arc: G.Arc) -> dict[str, Any]:
    return {"center": [_r(arc.center[0]), _r(arc.center[1])], "radius": _r(arc.radius),
            "diameter": _r(2.0 * arc.radius), "chord": _r(arc.chord), "sagitta": _r(arc.sagitta),
            "angle_deg": _r(abs(math.degrees(arc.sweep_rad))), "angle_rad": _r(abs(arc.sweep_rad)),
            "arc_length": _r(arc.arc_length), "bulge": _r(arc.bulge), "clockwise": arc.clockwise,
            "start_angle_deg": _r(G.norm_deg(math.degrees(arc.a0_rad))),
            "end_angle_deg": _r(G.norm_deg(math.degrees(arc.a1_rad)))}


def _closure_residual(arc: G.Arc) -> float:
    """尺寸链自己核一遍：半径与圆心角推回弦长、再推回弧长，看闭环差多少。"""
    half = abs(arc.sweep_rad) / 2.0
    chord_back = 2.0 * arc.radius * math.sin(half)
    len_back = arc.radius * abs(arc.sweep_rad)
    scale = max(1.0, arc.chord, arc.arc_length)
    return _r(max(abs(chord_back - arc.chord), abs(len_back - arc.arc_length)) / scale)


def _register_circles_arcs(reg: ToolRegistry) -> None:
    async def calc_circle_from(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        pts = _pts(args, "points", min_count=2)
        if len(pts) > 3:
            raise InvalidArguments("三点定圆最多给三个点（这次给了 "
                                   f"{len(pts)} 个）：要拟合圆用 calc.fit 的 circle",
                                   field="points", details={"got": len(pts)})
        radius = _num(args, "radius", required=False, positive=True)
        diameter = _num(args, "diameter", required=False, positive=True)
        triples: list[tuple[float, float, float]]
        if len(pts) == 3:
            if radius is not None or diameter is not None:
                raise InvalidArguments("三个点已经唯一确定一个圆，不要再给 radius/diameter："
                                       "多余的那项去掉", field="radius")
            circle = G.circumcircle((pts[0][0], pts[0][1]), (pts[1][0], pts[1][1]), (pts[2][0], pts[2][1]))
            if circle is None:
                data = {"method": "circumcircle", "no_solution": True,
                        "reason": "三点共线（曲率为 0）：这三点要画的是一条直线，不是圆",
                        "points": [[_r(p[0]), _r(p[1])] for p in pts]}
                return _done("calc.circle_from", "calc.circle_from：无解——" + data["reason"],
                             args, ["points"], data, notes)
            triples = [circle]
            label = "唯一"
        else:
            r = radius if radius is not None else (diameter / 2.0 if diameter is not None else None)
            if r is None:
                raise InvalidArguments("两个点要配 radius 或 diameter 才定得出圆："
                                       "或者改给三个点", field="radius")
            if diameter is not None and radius is not None:
                raise InvalidArguments("radius 和 diameter 只给一个（两个都给了我不替你选）",
                                       field="diameter")
            if diameter is not None:
                notes.append("按 diameter 的一半算半径")
            centers = G.centers_from_chord_radius((pts[0][0], pts[0][1]), (pts[1][0], pts[1][1]), r)
            label = "两解"
            if not centers:
                chord = G.dist2(pts[0][0], pts[0][1], pts[1][0], pts[1][1])
                data = {"method": "chord+radius", "no_solution": True,
                        "chord": _r(chord), "min_radius": _r(chord / 2.0),
                        "reason": f"半径 {G.r(r)} 小于半弦长 {G.r(chord / 2.0)}，这根弦画不出圆"}
                return _done("calc.circle_from", "calc.circle_from：无解——" + data["reason"],
                             args, ["points", "radius", "diameter"], data, notes)
            # 两点+半径这条路只给出圆心，半径是 caller 给的同一个数：在这里补成三元组，
            # 下游就只有一个解包形状，不必分两种写法
            triples = [(c[0], c[1], r) for c in centers]
        out = []
        for (cx, cy, rr) in triples:
            resid = max(abs(G.dist2(px, py, cx, cy) - rr) for (px, py, _b) in pts) if len(pts) == 3 else 0.0
            out.append({"center": [_r(cx), _r(cy)], "radius": _r(rr), "diameter": _r(2 * rr),
                        "circumference": _r(2 * math.pi * rr), "area": _r(math.pi * rr * rr),
                        "residual": _r(resid)})
        data = {"method": "circumcircle" if len(pts) == 3 else "chord+radius",
                "solution_count": len(out), "solutions": out, "label": label}
        if len(out) == 2:
            data["warning"] = "弦的两侧各有一个圆：两个解都给出来了，按图纸挑一个，别两个都画"
        first = out[0]
        head = (f"calc.circle_from：圆心 ({first['center'][0]}, {first['center'][1]})，"
                f"半径 {first['radius']}，面积 {first['area']}"
                + (f"（两个解，另一个圆心 {out[1]['center']}）" if len(out) == 2 else ""))
        return _done("calc.circle_from", head, args, ["points", "radius", "diameter"], data, notes)

    _tool(reg, 
        name="calc.circle_from",
        handler=calc_circle_from,
        description=("Circle from three points, or from two points plus radius/diameter (both centres "
                     "on either side of the chord). Collinear input is a stated no-solution."),
        input_schema=_schema({"points": _arr("三个点 [[x,y],[x,y],[x,y]]，或两个点 + radius/diameter"),
                              "radius": _n("两点写法时的半径"), "diameter": _n("两点写法时的直径")},
                             ["points"])
    )

    async def calc_arc(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        x1 = _num(args, "x1")
        y1 = _num(args, "y1")
        x2 = _num(args, "x2")
        y2 = _num(args, "y2")
        which, value = _exactly_one(args, ("bulge", "sagitta", "radius", "angle_deg", "arc_length"),
                                    "calc.arc")
        clockwise = _flag(args, "clockwise", False)
        sols, why = G.arc_closure((x1, y1), (x2, y2), which, value, clockwise)
        chord = G.dist2(x1, y1, x2, y2)
        if not sols:
            data = {"method": "arc_closure", "input_kind_applied": which, "chord": _r(chord),
                    "no_solution": True, "reason": why}
            return _done("calc.arc", f"calc.arc：无解——{why}", args,
                         ["x1", "y1", "x2", "y2", which, "clockwise"], data, notes)
        out = []
        for i, arc in enumerate(sols):
            payload = _arc_payload(arc)
            payload["closure_residual"] = _closure_residual(arc)
            if len(sols) > 1:
                payload["label"] = "minor" if abs(arc.sweep_rad) <= math.pi else "major"
            out.append(payload)
        data = {"method": "arc_closure", "input_kind_applied": which, "side_applied": "cw" if clockwise else "ccw",
                "chord": _r(chord), "solution_count": len(out), "solutions": out,
                "closure_residual": out[0]["closure_residual"]}
        if len(out) > 1:
            data["warning"] = "同一个半径能配优弧与劣弧两根弧：两个都给你，按图纸挑"
        a0 = out[0]
        head = (f"calc.arc：半径 {a0['radius']}，圆心角 {a0['angle_deg']}°，弧长 {a0['arc_length']}"
                f"（弦 {a0['chord']}、矢高 {a0['sagitta']}、凸度 {a0['bulge']}，"
                f"闭合差 {a0['closure_residual']}）")
        return _done("calc.arc", head, args,
                     ["x1", "y1", "x2", "y2", which, "clockwise"], data, notes)

    _tool(reg, 
        name="calc.arc",
        handler=calc_arc,
        description=("Arc parameter closure: endpoints plus EXACTLY ONE of bulge / sagitta / radius / "
                     "angle_deg / arc_length gives all six back; two knowns are refused by naming the "
                     "extra. bulge is tan(sweep/4), positive counter-clockwise, as in draw_polyline."),
        input_schema=_schema(_common_arc_props({
            "bulge": _n("凸度 tan(圆心角/4)，正为逆时针"), "sagitta": _n("矢高（拱高）"),
            "radius": _n("半径（会给优弧与劣弧两解）"), "angle_deg": _n("圆心角（度）"),
            "arc_length": _n("弧长")}),
            ["x1", "y1", "x2", "y2"])
    )

    async def calc_arc_point(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        arc = _arc_center_form(args)
        if arc is None:
            for k in ("cx", "cy", "start_angle_deg", "end_angle_deg"):
                if args.get(k) is not None:
                    raise InvalidArguments(f"给了 {k} 就必须同时给 cx、cy、radius、start_angle_deg、"
                                           "end_angle_deg 五个（缺一半我不知道怎么补）", field=k)
            x1, y1, x2, y2 = (_num(args, "x1"), _num(args, "y1"), _num(args, "x2"), _num(args, "y2"))
            which, value = _exactly_one(args, ("bulge", "sagitta", "radius", "angle_deg", "arc_length"),
                                        "calc.arc_point")
            sols, why = G.arc_closure((x1, y1), (x2, y2), which, value, _flag(args, "clockwise", False))
            if not sols:
                data = {"no_solution": True, "reason": why, "method": "arc_closure"}
                return _done("calc.arc_point", f"calc.arc_point：无解——{why}", args,
                             ["x1", "y1", "x2", "y2", which], data, notes)
            arc = sols[0]
            if len(sols) > 1:
                arc = min(sols, key=lambda a: abs(a.sweep_rad))
                notes.append("半径给的是优弧与劣弧两解，这里取了劣弧；要另一解就用 calc.arc 看两个解")
        sampling = [k for k in ("fraction", "count", "interval") if args.get(k) is not None]
        if len(sampling) != 1:
            raise InvalidArguments("calc.arc_point 要恰好给一种取点方式：fraction（比例）、"
                                   f"count（等分份数）或 interval（按间距打点），这次给了 {len(sampling)} 个"
                                   + (f"：{'、'.join(sampling)}" if sampling else ""),
                                   field=sampling[0] if sampling else "fraction")
        kind = sampling[0]
        if kind == "fraction":
            fr = _num(args, "fraction")
            pts = [G.arc_point(arc, fr)]
            step = None
            count = 1
        elif kind == "count":
            n = _int(args, "count", minimum=2, maximum=GRID_POINTS_MAX)
            pts = [G.arc_point(arc, i / (n - 1)) for i in range(n)]
            step = arc.arc_length / (n - 1)
            count = n
        else:
            step = _num(args, "interval", positive=True)
            count = min(GRID_POINTS_MAX, int(math.floor(arc.arc_length / step)) + 1)
            pts = [G.arc_point(arc, min(1.0, i * step / arc.arc_length)) for i in range(count)]
            if arc.arc_length / step + 1 > GRID_POINTS_MAX:
                notes.append(f"按间距要打 {int(arc.arc_length / step) + 1} 个点，超过上限 {GRID_POINTS_MAX}，"
                             f"这里只给前 {count} 个")
        out = [[_r(p[0]), _r(p[1])] for p in pts]
        data = {"method": "arc_parametric_sampling", "point_count": len(out), "points": out,
                "step_applied": _r(step) if step else None,
                "arc_length": _r(arc.arc_length), "sweep_deg": _r(abs(math.degrees(arc.sweep_rad))),
                "center": [_r(arc.center[0]), _r(arc.center[1])], "radius": _r(arc.radius),
                "overshoot": _r(arc.arc_length - (len(out) - 1) * step) if step else None,
                "tangent_deg_at_first": _r(G.arc_tangent_deg(arc, 0.0))}
        head = (f"calc.arc_point：{len(out)} 个点，第一个 ({out[0][0]}, {out[0][1]})，"
                f"弧长 {data['arc_length']}")
        return _done("calc.arc_point", head, args,
                    ["fraction", "count", "interval", "cx", "cy", "radius", "start_angle_deg",
                     "end_angle_deg", "x1", "y1", "x2", "y2", "bulge"], data, notes)

    _tool(reg, 
        name="calc.arc_point",
        handler=calc_arc_point,
        description=("Points on an arc: at a length fraction, split into N equal parts, or stamped "
                     "every interval. Same definitions as calc.arc or explicit "
                     "cx/cy/radius/start_angle_deg/end_angle_deg."),
        input_schema=_schema(_common_arc_props({
            "cx": _n("圆心式写法的圆心 X"), "cy": _n("圆心式写法的圆心 Y"),
            "radius": _n("半径（端点式写法里它是五者之一）"),
            "start_angle_deg": _n("圆心式写法的起始角（度，逆时针为正）"),
            "end_angle_deg": _n("圆心式写法的终止角（度）"),
            "bulge": _n("凸度"), "sagitta": _n("矢高"), "angle_deg": _n("圆心角（度）"),
            "arc_length": _n("弧长"), "fraction": _n("取弧长的比例位置，0 到 1"),
            "count": _n("等分份数（>=2）"), "interval": _n("按弧长间距打点的步长")}),
            [])
    )

    async def calc_sector_area(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        radius = _num(args, "radius", positive=True)
        which, value = _exactly_one(args, ("angle_deg", "arc_length", "sagitta", "chord"),
                                    "calc.sector_area")
        major = _flag(args, "major", False)
        if which == "angle_deg":
            theta = math.radians(abs(value))
        elif which == "arc_length":
            theta = abs(value) / radius
        elif which == "sagitta":
            c = (radius - abs(value)) / radius
            if abs(c) > 1.0:
                data = {"no_solution": True, "method": "sector_segment_area",
                        "reason": f"矢高 {G.r(abs(value))} 与半径 {G.r(radius)} 配不上："
                                  f"(R−s)/R = {G.r(c)} 超出 [-1, 1]",
                        "radius": _r(radius)}
                return _done("calc.sector_area", "calc.sector_area：无解——" + data["reason"],
                             args, ["radius", which, "major"], data, notes)
            theta = 2.0 * math.acos(max(-1.0, min(1.0, c)))
        else:
            s = abs(value) / (2.0 * radius)
            if s > 1.0 + G.REL_EPS:
                data = {"no_solution": True, "method": "sector_segment_area",
                        "reason": f"弦长 {G.r(abs(value))} 大于直径 {G.r(2 * radius)}",
                        "radius": _r(radius)}
                return _done("calc.sector_area", "calc.sector_area：无解——" + data["reason"],
                             args, ["radius", which, "major"], data, notes)
            theta = 2.0 * math.asin(min(1.0, s))
            if major:
                theta = 2.0 * math.pi - theta
                notes.append("按 major=true 取优弧")
        sector, segment, triangle = G.sector_segment(radius, theta)
        chord = 2.0 * radius * math.sin(min(theta, 2.0 * math.pi - theta) / 2.0)
        data = {"method": "sector_segment_area", "input_kind_applied": which,
                "side_applied": "major" if major else "minor", "radius": _r(radius),
                "angle_deg": _r(math.degrees(theta)), "angle_rad": _r(theta),
                "arc_length": _r(radius * theta), "chord": _r(chord),
                "sagitta": _r(radius * (1.0 - math.cos(theta / 2.0))),
                "sector_area": _r(sector), "segment_area": _r(segment), "triangle_area": _r(triangle),
                "sector_perimeter": _r(2.0 * radius + radius * theta),
                "segment_perimeter": _r(chord + radius * theta),
                "area_sum_check": _r(sector - (segment + triangle))}
        head = (f"calc.sector_area：扇形面积 {data['sector_area']}、弓形面积 {data['segment_area']}"
                f"（圆心角 {data['angle_deg']}°，弧长 {data['arc_length']}，弦 {data['chord']}）")
        return _done("calc.sector_area", head, args,
                     ["radius", which, "major"], data, notes)

    _tool(reg, 
        name="calc.sector_area",
        handler=calc_sector_area,
        description=("Sector and segment (bow-shaped) area: radius plus exactly one of angle_deg / "
                     "arc_length / sagitta / chord, with an area_sum_check that must be 0."),
        input_schema=_schema({"radius": _n("半径（>0）"), "angle_deg": _n("圆心角（度）"),
                              "arc_length": _n("弧长"), "sagitta": _n("矢高"), "chord": _n("弦长"),
                              "major": _b("弦长写法时是否取优弧（默认 false，会回显）")},
                             ["radius"])
    )


# ------------------------------------------------------------------ E 折线与区域


def _box_of(raw: Any, index: int, notes: list[str]) -> tuple[float, float, float, float]:
    """外包框的三种写法只在这一处认：min_x/max_x 对象、x1/y1/x2/y2 对象、四元数组。"""
    if isinstance(raw, dict):
        raw = unquote_keys(raw, f"boxes 第 {index} 个", notes)
        if all(k in raw and raw[k] is not None for k in ("min_x", "min_y", "max_x", "max_y")):
            a, b, c, d = (float(raw["min_x"]), float(raw["min_y"]), float(raw["max_x"]),
                          float(raw["max_y"]))
        elif all(k in raw and raw[k] is not None for k in ("x1", "y1", "x2", "y2")):
            a, b, c, d = (float(raw["x1"]), float(raw["y1"]), float(raw["x2"]), float(raw["y2"]))
            notes.append(f"boxes 第 {index} 个按 x1,y1,x2,y2 读成两角点")
        else:
            raise InvalidArguments(f"boxes 第 {index} 个要写成 {{min_x, min_y, max_x, max_y}} "
                                   "或 {x1, y1, x2, y2}", field="boxes", details={"index": index})
    elif isinstance(raw, (list, tuple)) and len(raw) >= 4:
        a, b, c, d = (float(raw[0]), float(raw[1]), float(raw[2]), float(raw[3]))
    else:
        raise InvalidArguments(f"boxes 第 {index} 个要写成 [min_x, min_y, max_x, max_y] "
                               "或同义的对象", field="boxes", details={"index": index})
    for v in (a, b, c, d):
        if v != v or v in (float("inf"), float("-inf")):
            raise InvalidArguments(f"boxes 第 {index} 个含 NaN 或无穷大", field="boxes",
                                   details={"index": index})
    if a > c or b > d:
        notes.append(f"boxes 第 {index} 个两角点写反了，已按小到大归正")
    return (min(a, c), min(b, d), max(a, c), max(b, d))


def _register_polylines(reg: ToolRegistry) -> None:
    async def calc_polyline(args: dict[str, Any]) -> dict[str, Any]:
        pts = _pts(args, "points", min_count=2)
        closed = _flag(args, "closed", False)
        st = G.poly_metrics(pts, closed)
        flat, dev = G.arc_flatten(pts, closed)
        pairs, trunc = G.self_intersections(flat, SELF_INT_MAX)
        data = {"method": "shoelace+bulge_arc", "vertex_count": len(pts),
                "segment_count": st.n_seg, "arc_count": st.n_arc,
                "length_straight": _r(st.length_straight), "length_arc": _r(st.length_arc),
                "length_total": _r(st.length_straight + st.length_arc),
                "signed_area": _r(st.signed_area), "area": _r(abs(st.signed_area)),
                "centroid": [_r(st.centroid[0]), _r(st.centroid[1])] if st.centroid else None,
                "bbox": [_r(v) for v in st.bbox] if st.bbox else None,
                "orientation": st.orientation, "closed_applied": closed,
                "self_intersect_pairs": [[i, j] for i, j in pairs],
                "self_intersect_count": len(pairs), "self_intersect_truncated": trunc,
                "flattened": {"max_deviation": _r(dev)}}
        notes = []
        if not closed:
            notes.append("closed=false：长度按开口算；面积/重心仍按首尾闭合算（要开口面积就别看这两个数）")
            data["area_scope"] = "as_if_closed"
        if st.orientation == "degenerate":
            data["warning"] = ("有向面积为 0：这条环自交或来回折返，重心与绕行方向都没有定义，"
                               "别把它当成一块面积用")
        if trunc:
            data["warning_self_intersect"] = (f"自交对只列了前 {SELF_INT_MAX} 对，"
                                              f"实际不止这些——别把这份结果当成全都找到了")
        head = (f"calc.polyline：总长 {data['length_total']}"
                f"（直线段 {data['length_straight']} + 弧段 {data['length_arc']}），"
                f"面积 {data['area']}，重心 {data['centroid']}，绕向 {data['orientation']}")
        return _done("calc.polyline", head, args, ["points", "closed"], data, notes)

    _tool(reg, 
        name="calc.polyline",
        handler=calc_polyline,
        description=("Polyline metrics from raw vertices: straight and arc lengths separately, signed "
                     "and absolute area (shoelace plus exact circular-segment correction on bulged "
                     "edges), centroid, bbox including arc extremes, winding and self-intersections."),
        input_schema=_schema({"points": _arr("点列 [x,y] 或 [x,y,bulge]，最多 2000 个"),
                              "closed": _b("是否闭合（默认 false；开口时面积按首尾闭合算并说破）")},
                             ["points"])
    )

    async def calc_point_in_polygon(args: dict[str, Any]) -> dict[str, Any]:
        ring = _pts(args, "ring", min_count=3)
        queries = _pts(args, "points", min_count=1)
        tol = _num(args, "tolerance", required=False)
        flat, dev = G.arc_flatten(ring, True)
        scale = max(1.0, abs(flat[0][0]), abs(flat[0][1]))
        use_tol = tol if tol is not None else 1e-9 * scale
        closed_ring = list(flat)
        if closed_ring[0] != closed_ring[-1]:
            closed_ring.append(closed_ring[0])
        rows = []
        for i, (px, py, bulge) in enumerate(queries):
            dist, edge, foot = G.boundary_closest(closed_ring, px, py)
            w = G.winding_number(closed_ring, px, py)
            on = dist <= use_tol
            rows.append({"index": i, "point": [_r(px), _r(py)],
                         "inside": (not on) and w != 0, "on_boundary": on,
                         "winding_number": w, "nearest_edge_index": edge,
                         "distance_to_boundary": _r(dist),
                         "nearest_point": [_r(foot[0]), _r(foot[1])]})
        ignored = [i for i, q in enumerate(queries) if abs(q[2]) > 0]
        data = {"method": "winding_number_chord", "ring_vertices": len(closed_ring),
                "tolerance_applied": _r(use_tol), "count": len(rows), "results": rows,
                "flattened": {"max_deviation": _r(dev)}}
        if ignored:
            data["ring_note"] = f"查询点里的凸度不参与判定（只看点位置）：带凸度的下标 {ignored}"
        inside_n = sum(1 for r in rows if r["inside"])
        # 每个查询点离边界多远要摆进正文：只说「1 个点，0 个在环内」的话，
        # 用户/模型都得再去 data 里翻（真机 T45 就是只发一个点、其余自己讲）
        detail = "；".join(f"第 {r['index'] + 1} 个"
                           f"{'在环内' if r['inside'] else ('压在边界上' if r['on_boundary'] else '不在环内')}"
                           f"（离边界 {r['distance_to_boundary']}）"
                           for r in rows[:6])
        head = (f"calc.point_in_polygon：{len(rows)} 个点，{inside_n} 个在环内"
                + (f"：{detail}" + (f"…共 {len(rows)} 个" if len(rows) > 6 else "") if rows else ""))
        return _done("calc.point_in_polygon", head, args, ["ring", "points", "tolerance"], data,
                     notes=[f"环按 {len(closed_ring)} 个顶点判定（弦逼近最大偏差 {G.r(dev)}）"] if dev else [])

    _tool(reg, 
        name="calc.point_in_polygon",
        handler=calc_point_in_polygon,
        description=("Point-in-ring test for many query points: inside / on_boundary with a tolerance "
                     "you can set, winding number, nearest boundary edge and the distance to it."),
        input_schema=_schema({"ring": _arr("环的点列 [x,y] 或 [x,y,bulge]，至少 3 个"),
                              "points": _arr("要判定的点列 [[x,y], ...]"),
                              "tolerance": _n("算「压在边界上」的距离容差（缺省按环尺度给一个小值并回显）")},
                             ["ring", "points"])
    )

    async def calc_bbox(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        raw_boxes = args.get("boxes")
        if not isinstance(raw_boxes, list) or not raw_boxes:
            raise InvalidArguments("boxes 要写成对象或数组的列表，例如 "
                                   "[[min_x, min_y, max_x, max_y], {x1, y1, x2, y2}]", field="boxes")
        if len(raw_boxes) > BOXES_MAX:
            raise InvalidArguments(f"boxes 一次最多 {BOXES_MAX} 个（这次 {len(raw_boxes)} 个）：{BATCH_WAY_OUT}",
                                   field="boxes", details={"max": BOXES_MAX, "got": len(raw_boxes)})
        boxes = [_box_of(raw, i, notes) for i, raw in enumerate(raw_boxes)]
        ux0 = min(b[0] for b in boxes)
        uy0 = min(b[1] for b in boxes)
        ux1 = max(b[2] for b in boxes)
        uy1 = max(b[3] for b in boxes)
        ix0 = max(b[0] for b in boxes)
        iy0 = max(b[1] for b in boxes)
        ix1 = min(b[2] for b in boxes)
        iy1 = min(b[3] for b in boxes)
        overlap = ix0 < ix1 and iy0 < iy1
        pairs = []
        relations = []
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                a, b = boxes[i], boxes[j]
                if a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]:
                    kind = "disjoint"
                elif (a[0] <= b[0] and a[1] <= b[1] and a[2] >= b[2] and a[3] >= b[3]):
                    kind = "i_contains_j"
                elif (b[0] <= a[0] and b[1] <= a[1] and b[2] >= a[2] and b[3] >= a[3]):
                    kind = "j_contains_i"
                else:
                    kind = "overlap"
                    w = min(a[2], b[2]) - max(a[0], b[0])
                    h = min(a[3], b[3]) - max(a[1], b[1])
                    pairs.append({"a": i, "b": j, "overlap_area": _r(w * h)})
                relations.append({"a": i, "b": j, "relation": kind})
        xs = sorted(boxes)
        gap_x = max((xs[i + 1][0] - xs[i][2] for i in range(len(xs) - 1)), default=0.0)
        byy = sorted(boxes, key=lambda b: b[1])
        gap_y = max((byy[i + 1][1] - byy[i][3] for i in range(len(byy) - 1)), default=0.0)
        data = {"method": "interval_compare", "box_count": len(boxes),
                "union": [_r(ux0), _r(uy0), _r(ux1), _r(uy1)],
                "union_area": _r((ux1 - ux0) * (uy1 - uy0)),
                "intersection": ([_r(ix0), _r(iy0), _r(ix1), _r(iy1)] if overlap else None),
                "intersection_area": _r(max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)) if overlap else 0.0,
                "overlap_pairs": pairs, "pair_relations": relations,
                "max_gap_x": _r(max(0.0, gap_x)), "max_gap_y": _r(max(0.0, gap_y))}
        pts = args.get("points")
        if pts is not None:
            q = _pts(args, "points", min_count=1)
            data["contains_point"] = [{"index": i, "point": [_r(px), _r(py)],
                                       "inside_union": ux0 <= px <= ux1 and uy0 <= py <= uy1}
                                      for i, (px, py, _b) in enumerate(q)]
        if not overlap:
            data["warning"] = "这些框没有一个公共交集（intersection 为 null）——要的是两两关系就看 pair_relations"
        # 重叠面积要摆进正文（真机 T46 问的就是它，原来只给「重叠对数 1」）
        first_pair = f"，第一对重叠面积 {pairs[0]['overlap_area']}" if pairs else ""
        head = (f"calc.bbox：{len(boxes)} 个框，外包框（不是并集，并集要另算） "
                f"[{data['union'][0]}, {data['union'][1]}, {data['union'][2]}, {data['union'][3]}]，"
                f"公共交集面积 {data['intersection_area']}，重叠对数 {len(pairs)}{first_pair}")
        return _done("calc.bbox", head, args, ["boxes", "points"], data, notes)

    _tool(reg, 
        name="calc.bbox",
        handler=calc_bbox,
        description=("Bounding-box algebra: union, common intersection, every overlapping pair with "
                     "its area, pairwise relation, points-in-union and the largest X/Y gaps for "
                     "packing. Boxes as {min_x,min_y,max_x,max_y}, {x1,y1,x2,y2} or 4 numbers."),
        input_schema=_schema({"boxes": _arr(f"框数组，最多 {BOXES_MAX} 个"),
                              "points": _arr("可选：要判断是否落在并集里的点列")}, ["boxes"])
    )

    async def calc_offset_polyline(args: dict[str, Any]) -> dict[str, Any]:
        pts = _pts(args, "points", min_count=2)
        offset = _num(args, "offset")
        if offset is None:
            raise InvalidArguments("offset 要写成一个数字（带符号：沿前进方向的左手侧为正）",
                                   field="offset")
        if abs(offset) <= G.REL_EPS:
            raise InvalidArguments("offset 是 0：偏移量等于 0 就没有第二条线，直接画原线就行",
                                   field="offset")
        closed = _flag(args, "closed", False)
        limit = _num(args, "miter_limit", required=False)
        use_limit = MITER_LIMIT_DEFAULT if limit is None else float(limit)
        out, kinds, degen, pairs, trunc = G.miter_offset(pts, offset, closed, use_limit)
        after = G.poly_metrics(out, closed)
        data = {"method": "miter_of_offset_edges", "offset_applied": _r(offset),
                "side_applied": "left" if offset > 0 else "right",
                "miter_limit_applied": _r(use_limit), "closed_applied": closed,
                "points": [[_r(p[0]), _r(p[1]), _r(p[2])] for p in out],
                "join_types": kinds, "degenerate_indices": degen,
                "self_intersect": bool(pairs), "self_intersect_pairs": [[i, j] for i, j in pairs[:SELF_INT_MAX]],
                "length_after": _r(after.length_straight + after.length_arc),
                "bulge_kept": True}
        notes = []
        if degen:
            data["warning"] = (f"有 {len(degen)} 个顶点斜接超出上限或两边平行（下标 {degen}）："
                               "那里给出的点是按其中一条边的等距线给的，不是真正的斜接交点，"
                               "要修就去把夹角改大或把 offset 改小")
        if pairs:
            data["warning_self_intersect"] = "偏移后的线自己交叉了：这一圈的偏移结果不能直接闭合成面，先减 offset"
        notes.append("凸度按同心弧保留，结果可直接喂 cad.draw_polyline")
        # 正文以前无论正负都印「左手侧 {offset}」：offset=-1 时写成「左手侧 -1.0」，自相矛盾，
        # 等于教反符号约定。真机 T47（左偏 1 给了 -1）与 T73（右偏 3 给了 +3）两轮独立复现同一个反向。
        # 现在按符号报真实的一侧，并把约定本身与顶点/长度一起摆进正文（得数不能只躺在 data 里）。
        side_word = _side_word(offset)
        shown = [[p[0], p[1]] for p in out[:6]]
        more = f"…共 {len(out)} 个" if len(out) > 6 else ""
        head = (f"calc.offset_polyline：{len(out)} 个顶点，沿前进方向{side_word} "
                f"{G.r(abs(offset))} 偏移完（约定：左手为正、右偏写负数，这次 offset={G.r(offset)}），"
                f"偏移后长度 {data['length_after']}，顶点 {shown}{more}，"
                f"{'有自交' if pairs else '无自交'}，退化顶点 {degen or '无'}")
        return _done("calc.offset_polyline", head, args,
                     ["points", "offset", "closed", "miter_limit"], data, notes)

    _tool(reg, 
        name="calc.offset_polyline",
        handler=calc_offset_polyline,
        description=("Parallel offset of a polyline by a signed distance (positive = left of travel). "
                     "Straight edges join by mitre, arc edges stay concentric so the bulge survives "
                     "and the returned [x, y, bulge] list draws as-is."),
        input_schema=_schema({"points": _arr("点列 [x,y] 或 [x,y,bulge]"),
                              "offset": _n("偏移距离，左手侧为正"),
                              "closed": _b("是否闭合（默认 false）"),
                              "miter_limit": _n(f"斜接长度上限（相对 offset 的倍数，默认 {MITER_LIMIT_DEFAULT} 并回显）")},
                             ["points", "offset"])
    )

    async def calc_simplify_polyline(args: dict[str, Any]) -> dict[str, Any]:
        pts = _pts(args, "points", min_count=2)
        tol = _num(args, "tolerance", required=False, minimum=0.0)
        if tol is None:
            raise InvalidArguments("tolerance 要写成一个数字：小于它的重复点与共线点会被去掉",
                                   field="tolerance")
        keep_ends = _flag(args, "keep_endpoints", True)
        kept, removed, reasons, dev = G.simplify(pts, tol, keep_ends)
        data = {"method": "duplicate_then_collinear", "tolerance_applied": _r(tol),
                "keep_endpoints_applied": keep_ends,
                "points": [[_r(p[0]), _r(p[1]), _r(p[2])] for p in kept],
                "vertex_count_before": len(pts), "vertex_count": len(kept),
                "removed_indices": removed, "removed_reasons": reasons,
                "max_deviation": _r(dev)}
        if len(kept) < 2:
            data["warning"] = "化简后不足两个点：容差比这根线本身还大，别用它画图"
        head = (f"calc.simplify_polyline：{len(pts)} 个点化简到 {len(kept)} 个，"
                f"删掉的下标 {removed or '无'}，最大偏离 {data['max_deviation']}")
        return _done("calc.simplify_polyline", head, args,
                     ["points", "tolerance", "keep_endpoints"], data)

    _tool(reg, 
        name="calc.simplify_polyline",
        handler=calc_simplify_polyline,
        description=("Clean a vertex list before drawing: drop duplicate consecutive vertices and "
                     "collinear ones within a tolerance; every removed index comes with its reason."),
        input_schema=_schema({"points": _arr("点列 [x,y] 或 [x,y,bulge]"),
                              "tolerance": _n("容差（同单位距离）"),
                              "keep_endpoints": _b("是否保住首尾两点（默认 true 并回显）")},
                             ["points", "tolerance"])
    )


# ------------------------------------------------------------- F 正多边形与阵列


def _register_polygons_grids(reg: ToolRegistry) -> None:
    async def calc_polygon(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        sides = _int(args, "sides", minimum=3, maximum=1024)
        which, value = _exactly_one(args, ("circumradius", "inradius", "side_length"), "calc.polygon")
        center = _xy(args, "center", required=False)
        if center is None:
            center = (0.0, 0.0)
            notes.append("没给 center：按 (0, 0) 算，要挪到别处用 calc.transform_points 平移")
        start = _num(args, "start_angle_deg", required=False)
        start = 0.0 if start is None else float(start)
        verts, derived = G.regular_polygon(sides, center, start, which, value)
        data = {"method": "regular_polygon", "sides": sides, "input_kind_applied": which,
                "center_applied": [_r(center[0]), _r(center[1])],
                "start_angle_deg_applied": _r(start),
                "vertices": [[_r(v[0]), _r(v[1])] for v in verts],
                "derived": {k: _r(v) for k, v in derived.items()},
                "next_step": "vertices 可直接喂 cad.draw_polyline 或 calc.polyline 复核"}
        d = data["derived"]
        head = (f"calc.polygon：{sides} 边形，边长 {d['side_length']}、内角 {d['interior_angle_deg']}°、"
                f"面积 {d['area']}、周长 {d['perimeter']}，外接圆半径 {d['circumradius']}")
        return _done("calc.polygon", head, args,
                     ["sides", "circumradius", "inradius", "side_length", "center",
                      "start_angle_deg"], data, notes)

    _tool(reg, 
        name="calc.polygon",
        handler=calc_polygon,
        description=("Regular n-gon: sides plus exactly one of circumradius / inradius / side_length, "
                     "returning the vertex list ready for cad.draw_polyline."),
        input_schema=_schema({"sides": _n("边数（3 到 1024）"),
                              "circumradius": _n("外接圆半径"), "inradius": _n("内切圆半径"),
                              "side_length": _n("边长"),
                              "center": _pt_prop("中心点，缺省 (0,0) 并回显"),
                              "start_angle_deg": _n("第一个顶点的起始角（默认 0）")},
                             ["sides"])
    )

    async def calc_grid(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        rect_keys = ("base", "dx", "dy", "rows", "cols")
        polar_keys = ("center", "count", "radius")
        has_rect = [k for k in rect_keys if args.get(k) is not None]
        has_polar = [k for k in polar_keys if args.get(k) is not None]
        if has_rect and has_polar:
            raise InvalidArguments("calc.grid 要么矩形阵列（base/dx/dy/rows/cols），要么环形阵列"
                                   f"（center/count/radius）：这次两套混着给了 {'、'.join(has_rect + has_polar)}",
                                   field=has_polar[0],
                                   details={"rect": has_rect, "polar": has_polar})
        if not has_rect and not has_polar:
            raise InvalidArguments("calc.grid 要写哪一套：矩形阵列给 base/dx/dy/rows/cols，"
                                   "环形阵列给 center/count/radius", field="base")
        rotate = _num(args, "rotate_deg", required=False)
        if has_rect:
            missing = [k for k in rect_keys if args.get(k) is None]
            if missing:
                raise InvalidArguments(f"矩形阵列还缺 {'、'.join(missing)}：base/dx/dy/rows/cols 五个都要给",
                                       field=missing[0])
            base = _xy(args, "base")
            dx = _num(args, "dx")
            dy = _num(args, "dy")
            rows = _int(args, "rows", minimum=1)
            cols = _int(args, "cols", minimum=1)
            if rows * cols > GRID_POINTS_MAX:
                raise InvalidArguments(f"矩形阵列这次要 {rows}×{cols} = {rows * cols} 个点，"
                                       f"超过上限 {GRID_POINTS_MAX}：{BATCH_WAY_OUT}",
                                       field="rows",
                                       details={"rows": rows, "cols": cols, "max": GRID_POINTS_MAX})
            pts = G.rect_array(base, dx, dy, rows, cols, rotate or 0.0)
            kind = "rectangular"
            extra = {"rows_applied": rows, "cols_applied": cols, "dx_applied": _r(dx),
                     "dy_applied": _r(dy), "rotate_deg_applied": _r(rotate or 0.0)}
        else:
            missing = [k for k in polar_keys if args.get(k) is None]
            if missing:
                raise InvalidArguments(f"环形阵列还缺 {'、'.join(missing)}：center/count/radius 三个都要给",
                                       field=missing[0])
            if has_rect:
                raise InvalidArguments("环形阵列不要再带 base/dx/dy/rows/cols："
                                       f"多余的是 {'、'.join(has_rect)}", field=has_rect[0])
            center = _xy(args, "center")
            count = _int(args, "count", minimum=2, maximum=GRID_POINTS_MAX)
            radius = _num(args, "radius", positive=True)
            start = _num(args, "start_angle_deg", required=False)
            end = _num(args, "end_angle_deg", required=False)
            pts = G.polar_array(center, count, radius, 0.0 if start is None else start, end)
            kind = "polar"
            step = 360.0 / count if end is None else (end - (start or 0.0)) / (count - 1)
            extra = {"count_applied": count, "radius_applied": _r(radius),
                     "start_angle_deg_applied": _r(start or 0.0), "end_angle_deg_applied": _r(end),
                     "angular_step_applied": _r(step)}
            chord = 2.0 * radius * math.sin(math.radians(abs(step)) / 2.0)
            extra["chord_between_neighbours"] = _r(chord)
        out = [[_r(p[0]), _r(p[1])] for p in pts]
        data = {"method": f"{kind}_array", "array_kind": kind, "point_count": len(out),
                "points": out, **extra,
                "next_step": "points 可逐个喂 cad.draw_circle / cad.insert_block，"
                             "整批走 cad.batch 的 from+each"}
        # 环形那一路的步距与相邻弦长要进正文（真机 T68 问的就是这两个数，原来只给首末点）
        extra_head = (f"，角度步距 {extra['angular_step_applied']}°，相邻弦长 "
                      f"{extra['chord_between_neighbours']}") if kind == "polar" else ""
        head = (f"calc.grid：{kind} 阵列 {len(out)} 个点，第一个 ({out[0][0]}, {out[0][1]})，"
                f"最后一个 ({out[-1][0]}, {out[-1][1]}){extra_head}")
        return _done("calc.grid", head, args,
                     ["base", "dx", "dy", "rows", "cols", "rotate_deg", "center", "count",
                      "radius", "start_angle_deg", "end_angle_deg"], data, notes)

    _tool(reg, 
        name="calc.grid",
        handler=calc_grid,
        description=("Array point lists: rectangular (base/dx/dy/rows/cols, optional rotate_deg) or "
                     "polar (center/count/radius, optional start and end angle). The two key sets are "
                     "mutually exclusive."),
        input_schema=_schema({"base": _pt_prop("矩形阵列基准点"), "dx": _n("列间距（可负）"),
                              "dy": _n("行间距（可负）"), "rows": _n("行数（>=1）"),
                              "cols": _n("列数（>=1）"), "rotate_deg": _n("整排阵列的旋转角"),
                              "center": _pt_prop("环形阵列圆心"), "count": _n("环形阵列个数（>=2）"),
                              "radius": _n("环形阵列半径"),
                              "start_angle_deg": _n("起始角（度）"),
                              "end_angle_deg": _n("终止角（度）；不给就整圈均布")}))


# --------------------------------------------------------- G 圆角·倒角·切线


def _register_fillet_tangents(reg: ToolRegistry) -> None:
    async def calc_fillet(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        keys = ("a1x", "a1y", "a2x", "a2y", "b1x", "b1y", "b2x", "b2y", "radius")
        missing = [k for k in keys if args.get(k) is None]
        if missing:
            raise InvalidArguments(f"裸坐标圆角要两条线段的四个端点加半径，还缺 {'、'.join(missing)}",
                                   field=missing[0])
        a1x, a1y, a2x, a2y = (float(args["a1x"]), float(args["a1y"]), float(args["a2x"]),
                              float(args["a2y"]))
        b1x, b1y, b2x, b2y = (float(args["b1x"]), float(args["b1y"]), float(args["b2x"]),
                              float(args["b2y"]))
        radius = _num(args, "radius", positive=True)
        corners, why = G.corners_of(a1x, a1y, a2x, a2y, b1x, b1y, b2x, b2y)
        if not corners:
            data = {"method": "corner_bisector", "no_solution": True, "reason": why,
                    "radius": _r(radius)}
            return _done("calc.fillet", f"calc.fillet：无解——{why}", args, keys, data, notes)
        sols, why2 = G.fillet_solutions(corners, radius)
        if not sols:
            data = {"method": "corner_bisector", "no_solution": True, "reason": why2,
                    "corner_count": len(corners), "radius": _r(radius),
                    "corners": [[_r(c.corner[0]), _r(c.corner[1])] for c in corners],
                    "interior_deg": [_r(c.interior_deg) for c in corners]}
            return _done("calc.fillet", f"calc.fillet：无解——{why2}", args, keys, data, notes)
        out = []
        for o in sols:
            out.append({"corner": [_r(o["corner"][0]), _r(o["corner"][1])],
                        "interior_deg": _r(o["interior_deg"]),
                        "center": [_r(o["center"][0]), _r(o["center"][1])],
                        "tangent_a": [_r(o["tangent_a"][0]), _r(o["tangent_a"][1])],
                        "tangent_b": [_r(o["tangent_b"][0]), _r(o["tangent_b"][1])],
                        "tangent_distance": _r(o["tangent_distance"]),
                        "max_radius": _r(o["max_radius"]),
                        "arc": _arc_payload(o["arc"])})
        data = {"method": "corner_bisector", "radius": _r(radius), "solution_count": len(out),
                "solutions": out,
                "next_step": "要落图就用 cad.draw_arc 画这段弧、再裁短两条边；"
                             "图上已有实体时也可以用 cad.fillet_lines 一次做完"}
        if len(out) > 1:
            data["warning"] = f"这两条线有 {len(out)} 个可用的角（四个方向都算）：解都给出来了，按图纸挑"
        s0 = out[0]
        head = (f"calc.fillet：R={data['radius']}，圆心 {s0['center']}，切点 "
                f"{s0['tangent_a']} 与 {s0['tangent_b']}，切距 {s0['tangent_distance']}，"
                f"弧长 {s0['arc']['arc_length']}")
        return _done("calc.fillet", head, args, list(keys), data, notes)

    _tool(reg, 
        name="calc.fillet",
        handler=calc_fillet,
        description=("Fillet between two raw segments, before anything exists in the drawing: centre, "
                     "tangent points, trim positions and arc parameters per corner. R too large gives "
                     "the maximum R. cad.fillet_lines needs two live entity ids."),
        input_schema=_schema({"a1x": _n("第一条线段起点 X"), "a1y": _n("第一条线段起点 Y"),
                              "a2x": _n("第一条线段终点 X"), "a2y": _n("第一条线段终点 Y"),
                              "b1x": _n("第二条线段起点 X"), "b1y": _n("第二条线段起点 Y"),
                              "b2x": _n("第二条线段终点 X"), "b2y": _n("第二条线段终点 Y"),
                              "radius": _n("圆角半径 R（>0）")},
                             ["a1x", "a1y", "a2x", "a2y", "b1x", "b1y", "b2x", "b2y", "radius"])
    )

    async def calc_chamfer(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        keys = ("a1x", "a1y", "a2x", "a2y", "b1x", "b1y", "b2x", "b2y")
        missing = [k for k in keys if args.get(k) is None]
        if missing:
            raise InvalidArguments(f"裸坐标倒角要两条线段的四个端点，还缺 {'、'.join(missing)}",
                                   field=missing[0])
        corners, why = G.corners_of(*[float(args[k]) for k in keys])
        why2 = "倒角距离超出了两边各自还剩的长度"
        d_a = _num(args, "distance_a", positive=True)
        which, value = _exactly_one(args, ("distance_b", "angle_deg"), "calc.chamfer")
        if not corners:
            data = {"method": "corner_points", "no_solution": True, "reason": why}
            return _done("calc.chamfer", f"calc.chamfer：无解——{why}", args, list(keys), data, notes)
        if which == "angle_deg":
            d_b_list = []
            for c in corners:
                try:
                    d_b_list.append(G.chamfer_other_distance(c.interior_deg, d_a, value))
                except CalcError as ex:
                    d_b_list.append(None)
                    notes.append(f"角 {G.r(c.interior_deg)}° 上这个倒角角解不出另一边距离：{ex.message}")
        else:
            d_b_list = [float(value)] * len(corners)
        out = []
        for c, d_b in zip(corners, d_b_list):
            if d_b is None:
                continue
            sols, why2 = G.chamfer_solutions([c], d_a, d_b)
            for o in sols:
                out.append({"corner": [_r(o["corner"][0]), _r(o["corner"][1])],
                            "interior_deg": _r(o["interior_deg"]),
                            "point_a": [_r(o["point_a"][0]), _r(o["point_a"][1])],
                            "point_b": [_r(o["point_b"][0]), _r(o["point_b"][1])],
                            "distance_a": _r(d_a), "distance_b": _r(d_b),
                            "line_length": _r(o["line_length"]),
                            "budget_a": _r(o["budget_a"]) if o["budget_a"] != float("inf") else None,
                            "budget_b": _r(o["budget_b"]) if o["budget_b"] != float("inf") else None})
        data = {"method": "corner_points", "input_kind_applied": which, "solution_count": len(out),
                "solutions": out, "next_step": "要落图就画这条连线并按 point_a/point_b 裁短两边"}
        if not out:
            data["no_solution"] = True
            data["reason"] = why2
            return _done("calc.chamfer", f"calc.chamfer：无解——{why2}", args, list(keys), data, notes)
        s0 = out[0]
        head = (f"calc.chamfer：倒角线从 {s0['point_a']} 到 {s0['point_b']}，长 "
                f"{s0['line_length']}（两边各退 {s0['distance_a']}/{s0['distance_b']}）")
        return _done("calc.chamfer", head, args, list(keys) + ["distance_a", "distance_b", "angle_deg"],
                     data, notes)

    _tool(reg, 
        name="calc.chamfer",
        handler=calc_chamfer,
        description=("Chamfer between two raw segments: distance along each side, or one distance "
                     "plus the chamfer angle. Gives the cut points and the length available on each "
                     "side."),
        input_schema=_schema({"a1x": _n("第一条起点 X"), "a1y": _n("第一条起点 Y"),
                              "a2x": _n("第一条终点 X"), "a2y": _n("第一条终点 Y"),
                              "b1x": _n("第二条起点 X"), "b1y": _n("第二条起点 Y"),
                              "b2x": _n("第二条终点 X"), "b2y": _n("第二条终点 Y"),
                              "distance_a": _n("第一条边上量出的倒角距离（>0）"),
                              "distance_b": _n("第二条边上量出的倒角距离"),
                              "angle_deg": _n("或者给倒角线与第一条边的夹角"),
                              },
                             ["a1x", "a1y", "a2x", "a2y", "b1x", "b1y", "b2x", "b2y", "distance_a"])
    )

    async def calc_tangent_to_circle(args: dict[str, Any]) -> dict[str, Any]:
        px = _num(args, "px")
        py = _num(args, "py")
        cx = _num(args, "cx")
        cy = _num(args, "cy")
        radius = _num(args, "r", positive=True)
        case, pts, length, angs, chord = G.tangent_from_point(px, py, cx, cy, radius)
        d = G.dist2(px, py, cx, cy)
        data = {"method": "right_triangle_on_radius", "case": case, "distance_to_center": _r(d),
                "radius": _r(radius), "tangent_length": _r(length),
                "contact_points": [[_r(p[0]), _r(p[1])] for p in pts],
                "contact_angle_deg": [_r(a) for a in angs],
                "chord_between_tangents": _r(chord)}
        if case in ("inside", "center"):
            data["no_solution"] = True
            data["reason"] = (f"点在圆内：点到圆心 {G.r(d)} < 半径 {G.r(radius)}，"
                              "从圆内的点引不出切线")
            return _done("calc.tangent_to_circle", "calc.tangent_to_circle：无切线——" + data["reason"],
                         args, ["px", "py", "cx", "cy", "r"], data)
        if case == "on":
            data["warning"] = "点在圆上：切线只有一条，就是过该点垂直于半径的那条"
        p0 = data["contact_points"][0]
        head = (f"calc.tangent_to_circle：{case}，切线长 {data['tangent_length']}，"
                f"切点 {p0}" + (f" 与 {data['contact_points'][1]}" if len(pts) > 1 else ""))
        return _done("calc.tangent_to_circle", head, args, ["px", "py", "cx", "cy", "r"], data)

    _tool(reg, 
        name="calc.tangent_to_circle",
        handler=calc_tangent_to_circle,
        description=("Tangent lines from a point to a circle: the contact points, tangent length and "
                     "the radius direction at each contact."),
        input_schema=_schema({"px": _n("外部点 X"), "py": _n("外部点 Y"), "cx": _n("圆心 X"),
                              "cy": _n("圆心 Y"), "r": _n("半径（>0）")},
                             ["px", "py", "cx", "cy", "r"])
    )

    async def calc_circle_tangents(args: dict[str, Any]) -> dict[str, Any]:
        c1x = _num(args, "c1x")
        c1y = _num(args, "c1y")
        r1 = _num(args, "r1", positive=True)
        c2x = _num(args, "c2x")
        c2y = _num(args, "c2y")
        r2 = _num(args, "r2", positive=True)
        ext, intl, notes_list = G.tangents_between_circles(c1x, c1y, r1, c2x, c2y, r2)

        def pack(items: list[dict[str, object]]) -> list[dict[str, Any]]:
            return [{"contact_a": [_r(o["contact_a"][0]), _r(o["contact_a"][1])],
                     "contact_b": [_r(o["contact_b"][0]), _r(o["contact_b"][1])],
                     "length": _r(o["length"]), "angle_deg": _r(o["angle_deg"])} for o in items]

        d = G.dist2(c1x, c1y, c2x, c2y)
        data = {"method": "reduce_to_point_tangent", "center_distance": _r(d),
                "radius_sum": _r(r1 + r2), "radius_diff": _r(abs(r1 - r2)),
                "external": pack(ext), "internal": pack(intl), "notes": notes_list,
                "external_count": len(ext), "internal_count": len(intl)}
        head = (f"calc.circle_tangents：外公切 {len(ext)} 条、内公切 {len(intl)} 条，"
                f"圆心距 {data['center_distance']}")
        if notes_list:
            head += "；" + "；".join(notes_list)
        return _done("calc.circle_tangents", head, args,
                     ["c1x", "c1y", "r1", "c2x", "c2y", "r2"], data)

    _tool(reg, 
        name="calc.circle_tangents",
        handler=calc_circle_tangents,
        description=("Common tangents of two circles: external (belt) and internal (crossed) families, "
                     "0 or 2 of each; a family that cannot exist says why from the centre distance."),
        input_schema=_schema({"c1x": _n("圆1 圆心 X"), "c1y": _n("圆1 圆心 Y"), "r1": _n("圆1 半径（>0）"),
                              "c2x": _n("圆2 圆心 X"), "c2y": _n("圆2 圆心 Y"), "r2": _n("圆2 半径（>0）")},
                             ["c1x", "c1y", "r1", "c2x", "c2y", "r2"])
    )


# ------------------------------------------------------------------ H 变换与拟合


def _register_transform_fit(reg: ToolRegistry) -> None:
    async def calc_transform_points(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        pts = _pts(args, "points", min_count=1)
        mirror = args.get("mirror")
        mirror = mirror.strip().lower() if isinstance(mirror, str) else mirror
        if mirror is not None and mirror not in ("x", "y", "both", "axis"):
            raise InvalidArguments("mirror 只认 x、y、both 或 axis（axis 还要给 mirror_axis_deg）",
                                   field="mirror", details={"got": str(mirror)[:40],
                                                            "allowed": ["x", "y", "both", "axis"]})
        axis_deg = _num(args, "mirror_axis_deg", required=False)
        if mirror == "axis" and axis_deg is None:
            raise InvalidArguments("mirror=axis 必须同时给 mirror_axis_deg（镜像轴的角度）",
                                   field="mirror_axis_deg")
        mirror_point = _xy(args, "mirror_point", required=False) or (0.0, 0.0)
        rotate = _num(args, "rotate_deg", required=False)
        about = _xy(args, "about", required=False)
        scale = _num(args, "scale", required=False)
        sx = _num(args, "sx", required=False)
        sy = _num(args, "sy", required=False)
        if scale is not None and (sx is not None or sy is not None):
            raise InvalidArguments("scale 与 sx/sy 只给一种：等比缩放用 scale，两轴不同用 sx 和 sy。"
                                   f"多余的是 {'、'.join(k for k in ("scale", "sx", "sy") if args.get(k) is not None)}",
                                   field="sx")
        if scale is not None:
            sx = sy = scale
        if sx is None and sy is not None:
            sx = sy
        if sy is None and sx is not None:
            sy = sx
        sx = 1.0 if sx is None else sx
        sy = 1.0 if sy is None else sy
        dx = _num(args, "dx", required=False) or 0.0
        dy = _num(args, "dy", required=False) or 0.0
        ops = []
        if mirror is not None:
            ops.append(f"mirror({mirror}{'' if axis_deg is None else '@' + str(axis_deg)})")
        if rotate is not None:
            ops.append(f"rotate({G.r(rotate)}°)")
        if (sx, sy) != (1.0, 1.0):
            ops.append(f"scale({G.r(sx)}, {G.r(sy)})")
        if dx or dy:
            ops.append(f"translate({G.r(dx)}, {G.r(dy)})")
        if not ops:
            raise InvalidArguments("calc.transform_points 至少要给一种变换：mirror、rotate_deg、"
                                   "scale/sx/sy 或 dx/dy", field="rotate_deg")
        if about is None and (rotate is not None or (sx, sy) != (1.0, 1.0)):
            notes.append("没给 about：旋转与缩放按 (0, 0) 做——要绕别的点就把 about 写上")
        about = about or (0.0, 0.0)
        out = G.transform_points(pts, mirror=mirror, mirror_axis_deg=axis_deg,
                                 mirror_point=mirror_point, rotate_deg=rotate, about=about,
                                 sx=sx, sy=sy, dx=dx, dy=dy)
        rows = [{"index": i, "before": [_r(p[0]), _r(p[1]), _r(p[2])],
                 "after": [_r(q[0]), _r(q[1]), _r(q[2])]} for i, (p, q) in enumerate(zip(pts, out))]
        data = {"method": "mirror_then_rotate_then_scale_then_translate", "applied_ops": ops,
                "about_effective": [_r(about[0]), _r(about[1])],
                "mirror_point_effective": [_r(mirror_point[0]), _r(mirror_point[1])],
                "scale_applied": [_r(sx), _r(sy)], "translate_applied": [_r(dx), _r(dy)],
                "count": len(rows), "points": [[_r(q[0]), _r(q[1]), _r(q[2])] for q in out],
                "detail": rows,
                "bulge_note": "镜像会把弧方向反过来，带凸度的点其凸度已取负"}
        first = rows[0]
        # 带凸度的段变换后凸度反向，这个数也得进正文：真机 T54 答对了 -0.25，但卡面上没有它
        bulge_txt = (f"，凸度 {first['before'][2]} → {first['after'][2]}"
                     if len(first["before"]) > 2 and abs(first["before"][2]) > 0 else "")
        head = (f"calc.transform_points：{len(rows)} 个点按 {' → '.join(ops)} 变换完，"
                f"第 1 个从 ({first['before'][0]}, {first['before'][1]}) 到 "
                f"({first['after'][0]}, {first['after'][1]}){bulge_txt}")
        return _done("calc.transform_points", head, args,
                     ["points", "mirror", "mirror_axis_deg", "mirror_point", "rotate_deg", "about",
                      "scale", "sx", "sy", "dx", "dy"], data, notes)

    _tool(reg, 
        name="calc.transform_points",
        handler=calc_transform_points,
        description=("Transform a point list: mirror (x / y / both / axis), rotate about a point, "
                     "uniform or per-axis scale, translate — always in that order, the one a block "
                     "reference uses. A mirror flips the bulge sign so arcs stay correct."),
        input_schema=_schema({"points": _arr("点列 [x,y] 或 [x,y,bulge]"),
                              "mirror": _s("x、y、both 或 axis"),
                              "mirror_axis_deg": _n("mirror=axis 时的镜像轴角度"),
                              "mirror_point": _pt_prop("镜像轴经过的点，缺省 (0,0) 并回显"),
                              "rotate_deg": _n("旋转角（度，逆时针为正）"),
                              "about": _pt_prop("旋转/缩放的基点，缺省 (0,0) 并回显"),
                              "scale": _n("等比缩放因子（与 sx/sy 互斥）"),
                              "sx": _n("X 轴缩放因子"), "sy": _n("Y 轴缩放因子"),
                              "dx": _n("平移 X"), "dy": _n("平移 Y")}, ["points"])
    )

    async def calc_fit(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        pts = _pts(args, "points", min_count=2)
        pairs = [(p[0], p[1]) for p in pts]
        bulged = [i for i, p in enumerate(pts) if abs(p[2]) > 0]
        if bulged:
            notes.append(f"拟合只看点位置，下标 {bulged} 上的凸度不参与")
        kind = _choice(args, "kind", ("line", "circle", "both"), "both")
        data = {"method": "least_squares", "point_count": len(pairs)}
        if kind in ("line", "both"):
            ln = G.fit_line(pairs)
            data["line"] = {"orientation": ln["orientation"], "slope": _r(ln["slope"]),
                            "intercept": _r(ln["intercept"]), "angle_deg": _r(ln["angle_deg"]),
                            "point_on_line": [_r(ln["point_on_line"][0]), _r(ln["point_on_line"][1])],
                            "rms": _r(ln["rms"]), "worst_index": ln["worst_index"],
                            "residuals": [_r(v) for v in ln["residuals"]]}
        if kind in ("circle", "both"):
            if len(pairs) < 3:
                notes.append("拟合圆至少三个点：这次点不够，只给了直线结果")
            else:
                cc = G.fit_circle(pairs)
                data["circle"] = {"center": [_r(cc["center"][0]), _r(cc["center"][1])],
                                  "radius": _r(cc["radius"]), "rms": _r(cc["rms"]),
                                  "worst_index": cc["worst_index"],
                                  "residuals": [_r(v) for v in cc["residuals"]],
                                  "method": cc["method"]}
        parts = []
        if "line" in data:
            parts.append(f"直线方向 {data['line']['angle_deg']}°、RMS {data['line']['rms']}")
        if "circle" in data:
            parts.append(f"圆心 {data['circle']['center']}、半径 {data['circle']['radius']}、"
                         f"RMS {data['circle']['rms']}")
        if "circle" in data and data["circle"]["rms"] > 1e-6 * max(1.0, data["circle"]["radius"]):
            data["warning"] = ("拟合圆的 RMS 不像是一个圆：这些点可能根本不共圆，"
                               "别把拟合半径当成真半径用")
        head = "calc.fit：" + "；".join(parts)
        return _done("calc.fit", head, args, ["points", "kind"], data, notes)

    _tool(reg, 
        name="calc.fit",
        handler=calc_fit,
        description=("Least-squares fit of a straight line and/or a circle to a point list, with "
                     "residuals, RMS and the worst index. The line takes the larger-variance axis so "
                     "vertical lines are fine; circle fitting is algebraic (Kasa)."),
        input_schema=_schema({"points": _arr("点列 [x,y]"),
                              "kind": _s("line、circle 或 both（默认 both）")}, ["points"])
    )

    async def calc_station(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        pts = _pts(args, "points", min_count=2)
        closed = _flag(args, "closed", False)
        start = _num(args, "start_station", required=False)
        start = 0.0 if start is None else float(start)
        if args.get("offset") is None:
            offs, offs_were_list = [], False
        else:
            offs, offs_were_list = _offsets(args, "offset")
        chain = G.Chain(pts, closed, start)
        mode = _pick_one_key(args, ("point", "station", "interval"), "calc.station",
                             hint="point 给要反求桩号的点，station 给要正求坐标的桩号，"
                                  "interval 给等距打桩的间距")
        data = {"method": "chainage_on_polyline_with_arcs", "mode": mode,
                "start_station_applied": _r(start), "closed_applied": closed,
                "length_total": _r(chain.total_length), "segment_count": len(chain.links),
                "offset_convention": "左手为正（沿前进方向看）",
                "offset_shape_applied": "list" if offs_were_list else "single"}
        rows: list[dict[str, Any]] = []
        if mode == "point":
            px, py = _xy(args, "point")
            proj = chain.station_of(px, py)
            foot = proj["projected_point"]
            row = {"station": _r(proj["station"]), "distance_to_line": _r(proj["distance"]),
                   "offset_applied": _r(proj["offset"]), "side": proj["side"],
                   "segment_index": proj["segment_index"],
                   "projected_point": [_r(foot[0]), _r(foot[1])],
                   "tangent_deg": _r(proj["tangent_deg"]), "radius": _r(proj["radius"]),
                   "at_endpoint": bool(proj.get("endpoint"))}
            if offs:
                walks = _offset_walks(foot, float(proj["tangent_deg"]), offs)
                row["side_point"] = walks[0]["point"]
                row["offset_requested"] = walks[0]["offset_applied"]
                if offs_were_list:
                    row["side_points"] = [w["point"] for w in walks]
                    row["per_offset"] = walks
            rows.append(row)
            data.update(row)
            head = (f"calc.station：桩号 {row['station']}，偏距 {row['offset_applied']}"
                    f"（{_side_word(float(row['offset_applied']))}），投影点 {row['projected_point']}，"
                    f"切向 {row['tangent_deg']}°，线长 {data['length_total']}")
            if offs:
                # 给了 offset 就得把边桩写进正文，只摆在 data 里等于让模型自己去翻
                head += "，" + "，".join(
                    f"边桩 {w['offset_applied']}（{_side_word(float(w['offset_applied']))}）→ {w['point']}"
                    for w in walks)
            if row["at_endpoint"]:
                data["warning"] = ("垂足落在线段的端点之外：这个桩号是最近端点的桩号，"
                                   "偏距是点到折线的距离，不是沿法线的偏距")
        elif mode == "station":
            s = _num(args, "station")
            info = chain.point_at(s)
            if not info.get("in_range"):
                data["no_solution"] = True
                data["range"] = [_r(info["range"][0]), _r(info["range"][1])]
                data["overshoot"] = _r(info["overshoot"])
                data["reason"] = (f"桩号 {G.r(s)} 不在这条折线的 {G.r(info['range'][0])} ~ "
                                  f"{G.r(info['range'][1])} 里，超出 {G.r(info['overshoot'])}")
                return _done("calc.station", "calc.station：" + data["reason"], args,
                             ["points", "closed", "start_station", "station", "offset"], data, notes)
            p = info["point"]
            row = {"station": _r(s), "point": [_r(p[0]), _r(p[1])],
                   "tangent_deg": _r(info["tangent_deg"]),
                   "normal_deg": _r(G.norm_deg(info["tangent_deg"] + 90.0)),
                   "segment_index": info["segment_index"], "radius": _r(info["radius"])}
            if offs:
                walks = _offset_walks(p, float(info["tangent_deg"]), offs)
                row["side_point"] = walks[0]["point"]
                if offs_were_list:
                    row["side_points"] = [w["point"] for w in walks]
                    row["per_offset"] = walks
            rows.append(row)
            data.update(row)
            head = (f"calc.station：桩号 {data['station']} 的坐标 {data['point']}"
                    + ("，" + "，".join(
                        f"边桩 {w['offset_applied']}（{_side_word(float(w['offset_applied']))}）→ {w['point']}"
                        for w in walks)
                       if offs_were_list else
                       (f"，边桩 {walks[0]['offset_applied']}（{_side_word(float(walks[0]['offset_applied']))}）"
                        f" → {data['side_point']}" if "side_point" in data else
                        # 只回中桩又不说破，模型就会自己顺手把偏距算完——真机 T32 第二轮正是这样把法向搞反，
                        # 报了 [10,5]/[10,-1]（真值 [7,2]/[13,2]）。出路句要贴在正文上，两个出口都贴。
                        "；这次没给 offset，所以只到中桩。要边桩请带着 offset 再发一次"
                        "（左手为正，右偏给负数；左右两边一次问完可写 offset: [3, -3]）")))
        else:
            step = _num(args, "interval", positive=True)
            n = min(GRID_POINTS_MAX, int(math.floor(chain.total_length / step)) + 1)
            if chain.total_length / step + 1 > GRID_POINTS_MAX:
                notes.append(f"按间距 {G.r(step)} 要打 {int(chain.total_length / step) + 1} 个桩，"
                             f"超过上限 {GRID_POINTS_MAX}，这里只给前 {n} 个")
            for i in range(n):
                s = start + i * step
                info = chain.point_at(min(s, start + chain.total_length))
                if not info.get("in_range"):
                    break
                p = info["point"]
                tang = math.radians(info["tangent_deg"])
                row = {"index": i, "station": _r(s), "point": [_r(p[0]), _r(p[1])],
                       "tangent_deg": _r(info["tangent_deg"])}
                if offs:
                    walks = _offset_walks(p, float(info["tangent_deg"]), offs)
                    row["side_point"] = walks[0]["point"]
                    if offs_were_list:
                        row["side_points"] = [w["point"] for w in walks]
                rows.append(row)
            data.update({"count": len(rows), "interval_applied": _r(step), "points": rows,
                         "covered_station": _r(rows[-1]["station"]) if rows else None,
                         "overshoot": _r(chain.total_length - (len(rows) - 1) * step) if rows else None})
            head = (f"calc.station：按间距 {G.r(step)} 打了 {len(rows)} 个桩，"
                    f"第一个 {rows[0]['point'] if rows else '无'}，"
                    f"最后一个 {rows[-1]['point'] if rows else '无'}")
        data["points_detail"] = rows
        return _done("calc.station", head, args,
                     ["points", "closed", "start_station", "point", "station", "interval", "offset"],
                     data, notes)

    _tool(reg, 
        name="calc.station",
        handler=calc_station,
        description=("Chainage along a polyline (arc-correct): project a point to get its station and "
                     "signed offset, place a point from a station, or stamp stations every interval. "
                     "Out-of-range comes back with the range."),
        input_schema=_schema({"points": _arr("中线点列 [x,y] 或 [x,y,bulge]"),
                              "closed": _b("是否闭合（默认 false）"),
                              "start_station": _n("起算桩号（默认 0 并回显）"),
                              "point": _pt_prop("反求桩号：给一个点"),
                              "station": _n("正求坐标：给一个桩号"),
                              "interval": _n("等距打点：给一个间距"),
                              "offset": {"type": ["number", "array"],
                                         "description": "偏距（左手为正，右偏写负数）；一次要多个就写成数组，如 [3, -3] 一发拿到左右两个边桩"},
                             }, ["points"])
    )


# ------------------------------------------------------------------ I 截面与单位


def _register_sections_units(reg: ToolRegistry) -> None:
    async def calc_section_properties(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        ring = _pts(args, "ring", min_count=3)
        axis = _choice(args, "axis", ("centroid", "bbox_bottom", "bbox_top", "origin"), "centroid")
        origin = _xy(args, "origin", required=False)
        if axis == "origin" and origin is None:
            raise InvalidArguments("axis=origin 必须同时给 origin（要绕哪个轴算）", field="origin")
        sp = G.section_props(ring, axis, origin)
        flat_note = sp["flattened"]
        data = {"method": sp["method"], "axis_applied": axis,
                "neutral_axis": [_r(sp["neutral_axis"][0]), _r(sp["neutral_axis"][1])],
                "area": _r(sp["area"]), "centroid": [_r(sp["centroid"][0]), _r(sp["centroid"][1])],
                "Ix_centroid": _r(sp["Ix_centroid"]), "Iy_centroid": _r(sp["Iy_centroid"]),
                "Ixy_centroid": _r(sp["Ixy_centroid"]), "I1": _r(sp["I1"]), "I2": _r(sp["I2"]),
                "principal_angle_deg": _r(sp["principal_angle_deg"]),
                "Ix_about_axis": _r(sp["Ix_about_axis"]), "Iy_about_axis": _r(sp["Iy_about_axis"]),
                "section_modulus": {k: _r(v) for k, v in sp["section_modulus"].items()},
                "radius_of_gyration": {k: _r(v) for k, v in sp["radius_of_gyration"].items()},
                "extremes": {k: _r(v) for k, v in sp["extremes"].items()},
                "flattened": {"max_deviation": _r(flat_note["max_deviation"]),
                              "vertices": flat_note["vertices"]}}
        if abs(sp["Ixy_centroid"]) > 1e-9 * max(1.0, abs(sp["I1"])):
            notes.append("这对轴不是主轴（Ixy 不为 0）：要看主轴就用 principal_angle_deg 转过去")
        # 绕形心以外的轴算时，`Ix_about_axis` 才是用户要的那个数（真机 T70 问绕底边，正文只印了形心轴的 72）
        axis_txt = (f"；绕所选轴（{axis}）的 Ix {data['Ix_about_axis']}" if axis != "centroid" else "")
        head = (f"calc.section_properties：面积 {data['area']}，形心 {data['centroid']}，"
                f"Ix {data['Ix_centroid']}、Iy {data['Iy_centroid']}，"
                f"主惯性矩 {data['I1']}/{data['I2']}（主轴角 {data['principal_angle_deg']}°），"
                f"上/下抵抗矩 {data['section_modulus']['top']}/{data['section_modulus']['bottom']}{axis_txt}")
        return _done("calc.section_properties", head, args, ["ring", "axis", "origin"], data, notes)

    _tool(reg, 
        name="calc.section_properties",
        handler=calc_section_properties,
        description=("Section properties of a closed outline given as vertices: area, centroid, second "
                     "moments and product about the centroid, principal moments with the axis angle, "
                     "section moduli to the four extreme fibres, radii of gyration."),
        input_schema=_schema({"ring": _arr("轮廓点列 [x,y] 或 [x,y,bulge]，至少 3 个"),
                              "axis": _s("centroid（默认）、bbox_bottom、bbox_top 或 origin"),
                              "origin": _pt_prop("axis=origin 时给定的轴位置")}, ["ring"])
    )

    async def calc_units(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        value = _num(args, "value")
        src = args.get("from", args.get("from_unit"))
        dst = args.get("to", args.get("to_unit"))
        if src is None:
            raise InvalidArguments("from 要写单位名或 INSUNITS 代号（1=in、2=ft、4=mm、5=cm、6=m、7=km…）",
                                   field="from")
        if dst is None:
            raise InvalidArguments("to 要写单位名或 INSUNITS 代号", field="to")
        kind = _choice(args, "kind", ("length", "area", "volume"), "length")
        scale = args.get("scale")
        direction = _choice(args, "direction", ("drawing_to_real", "real_to_drawing"),
                            "drawing_to_real")
        digits = _int(args, "digits", required=False, minimum=0, maximum=9)
        digits = G.PRECISION if digits is None else int(digits)
        mode = _choice(args, "rounding_mode", ("half_even", "half_up", "truncate"), "half_even")
        try:
            res = G.unit_convert(value, src, dst, kind, scale, direction, digits, mode)
        except CalcError as ex:
            # 单位认不出来、比例尺读不成——这是形状错，不是几何无解：要点名是哪个字段，
            # 而且**必须把出路写在同一句里**：真机 T57 它试了 `sq_meter` 被拒两次就放弃工具改口算了。
            det = getattr(ex, "details", None) or {}
            way_out = ("面积/体积换算不给面积单位名：写**长度**单位名再配 kind，"
                       "例：from=mm、to=m、kind=area（要代号就写 4=毫米、6=米）")
            raise InvalidArguments(f"{ex.message}。{way_out}",
                                   field=str(det.get("field") or "from"),
                                   details={**det, "hint": way_out}) from None
        except (TypeError, ValueError) as ex:
            raise InvalidArguments("from/to/value/scale 都要写成能读出来的单位名、代号或数字："
                                   f"{ex}", field="scale") from None
        data = {"method": "insunits_table", "result": res["result"], "factor": _r(res["factor"]),
                "power": res["power"], "kind_applied": kind,
                "from_applied": res["from"], "to_applied": res["to"],
                "rounding_mode_applied": res["rounding_mode"], "digits_applied": digits,
                "scale_applied": _r(res["scale"]), "scale_text": res["scale_text"] or None,
                "direction_applied": direction if scale is not None else None,
                "scale_direction_note": ("1:500 的因子是 1/500：drawing_to_real 除以它（等于 ×500），"
                                         "real_to_drawing 乘以它" if scale is not None else None),
                "value": _r(value)}
        if kind != "length":
            data["warning"] = (f"{kind} 的换算是 {res['power']} 次方：{G.r(res['factor'])} 而不是"
                               f"一次方的长度因子——这一步最常用错，这里已按 {res['power']} 次方算")
        if mode == "half_even":
            data["rounding_note"] = ("half_even 是 Python 的银行家舍入：2.5 修成 2。"
                                     "要日常四舍五入就写 rounding_mode=half_up")
        # 幂次与生效位数进正文：真机 T57 问「因子和幂次」、T98 问「保留 6 位」，两个数原来都只在 data 里
        head = (f"calc.units：{G.r(value)} → {res['result']}（因子 {G.r(res['factor'])}，"
                f"{kind} 的幂次 {res['power']}，"
                f"{res['from']['name']} → {res['to']['name']}，"
                f"保留 {digits} 位、修约 {mode}）")
        return _done("calc.units", head, args,
                     ["value", "from", "to", "kind", "scale", "direction", "digits",
                      "rounding_mode"], data, notes)

    _tool(reg, 
        name="calc.units",
        handler=calc_units,
        description=("Unit and scale conversion keyed to the INSUNITS codes the drawing uses "
                     "(1=in, 2=feet, 4=mm, 5=cm, 6=m, 7=km, ...), for length, area or volume, plus a "
                     "drawing scale like 1:500 with an explicit direction."),
        input_schema=_schema({"value": _n("要换算的数值"),
                              "from": {"type": ["string", "integer"],
                                       "description": "源单位名或 INSUNITS 代号"},
                              "to": {"type": ["string", "integer"],
                                     "description": "目标单位名或 INSUNITS 代号"},
                              "kind": _s("length（默认）、area 或 volume"),
                              "scale": {"type": ["string", "number", "array"],
                                        "description": "比例尺，如 「1:500」、[1,500] 或直接给因子"},
                              "direction": _s("给了 scale 就必须选 drawing_to_real 或 real_to_drawing"),
                              "digits": _n("保留位数（默认 6 并回显）"),
                              "rounding_mode": _s("half_even（默认，Python 行为）、half_up 或 truncate")},
                             ["value", "from", "to"])
    )


# ------------------------------------------------------------ J 坐标换算与放样


def _register_coordination(reg: ToolRegistry) -> None:
    async def calc_offset_point(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        pts = _pts(args, "points", min_count=2)
        offs, offs_were_list = _offsets(args, "offset")
        closed = _flag(args, "closed", False)
        start = _num(args, "start_station", required=False)
        start = 0.0 if start is None else float(start)
        angle = _num(args, "angle_deg", required=False)
        chain = G.Chain(pts, closed, start)
        mode = _pick_one_key(args, ("point", "station"), "calc.offset_point",
                             hint="按桩号偏距就给 station；按法向偏移就给 point（参考线上要定位的那一点，"
                                  "如中桩坐标，先投影再走 offset）。两者只给一个")
        if mode == "point":
            px, py = _xy(args, "point")
            proj = chain.station_of(px, py)
            base = proj["projected_point"]
            tangent = float(proj["tangent_deg"])
            station = float(proj["station"])
            if proj.get("endpoint"):
                notes.append("给定的点在线段之外：垂足取的是最近端点，偏距按该点的切向算，"
                             "要真正的垂距就看 calc.station 的 distance_to_line")
        else:
            s = _num(args, "station")
            info = chain.point_at(s)
            if not info.get("in_range"):
                data = {"no_solution": True, "range": [_r(info["range"][0]), _r(info["range"][1])],
                        "overshoot": _r(info["overshoot"]),
                        "reason": (f"桩号 {G.r(s)} 不在 {G.r(info['range'][0])} ~ "
                                   f"{G.r(info['range'][1])} 之间")}
                return _done("calc.offset_point", "calc.offset_point：无解——" + data["reason"],
                             args, ["points", "station", "offset"], data, notes)
            base = info["point"]
            tangent = float(info["tangent_deg"])
            station = float(s)
        rows = _offset_walks(base, tangent, offs, angle)
        first = rows[0]
        data = {"method": "normal_offset_on_chain", "mode": mode, "station": _r(station),
                "base_point": [_r(base[0]), _r(base[1])], "point": first["point"],
                "offset_applied": first["offset_applied"], "tangent_deg": _r(tangent),
                "normal_deg": _r(G.norm_deg(tangent + 90.0)),
                "direction_applied": first["direction_applied"],
                "direction_deg_applied": first["direction_deg_applied"],
                "side_applied": first["side_applied"], "dist_moved": first["dist_moved"],
                "offset_shape_applied": "list" if offs_were_list else "single",
                "length_total": _r(chain.total_length),
                "same_formula_as": "calc.station 的 offset（偏距只在 geo_math.normal_offset 一处算）"}
        if offs_were_list:
            data["per_offset"] = rows
            data["side_points"] = [r["point"] for r in rows]
            head = (f"calc.offset_point：桩号 {data['station']} 的中桩 {data['base_point']}，"
                    + "，".join(f"偏距 {r['offset_applied']}（{_side_word(float(r['offset_applied']))}）"
                                f" → 边桩 {r['point']}" for r in rows))
        else:
            head = (f"calc.offset_point：桩号 {data['station']} 的中桩 {data['base_point']}，"
                    f"偏距 {G.r(offs[0])}（{_side_word(offs[0])}） → 边桩 {data['point']}")
        return _done("calc.offset_point", head, args,
                     ["points", "closed", "start_station", "point", "station", "offset",
                      "angle_deg"], data, notes)

    _tool(reg, 
        name="calc.offset_point",
        handler=calc_offset_point,
        description=("Coordinate offset along a reference line: locate a point on the line or a "
                     "station, then walk a signed perpendicular distance (positive = left of travel) "
                     "or an explicit angle_deg direction. Same formula as calc.station."),
        input_schema=_schema({"points": _arr("参考线点列 [x,y] 或 [x,y,bulge]"),
                              "closed": _b("参考线是否闭合（默认 false）"),
                              "start_station": _n("起算桩号（默认 0 并回显）"),
                              "point": _pt_prop("定位方式一：给一个点，先投影到参考线"),
                              "station": _n("定位方式二：给一个桩号"),
                              "offset": {"type": ["number", "array"],
                                         "description": "偏距（左手为正，右偏写负数）；要一次拿到左右两个边桩就写数组，如 [3, -3]"},
                              "angle_deg": _n("不给法向而按这个绝对方向偏移（度，数学角）")},
                             ["points", "offset"])
    )

    async def calc_coord_similarity(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        raw_from = _pts(args, "from_points", min_count=2)
        raw_to = _pts(args, "to_points", min_count=2)
        if len(raw_from) != len(raw_to):
            raise InvalidArguments(f"from_points 与 to_points 要一一对应，条数不同："
                                   f"{len(raw_from)} 对 {len(raw_to)}", field="to_points",
                                   details={"from": len(raw_from), "to": len(raw_to)})
        params = _choice(args, "params", ("similarity4", "rigid3", "affine6"), "similarity4")
        try:
            fit = G.similarity_fit([(p[0], p[1]) for p in raw_from],
                                    [(p[0], p[1]) for p in raw_to], params)
        except CalcError as ex:
            data = {"no_solution": True, "reason": ex.message, "n_pairs": len(raw_from),
                    "params_requested": params}
            return _done("calc.coord_similarity", f"calc.coord_similarity：解不出——{ex.message}",
                         args, ["from_points", "to_points", "params"], data, notes, ok=False)
        derived = fit["params"]
        data = {"method": fit["method"], "params": {k: (_r(v) if isinstance(v, float) else v)
                                                   for k, v in derived.items()},
                "rms": _r(fit["rms"]), "max_residual": _r(fit["max_residual"]),
                "residuals": [_r(v) for v in fit["residuals"]], "n_used": fit["n_used"],
                "usable_with": fit["usable_with"],
                "transform_arguments": {"rotate_deg": _r(derived.get("rotate_deg")),
                                        "dx": _r(derived.get("dx")), "dy": _r(derived.get("dy"))}}
        if params == "similarity4":
            data["transform_arguments"]["scale"] = _r(derived.get("scale"))
        if params == "affine6":
            data["transform_arguments"].update({"sx": _r(derived.get("sx")),
                                                "sy": _r(derived.get("sy"))})
            data["note"] = ("affine6 是六参数仿射（含各向异性与轴斜），它覆盖测量里所谓五参数的情形；"
                            "五参数本身定义分歧大，这里不冒充那一种")
        if fit["max_residual"] > 1e-6 * max(1.0, abs(raw_to[0][0])):
            data["warning"] = (f"最大残差 {G.r(fit['max_residual'])} 不是零：这些控制点对不上同一套变换，"
                               "先查是哪一对抄错了，别拿平均后的参数去搬图")
        head = (f"calc.coord_similarity：{fit['n_used']} 对控制点解出 {params}，"
                f"dx {data['params'].get('dx')}、dy {data['params'].get('dy')}、"
                f"旋转 {data['params'].get('rotate_deg')}°、"
                f"尺度 {data['params'].get('scale', data['params'].get('sx'))}，RMS {data['rms']}")
        return _done("calc.coord_similarity", head, args,
                     ["from_points", "to_points", "params"], data, notes)

    _tool(reg, 
        name="calc.coord_similarity",
        handler=calc_coord_similarity,
        description=("Solve the transform between two coordinate systems from common control pairs: "
                     "similarity4 (shift + rotate + scale), rigid3 (no scale) or affine6 (aniso/skew). "
                     "The output feeds calc.transform_points."),
        input_schema=_schema({"from_points": _arr("源坐标系里的控制点，按顺序一一对应"),
                              "to_points": _arr("目标坐标系里的同一批控制点"),
                              "params": _s("similarity4（默认）、rigid3 或 affine6")},
                             ["from_points", "to_points"])
    )

    async def calc_setout_intersect(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        a = _xy(args, "a")
        b = _xy(args, "b")
        combos = {"dist_dist": ("dist_a", "dist_b"),
                  "dist_azimuth": ("dist_a", "azimuth_a_deg"),
                  "azimuth_azimuth": ("azimuth_a_deg", "azimuth_b_deg"),
                  "angle_angle": ("angle_a_deg", "angle_b_deg")}
        given = sorted(k for k in ("dist_a", "dist_b", "azimuth_a_deg", "azimuth_b_deg",
                                   "angle_a_deg", "angle_b_deg") if args.get(k) is not None)
        matched = [name for name, keys in combos.items() if tuple(sorted(keys)) == tuple(given)]
        if not matched:
            raise InvalidArguments("calc.setout_intersect 要恰好给一组观测：dist_a+dist_b、"
                                   f"dist_a+azimuth_a_deg、azimuth_a_deg+azimuth_b_deg 或 "
                                   f"angle_a_deg+angle_b_deg（这次给的是 {'、'.join(given) or '一个都没给'}）",
                                   field=given[0] if given else "dist_a",
                                   details={"given": given, "allowed_combos": combos})
        kind = matched[0]
        obs = {k: float(args[k]) for k in combos[kind]}
        sols, why = G.setout_point(a, b, kind, obs)
        ab = G.coord_inverse(a[0], a[1], b[0], b[1])
        data = {"method": f"setout_{kind}", "kind": kind, "observations": {k: _r(v) for k, v in obs.items()},
                "baseline": {"a": [_r(a[0]), _r(a[1])], "b": [_r(b[0]), _r(b[1])],
                             "length": _r(ab["length_2d"]), "azimuth_deg": _r(ab["azimuth_deg"])},
                "angle_sense_applied": ("水平角从基线方向顺时针为正（要左边的解就把角写成负值）"
                                        if kind == "angle_angle" else None),
                "solution_count": len(sols),
                "solutions": [{k2: ([_r(v[0]), _r(v[1])] if isinstance(v, (list, tuple)) else
                                    (_r(v) if isinstance(v, float) else v))
                               for k2, v in s.items()} for s in sols]}
        data["angle_sense_applied"] = data["angle_sense_applied"] or None
        if not sols:
            data["no_solution"] = True
            data["reason"] = why
            return _done("calc.setout_intersect", f"calc.setout_intersect：无解——{why}", args,
                         ["a", "b"] + given, data, notes)
        if len(sols) > 1:
            data["warning"] = f"距离交会给出 {len(sols)} 个镜像解（基线两侧各一个）：两个都是数学解，按现场判哪一个"
        s0 = sols[0]
        head = (f"calc.setout_intersect：{kind} 共 {len(sols)} 个解，交出 "
                f"({G.r(s0['point'][0])}, {G.r(s0['point'][1])})"
                + (f"，另一个 ({G.r(sols[1]['point'][0])}, {G.r(sols[1]['point'][1])})" if len(sols) > 1 else ""))
        return _done("calc.setout_intersect", head, args, ["a", "b"] + given, data, notes)

    _tool(reg, 
        name="calc.setout_intersect",
        handler=calc_setout_intersect,
        description=("Set-out intersection from two control points: distance-distance, "
                     "distance-azimuth, azimuth-azimuth or angle-angle — exactly one combination, and "
                     "all mirror solutions are returned."),
        input_schema=_schema({"a": _pt_prop("控制点 A"), "b": _pt_prop("控制点 B"),
                              "dist_a": _n("A 到待定点的水平距离"), "dist_b": _n("B 到待定点的水平距离"),
                              "azimuth_a_deg": _n("A 到待定点的方位角"),
                              "azimuth_b_deg": _n("B 到待定点的方位角"),
                              "angle_a_deg": _n("A 上从基线 A→B 起的水平角"),
                              "angle_b_deg": _n("B 上从基线 B→A 起的水平角")}, ["a", "b"])
    )

    async def calc_traverse(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        raw = args.get("legs")
        if not isinstance(raw, list) or len(raw) < 2:
            raise InvalidArguments("legs 要写成对象数组，每条 {distance, azimuth_deg} 或 "
                                   "{distance, angle_left_deg} 或 {distance, angle_right_deg}，至少两条",
                                   field="legs")
        if len(raw) > TRAVERSE_MAX_LEGS:
            raise InvalidArguments(f"legs 一次最多 {TRAVERSE_MAX_LEGS} 条（这次 {len(raw)} 条）："
                                   f"{BATCH_WAY_OUT}", field="legs",
                                   details={"max": TRAVERSE_MAX_LEGS, "got": len(raw)})
        legs = []
        for i, item in enumerate(raw):
            if not isinstance(item, dict):
                raise InvalidArguments(f"legs 第 {i + 1} 条要写成对象（distance 加上一个方向），"
                                       "不是数组也不是数字", field="legs", details={"index": i})
            row = unquote_keys(item, f"legs 第 {i + 1} 条", notes)
            if row.get("distance") is None:
                raise InvalidArguments(f"legs 第 {i + 1} 条缺 distance", field="legs",
                                       details={"index": i, "missing": "distance"})
            dirs = [k for k in ("azimuth_deg", "angle_left_deg", "angle_right_deg")
                    if row.get(k) is not None]
            if len(dirs) != 1:
                raise InvalidArguments(f"legs 第 {i + 1} 条要恰好给一个方向量："
                                       f"azimuth_deg / angle_left_deg / angle_right_deg，"
                                       f"这次给了 {'、'.join(dirs) or '一个都没给'}",
                                       field="legs", details={"index": i, "given": dirs})
            legs.append({"distance": float(row["distance"]), dirs[0]: float(row[dirs[0]])})
        start = _xy(args, "start")
        start_az = _num(args, "start_azimuth_deg", required=False)
        if start_az is None and any("azimuth_deg" not in lg for lg in legs):
            raise InvalidArguments("用转折角算导线必须给 start_azimuth_deg（起始边的方位角），"
                                   "否则整条导线没有方向基准", field="start_azimuth_deg")
        end_raw = args.get("end")
        end: dict[str, float] | None = None
        if isinstance(end_raw, dict):
            end_raw = unquote_keys(end_raw, "end", notes)
            if end_raw.get("x") is None or end_raw.get("y") is None:
                raise InvalidArguments("end 要写成 {x, y}（附合导线要有终点坐标，可再给 azimuth_deg）",
                                       field="end")
            end = {"x": float(end_raw["x"]), "y": float(end_raw["y"]),
                   "azimuth_deg": (float(end_raw["azimuth_deg"])
                                   if end_raw.get("azimuth_deg") is not None else None)}
        elif end_raw is not None:
            raise InvalidArguments("end 要写成 {x, y, azimuth_deg?} 对象", field="end")
        tol = _num(args, "tolerance_denominator", required=False)
        tol = TOLERANCE_DENOM_DEFAULT if tol is None else float(tol)
        try:
            res = G.traverse(start, start_az, legs, end, tol)
        except CalcError as ex:
            raise InvalidArguments(f"导线算不下去：{ex.message}", field="legs",
                                   details=getattr(ex, "details", {})) from None
        
        prec = res["precision_denominator"]
        prec_out = None if not math.isfinite(prec) else _r(prec)
        data = {"method": res["method"], "leg_count": len(res["legs"]),
                "length_total": _r(res["length_total"]), "fx": _r(res["fx"]), "fy": _r(res["fy"]),
                "closing_error": _r(res["closing_error"]),
                "precision_denominator": prec_out,
                "precision_1_K": res["precision_1_K"],
                "angular_residual_deg": _r(res["angular_residual_deg"]),
                "angle_correction_each_deg": _r(res["angle_correction_each_deg"]),
                "angles_observed_sum": _r(res["angles_observed_sum"]),
                "angles_theoretical_sum": _r(res["angles_theoretical_sum"]),
                "allowed_closing_error": _r(res["allowed_closing_error"]),
                "tolerance_denominator_applied": _r(tol),
                "within_tolerance": res["within_tolerance"], "angle_kind": res["angle_kind"],
                "start_azimuth_deg_applied": _r(res["start_azimuth_deg"]),
                "legs": [{"index": o["index"], "azimuth_deg": _r(o["azimuth_deg"]),
                          "raw_azimuth_deg": _r(o["raw_azimuth_deg"]), "distance": _r(o["distance"]),
                          "dx": _r(o["dx"]), "dy": _r(o["dy"]),
                          "dx_correction": _r(o["dx_correction"]),
                          "dy_correction": _r(o["dy_correction"]),
                          "point": [_r(o["point"][0]), _r(o["point"][1])]} for o in res["legs"]],
                "adjusted_points": [[_r(p[0]), _r(p[1])] for p in res["points"]],
                "conventions": {"坐标增量": "dx = distance·sin(方位角)、dy = distance·cos(方位角)（+Y 为北）",
                                "角度闭合差": "等分改正（每角 −fβ/n）",
                                "坐标闭合差": "按边长比例改正"}}
        if not res["within_tolerance"]:
            data["warning"] = (f"全长闭合差 {G.r(res['closing_error'])} 超过允许的 "
                               f"{G.r(res['allowed_closing_error'])}（{G.r(tol)} 分之一）："
                               "这条导线超限了，先查外业别急着平差")
        if prec_out is None:
            data["precision_note"] = ("闭合差是 0：这条导线严丝合缝闭合，相对精度没有分母，"
                                      "所以 precision_denominator 给 null、不写 1/0")
            prec_text = "闭合差 0，完全闭合"
        else:
            prec_text = f"闭合差 {data['closing_error']}（1/{prec_out}）"
        head = (f"calc.traverse：{len(res['legs'])} 边、总长 {data['length_total']}，"
                f"fx {data['fx']}、fy {data['fy']}，{prec_text}，角度闭合差 "
                f"{data['angular_residual_deg']}°，{'在限内' if res['within_tolerance'] else '超限'}")
        return _done("calc.traverse", head, args,
                     ["start", "start_azimuth_deg", "legs", "end", "tolerance_denominator"],
                     data, notes)

    _tool(reg, 
        name="calc.traverse",
        handler=calc_traverse,
        description=("Traverse computation and adjustment: azimuths from either per-leg azimuth_deg or "
                     "turning angles (angle_left_deg / angle_right_deg), angular misclosure divided "
                     "equally, coordinate misclosure proportional to leg length."),
        input_schema=_schema({"start": _pt_prop("起点 {x, y}"),
                              "start_azimuth_deg": _n("起始方位角（用转折角时必填）"),
                              "legs": _arr(f"每条边 {{distance, azimuth_deg 或 angle_left_deg 或 "
                                           f"angle_right_deg}}，最多 {TRAVERSE_MAX_LEGS} 条"),
                              "end": {"type": ["object", "null"],
                                      "description": "附合终点 {x, y, azimuth_deg?}；不给就按闭合导线判"},
                              "tolerance_denominator": _n("允许的相对闭合差分母（默认 2000 并回显）")},
                             ["start", "legs"])
    )

    async def calc_gauss(args: dict[str, Any]) -> dict[str, Any]:
        args, notes = _clean(args)
        ell = G.make_ellipsoid(args.get("ellipsoid") or "CGCS2000")
        fe = _num(args, "false_easting", required=False)
        fe = 500000.0 if fe is None else float(fe)
        has_ll = args.get("lat_deg") is not None or args.get("lon_deg") is not None
        has_xy = args.get("x") is not None or args.get("y") is not None
        if has_ll and has_xy:
            raise InvalidArguments("calc.gauss 要么正算（lat_deg + lon_deg），要么反算（x + y）："
                                   "两边都给了我不替你选", field="x",
                                   details={"given": sorted(k for k in ("lat_deg", "lon_deg", "x", "y")
                                                            if args.get(k) is not None)})
        width = _int(args, "zone", required=False, minimum=3, maximum=6)
        cm = _num(args, "central_meridian_deg", required=False)
        zone_no = _int(args, "zone_number", required=False)
        if not has_ll and not has_xy:
            raise InvalidArguments("calc.gauss 要正算就给 lat_deg + lon_deg，要反算就给 x + y",
                                   field="lat_deg")
        if has_ll:
            lat = _num(args, "lat_deg")
            lon = _num(args, "lon_deg")
            if cm is None:
                if width is None:
                    width = 3
                zone_no, cm = G.gauss_zone(lon, width)
                notes.append(f"没给中央子午线：按 {width} 度带口径推出带号 {zone_no}、"
                             f"中央子午线 {G.r(cm)}°")
            res = G.gauss_forward(lat, lon, cm, ell, fe,
                                  7, zone_no if _flag(args, "with_zone_prefix", False) else None)
            mode = "forward"
        else:
            x = _num(args, "x")
            y_in = _num(args, "y")
            form = _choice(args, "y_form", ("natural", "with_false_easting", "with_zone"), "natural")
            if cm is None:
                if width is None or zone_no is None:
                    raise InvalidArguments("反算要定中央子午线：给 central_meridian_deg，"
                                           "或者给 zone（3 或 6）+ zone_number",
                                           field="central_meridian_deg")
                cm = 6.0 * zone_no - 3.0 if width == 6 else 3.0 * zone_no
            y_natural = y_in
            if form == "with_false_easting":
                y_natural = y_in - fe
            elif form == "with_zone":
                if zone_no is None:
                    raise InvalidArguments("y_form=with_zone 时必须给 zone_number，否则剥不掉带号",
                                           field="zone_number")
                y_natural = y_in - zone_no * 1_000_000.0 - fe
                notes.append(f"按带号 {zone_no} 与假东 {G.r(fe)} 剥成自然坐标 {G.r(y_natural)}")
            res = G.gauss_inverse(x, y_natural, cm, ell, fe)
            mode = "inverse"
            if not res.get("converged"):
                res["warning"] = (f"反算没收敛到 0.1 毫米（残差 {G.r(res['residual_m'])} 米）："
                                  "这个点可能离中央子午线太远，或 x/y 的口径不是本投影")
        if mode == "forward":
            x_out, y_nat_out = float(res["x"]), float(res["y_natural"])
        else:
            x_out, y_nat_out = float(x), float(y_natural)
        out = {"method": "gauss_kruger_transverse_mercator", "mode": mode,
               "ellipsoid_applied": ell[0], "central_meridian_used": _r(res["central_meridian_deg"]),
               "false_easting_applied": _r(fe), "zone_number_applied": zone_no,
               "semi_major_axis": _r(ell[1]), "inverse_flattening": (None if not ell[2]
                                                                     else _r(1.0 / ell[2])),
               "x": _r(x_out), "y_natural": _r(y_nat_out), "y": _r(y_nat_out + fe),
               "grid_convergence_deg": _r(res["grid_convergence_deg"]),
               "scale_factor": _r(res["scale_factor"]),
               "meridian_arc": _r(res["meridian_arc"]),
               "series_order": 7,
               "accuracy_note": ("正算用中央子午线处的等角泰勒级数到 7 阶、反算用牛顿迭代复用同一份系数："
                                 "扁率取 0 时与球面横轴墨卡托解析解一致（门里钉），"
                                 "不含方向改正与高程归化")}
        if "y_with_zone" in res:
            out["y_with_zone"] = _r(res["y_with_zone"])
        if "lat_deg" in res:
            out["lat_deg"] = _r(res["lat_deg"])
            out["lon_deg"] = _r(res["lon_deg"])
            out["converged"] = res["converged"]
            out["residual_m"] = _r(res["residual_m"])
            out["iterations"] = res["iterations"]
            head = (f"calc.gauss 反算：纬度 {out['lat_deg']}°、经度 {out['lon_deg']}°，"
                    f"收敛差 {out['residual_m']} 米，收敛角 {out['grid_convergence_deg']}°，"
                    f"μ={out['scale_factor']}")
        else:
            head = (f"calc.gauss 正算：x {out['x']}、y {out['y']}（自然 {out['y_natural']}），"
                    f"中央子午线 {out['central_meridian_used']}°，收敛角 "
                    f"{out['grid_convergence_deg']}°，μ={out['scale_factor']}")
        if res.get("warning"):
            notes.append(res["warning"])
        return _done("calc.gauss", head, args,
                     ["lat_deg", "lon_deg", "x", "y", "y_form", "ellipsoid", "zone",
                      "central_meridian_deg", "zone_number", "false_easting", "with_zone_prefix"],
                     out, notes)

    _tool(reg, 
        name="calc.gauss",
        handler=calc_gauss,
        description=("Gauss-Krüger projection: forward from lat_deg/lon_deg, inverse from x/y. Choose "
                     "the ellipsoid (CGCS2000 default, WGS84, Krassovsky, or [a, f]), 3 or 6 degree "
                     "zones, central meridian and false_easting (echoed). Returns grid convergence and "
                     "the point scale factor; no direction correction, no height reduction."),
        input_schema=_schema({"lat_deg": _n("大地纬度（度）"), "lon_deg": _n("大地经度（度）"),
                              "x": _n("反算：纵坐标 x（公里方向的自然值）"),
                              "y": _n("反算：横坐标，形式由 y_form 说明"),
                              "y_form": _s("natural（默认）、with_false_easting 或 with_zone"),
                              "ellipsoid": _s("CGCS2000（默认）、WGS84、Krassovsky 或 [a, f]"),
                              "zone": _n("分带宽：3 或 6（不给中央子午线时用它推）"),
                              "central_meridian_deg": _n("中央子午线经度"),
                              "zone_number": _n("带号（反算 with_zone 时用来剥带号）"),
                              "false_easting": _n("假东，默认 500000 并回显"),
                              "with_zone_prefix": _b("正算是否额外给冠带号的 y（默认 false）")}))
