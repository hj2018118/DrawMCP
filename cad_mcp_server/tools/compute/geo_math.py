"""几何与坐标算术的图元层：只认数字，不认 MCP 形状。

为什么单开这个文件：`geo.py` 那 33 个工具要共用同一份算法与同一套退化判据（凸度怎么读、
偏距往哪边走、闭合差怎么平差、弧怎么处理）。同一判据写两处早晚分家，所以实现只放这里，
工具层只负责形状宽容与文案。

失败一律抛 `safe_math.CalcError`：`calc.py` 已经会把它映射成 `error.type`，
另造一种异常等于把「怎么把错说成人话」再抄一遍。

几何上无解（两圆相离、点在圆内、三点共线、半径装不下）不是错误：这类一律返回空解加原因，
由工具层回成 `ok:true` 并把判据数字摆出来——把无解报成失败会让模型原地重试。
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

from cad_mcp_server.tools.compute.safe_math import CalcError

PRECISION = 6
# 判定「重合/平行/共线」用相对容差：图纸坐标常见 1e5~1e6 量级，绝对容差会一路误判
REL_EPS = 1e-9
MIN_RADIUS = 1e-12
TAU = 2.0 * math.pi
ARC_FLATTEN_STEP = math.pi / 12.0


def r(v: float, digits: int = PRECISION) -> float:
    """出口统一保留位数；修约口径由 `round_to` 单独决定，两者不是一回事。"""
    if v is None:
        return None
    f = float(v)
    return 0.0 if f == 0.0 else round(f, digits)


def norm_deg(a: float) -> float:
    return a % 360.0


def wrap_signed(a: float) -> float:
    x = (a + 180.0) % 360.0 - 180.0
    return x + 360.0 if x <= -180.0 else x


def math_angle_deg(dx: float, dy: float) -> float:
    """数学角：+X 为 0，逆时针为正。"""
    return norm_deg(math.degrees(math.atan2(dy, dx)))


def azimuth_deg(dx: float, dy: float) -> float:
    """方位角：+Y 为北、顺时针为正。与数学角差一次换轴，两者都回显才不会让模型猜。"""
    return norm_deg(math.degrees(math.atan2(dx, dy)))


def deg_to_dms(deg: float) -> tuple[int, int, float]:
    """十进制度 → 度分秒；符号只作用于整体。"""
    sign = -1 if deg < 0 else 1
    a = abs(float(deg))
    d = int(math.floor(a))
    m_full = (a - d) * 60.0
    m = int(math.floor(m_full))
    s = round((m_full - m) * 60.0, 6)
    if s >= 60.0 - 1e-9:
        s -= 60.0
        m += 1
    if m == 60:
        m, d = 0, d + 1
    return (sign * d, m, abs(s))


def dms_to_deg(d: float, m: float, s: float = 0.0) -> float:
    sign = -1.0 if d < 0 else 1.0
    return sign * (abs(float(d)) + abs(float(m)) / 60.0 + abs(float(s)) / 3600.0)


def dms_text(deg: float) -> str:
    d, m, s = deg_to_dms(deg)
    return f"{d}°{m}′{r(s, 4)}″"


def _cross(ox: float, oy: float, ax: float, ay: float, bx: float, by: float) -> float:
    return (ax - ox) * (by - oy) - (ay - oy) * (bx - ox)


def dist2(ax: float, ay: float, bx: float, by: float) -> float:
    return math.hypot(bx - ax, by - ay)


def dist3(a: Sequence[float], b: Sequence[float]) -> float:
    return math.sqrt(sum((float(x) - float(y)) ** 2 for x, y in zip(a, b)))


def angle_between(u: tuple[float, float], v: tuple[float, float]) -> float:
    lu, lv = math.hypot(*u), math.hypot(*v)
    if lu <= REL_EPS or lv <= REL_EPS:
        return 0.0
    c = max(-1.0, min(1.0, (u[0] * v[0] + u[1] * v[1]) / (lu * lv)))
    return math.degrees(math.acos(c))


@dataclass(frozen=True, slots=True)
class SegHit:
    closest: tuple[float, float]
    t: float
    dist_segment: float
    dist_line_signed: float
    segment_length: float
    within: bool
    degenerate: bool


def seg_hit(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> SegHit:
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)
    scale = max(1.0, abs(ax), abs(ay), abs(bx), abs(by))
    if length <= REL_EPS * scale:
        # 零长度线段退化成点：距离照算，但必须把退化说出来，别让调用方以为算出了方向
        return SegHit((ax, ay), 0.0, dist2(px, py, ax, ay), 0.0, 0.0, True, True)
    t = ((px - ax) * dx + (py - ay) * dy) / (length * length)
    tc = min(1.0, max(0.0, t))
    foot = (ax + tc * dx, ay + tc * dy)
    side = _cross(ax, ay, bx, by, px, py) / length
    return SegHit(foot, t, dist2(px, py, foot[0], foot[1]), side, length, 0.0 <= t <= 1.0, False)


@dataclass(frozen=True, slots=True)
class Cross:
    relation: str  # intersect | parallel | collinear
    point: tuple[float, float] | None
    t: float | None
    u: float | None
    angle_deg: float | None
    gap: float | None


def line_line(ax: float, ay: float, bx: float, by: float, cx: float, cy: float,
              dx: float, dy: float) -> Cross:
    """两条无限直线求交，并给出两个参数：落在 [0,1] 内才是两条线段真的相交。"""
    rx, ry = bx - ax, by - ay
    sx, sy = dx - cx, dy - cy
    den = rx * sy - ry * sx
    dot = rx * sx + ry * sy
    ang = math.degrees(math.atan2(abs(den), dot))
    prod = math.hypot(rx, ry) * math.hypot(sx, sy)
    off = _cross(ax, ay, bx, by, cx, cy)
    if abs(den) <= REL_EPS * max(prod, 1.0):
        if abs(off) <= REL_EPS * max(math.hypot(rx, ry), 1.0):
            return Cross("collinear", None, None, None, 0.0, 0.0)
        L = math.hypot(rx, ry)
        return Cross("parallel", None, None, None, 0.0, abs(off) / L if L > 0 else 0.0)
    t = ((cx - ax) * sy - (cy - ay) * sx) / den
    u = ((cx - ax) * ry - (cy - ay) * rx) / den
    return Cross("intersect", (ax + t * rx, ay + t * ry), t, u, ang, None)


def _seg_seg_distance(a1: float, a2: float, a3: float, a4: float,
                      b1: float, b2: float, b3: float, b4: float
                      ) -> tuple[float, tuple[float, float], tuple[float, float]]:
    """两条线段之间的最近距离与两个最近点（Ericson 的夹紧参数解法：先解无限直线参数，
    越界就退回端点重算另一侧——不这么做的话折线拐角处会给出「垂足在延长线上」的假最近点）。"""
    d1x, d1y = a3 - a1, a4 - a2
    d2x, d2y = b3 - b1, b4 - b2
    rx, ry = a1 - b1, a2 - b2
    A = d1x * d1x + d1y * d1y
    E = d2x * d2x + d2y * d2y
    F = d2x * rx + d2y * ry
    clamp = lambda v: min(1.0, max(0.0, v))
    if A <= REL_EPS and E <= REL_EPS:
        return dist2(a1, a2, b1, b2), (a1, a2), (b1, b2)
    if A <= REL_EPS:
        s, t = 0.0, clamp(-F / E)
    else:
        C = d1x * rx + d1y * ry
        if E <= REL_EPS:
            t, s = 0.0, clamp(-C / A)
        else:
            B = d1x * d2x + d1y * d2y
            denom = A * E - B * B
            s = clamp((B * F - C * E) / denom) if abs(denom) > REL_EPS else 0.0
            t = (B * s + F) / E
            if t < 0.0:
                t, s = 0.0, clamp(-C / A)
            elif t > 1.0:
                t, s = 1.0, clamp((B - C) / A)
    pa = (a1 + s * d1x, a2 + s * d1y)
    pb = (b1 + t * d2x, b2 + t * d2y)
    return dist2(pa[0], pa[1], pb[0], pb[1]), pa, pb


def seg_seg_gap(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> dict[str, object]:
    """两条点列（1 点=点、2 点=线段、≥3 点=折线）之间的最近距离、最近点对与是否相交。"""
    pa = [(float(q[0]), float(q[1])) for q in a]
    pb = [(float(q[0]), float(q[1])) for q in b]
    if not pa or not pb:
        raise CalcError("a 与 b 都要至少一个点", details={"field": "a,b"})
    sa = list(zip(pa, pa[1:]))
    sb = list(zip(pb, pb[1:]))
    best = (float("inf"), None, None, None, None)
    if sa and sb:
        for i, (p, q) in enumerate(sa):
            for j, (u, v) in enumerate(sb):
                d, foot_a, foot_b = _seg_seg_distance(p[0], p[1], q[0], q[1], u[0], u[1], v[0], v[1])
                if d < best[0]:
                    best = (d, foot_a, foot_b, i, j)
    elif len(pa) == 1 and len(pb) == 1:
        d = dist2(pa[0][0], pa[0][1], pb[0][0], pb[0][1])
        best = (d, pa[0], pb[0], None, None)
    else:
        pts, segs, other = (pa[0], sb, "a") if len(pa) == 1 else (pb[0], sa, "b")
        for j, (u, v) in enumerate(segs):
            h = seg_hit(pts[0], pts[1], u[0], u[1], v[0], v[1])
            if h.dist_segment < best[0]:
                best = (h.dist_segment,
                        (pts[0], pts[1]) if other == "a" else h.closest,
                        h.closest if other == "a" else (pts[0], pts[1]),
                        None if other == "a" else j,
                        j if other == "a" else None)
    inter = False
    for p, q in sa:
        for u, v in sb:
            c = line_line(p[0], p[1], q[0], q[1], u[0], u[1], v[0], v[1])
            if c.relation == "intersect" and c.t is not None and c.u is not None \
                    and 0.0 <= c.t <= 1.0 and 0.0 <= c.u <= 1.0:
                inter = True
                break
        if inter:
            break
    return {"min_distance": 0.0 if best[0] == float("inf") else best[0],
            "point_a": best[1], "point_b": best[2], "a_index": best[3], "b_index": best[4],
            "intersecting": inter, "a_kind": _kind(pa), "b_kind": _kind(pb)}


def _kind(pts: Sequence[tuple[float, float]]) -> str:
    return {1: "point", 2: "segment"}.get(len(pts), "polyline")


def circle_circle(c1x: float, c1y: float, r1: float, c2x: float, c2y: float, r2: float
                  ) -> tuple[str, list[tuple[float, float]], float, float]:
    """(关系, 交点, 圆心距, 间隙或重叠深度)；间隙为正=还差多少，为负=已经重叠多少。"""
    d = dist2(c1x, c1y, c2x, c2y)
    scale = max(1.0, r1, r2, d)
    ux, uy = ((c2x - c1x) / d, (c2y - c1y) / d) if d > REL_EPS * scale else (0.0, 1.0)
    if d <= REL_EPS * scale:
        if abs(r1 - r2) <= REL_EPS * scale:
            return ("concentric_coincident", [], d, 0.0)
        return ("concentric", [], d, min(r1, r2) - max(r1, r2))
    if d > r1 + r2 + REL_EPS * scale:
        return ("separate", [], d, d - (r1 + r2))
    if abs(d - (r1 + r2)) <= REL_EPS * scale:
        a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
        return ("external_tangent", [(c1x + a * ux, c1y + a * uy)], d, 0.0)
    if d < abs(r1 - r2) - REL_EPS * scale:
        return ("inside", [], d, d - abs(r1 - r2))
    if abs(d - abs(r1 - r2)) <= REL_EPS * scale:
        a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
        return ("internal_tangent", [(c1x + a * ux, c1y + a * uy)], d, 0.0)
    a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, r1 * r1 - a * a))
    mx, my = c1x + a * ux, c1y + a * uy
    if h <= REL_EPS * scale:
        return ("intersect", [(mx, my)], d, d - (r1 + r2))
    return ("intersect", [(mx - h * uy, my + h * ux), (mx + h * uy, my - h * ux)], d, d - (r1 + r2))


def circumcircle(p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float]
                 ) -> tuple[float, float, float] | None:
    """三点定圆；共线返回 None——此时曲率为 0，要画的是一条直线。"""
    ax, ay = p1
    bx, by = p2
    cx, cy = p3
    d = 2.0 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    scale = max(1.0, abs(ax), abs(ay), abs(bx), abs(by), abs(cx), abs(cy)) ** 2
    if abs(d) <= REL_EPS * scale:
        return None
    a2, b2, c2 = ax * ax + ay * ay, bx * bx + by * by, cx * cx + cy * cy
    ux = (a2 * (by - cy) + b2 * (cy - ay) + c2 * (ay - by)) / d
    uy = (a2 * (bx - cx) + b2 * (cx - ax) + c2 * (ax - bx)) / d
    return (ux, uy, math.hypot(ax - ux, ay - uy))


def centers_from_chord_radius(p1: tuple[float, float], p2: tuple[float, float], radius: float
                              ) -> list[tuple[float, float]]:
    c = dist2(p1[0], p1[1], p2[0], p2[1])
    if c <= 0 or radius <= 0:
        return []
    if radius + REL_EPS * max(1.0, radius) < c / 2.0:
        return []
    h = math.sqrt(max(0.0, radius * radius - (c / 2.0) ** 2))
    mx, my = (p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0
    ux, uy = (p2[0] - p1[0]) / c, (p2[1] - p1[1]) / c
    if h <= REL_EPS * max(1.0, radius):
        return [(mx, my)]
    return [(mx - h * uy, my + h * ux), (mx + h * uy, my - h * ux)]


@dataclass(frozen=True, slots=True)
class Arc:
    center: tuple[float, float]
    radius: float
    sweep_rad: float      # 带符号：正=逆时针，与 cad.draw_arc 同向
    a0_rad: float
    a1_rad: float
    chord: float
    sagitta: float
    arc_length: float
    bulge: float

    @property
    def sweep_deg(self) -> float:
        return math.degrees(self.sweep_rad)

    @property
    def clockwise(self) -> bool:
        return self.sweep_rad < 0


def arc_from_bulge(ax: float, ay: float, bx: float, by: float, bulge: float) -> Arc | None:
    """凸度 → 弧。bulge = tan(θ/4)，正为逆时针——与 cad.draw_polyline 的 [x,y,bulge] 同形。"""
    if abs(bulge) < REL_EPS:
        return None
    theta = 4.0 * math.atan(bulge)
    c = dist2(ax, ay, bx, by)
    s = math.sin(abs(theta) / 2.0)
    if c <= 0 or s <= REL_EPS:
        return None
    radius = c / (2.0 * s)
    mx, my = (ax + bx) / 2.0, (ay + by) / 2.0
    ux, uy = (bx - ax) / c, (by - ay) / c
    side = 1.0 if theta > 0 else -1.0
    off = radius * math.cos(abs(theta) / 2.0)
    cx, cy = mx + side * (-uy) * off, my + side * ux * off
    a0 = math.atan2(ay - cy, ax - cx)
    return Arc((cx, cy), radius, theta, a0, a0 + theta, c,
               radius * (1.0 - math.cos(theta / 2.0)), radius * abs(theta), bulge)


def bulge_from_sweep(theta_rad: float) -> float:
    return math.tan(theta_rad / 4.0)


def sector_segment(radius: float, theta_rad: float) -> tuple[float, float, float]:
    """(扇形, 弓形, 三角形)：弓形 = 扇形 − 三角形，用 |θ|，θ>π 时自然给到优弧那一侧。"""
    a = abs(theta_rad)
    sector = 0.5 * radius * radius * a
    tri = 0.5 * radius * radius * math.sin(a)
    return sector, sector - tri, tri


def _build_arc(p1: tuple[float, float], p2: tuple[float, float], chord: float, radius: float,
               theta_abs: float, side: float) -> Arc | None:
    if radius <= MIN_RADIUS or not math.isfinite(radius) or theta_abs <= 0:
        return None
    (ax, ay), (bx, by) = p1, p2
    mx, my = (ax + bx) / 2.0, (ay + by) / 2.0
    ux, uy = (bx - ax) / chord, (by - ay) / chord
    off = radius * math.cos(theta_abs / 2.0)
    cx, cy = mx + side * (-uy) * off, my + side * ux * off
    theta = side * theta_abs
    a0 = math.atan2(ay - cy, ax - cx)
    return Arc((cx, cy), radius, theta, a0, a0 + theta, chord,
               radius * (1.0 - math.cos(theta_abs / 2.0)), radius * theta_abs,
               bulge_from_sweep(theta))


def arc_closure(p1: tuple[float, float], p2: tuple[float, float], which: str, value: float,
                clockwise: bool = False) -> tuple[list[Arc], str]:
    """端点 + 五者之一 → 弧的全套参数。歧义解全给；无解返回空列表加原因。"""
    ax, ay = p1
    bx, by = p2
    c = dist2(ax, ay, bx, by)
    if c <= 0:
        return ([], "两端点重合，弦长为 0，弧的方向无法确定")
    side = -1.0 if clockwise else 1.0

    if which == "bulge":
        b = float(value)
        if abs(b) < REL_EPS:
            return ([], "凸度 0 就是直线段：要弧就给一个非零 bulge")
        arc = arc_from_bulge(ax, ay, bx, by, b)
        return ([arc], "") if arc else ([], "这组端点与凸度解不出弧（凸度接近整圈）")

    if which == "sagitta":
        s0 = abs(float(value))
        if s0 <= 0:
            return ([], "矢高要大于 0：矢高 0 的弧就是直线")
        radius = (c * c + 4.0 * s0 * s0) / (8.0 * s0)
        half = math.asin(max(-1.0, min(1.0, c / (2.0 * radius))))
        theta = 2.0 * half if s0 <= radius else TAU - 2.0 * half
        arc = _build_arc(p1, p2, c, radius, theta, side)
        return ([arc], "") if arc else ([], "这组弦长与矢高解不出圆")

    if which == "radius":
        R = abs(float(value))
        half_min = c / 2.0
        if R + REL_EPS * max(1.0, R) < half_min:
            return ([], f"半径 {r(R)} 小于半弦长 {r(half_min)}：这根弦画不出来，半径至少 {r(half_min)}")
        minor = 2.0 * math.asin(max(-1.0, min(1.0, c / (2.0 * R))))
        out = [a for a in (_build_arc(p1, p2, c, R, minor, side),
                          _build_arc(p1, p2, c, R, TAU - minor, side)) if a]
        return (out, "")

    if which == "angle_deg":
        theta_abs = math.radians(abs(float(value)))
        if theta_abs <= 0:
            return ([], "圆心角要大于 0")
        if theta_abs >= TAU - REL_EPS:
            return ([], "圆心角到了整圈，两端点必须重合")
        s = math.sin(theta_abs / 2.0)
        if abs(s) <= REL_EPS:
            return ([], "这个圆心角解不出有限半径")
        arc = _build_arc(p1, p2, c, c / (2.0 * s), theta_abs, side)
        return ([arc], "") if arc else ([], "这组弦长与圆心角解不出圆")

    if which == "arc_length":
        L = abs(float(value))
        if L <= c + REL_EPS * max(1.0, L):
            return ([], f"弧长 {r(L)} 不大于弦长 {r(c)}：两点之间直线最短，弧长必须大于弦长")
        target = c / L
        lo, hi = 1e-9, 4.0 * math.pi
        if 2.0 * math.sin(hi / 2.0) / hi > target:
            return ([], "这根弧超过整圈，不在本工具范围内")
        for _ in range(200):
            mid = (lo + hi) / 2.0
            if 2.0 * math.sin(mid / 2.0) / mid > target:
                lo = mid
            else:
                hi = mid
        theta_abs = (lo + hi) / 2.0
        arc = _build_arc(p1, p2, c, L / theta_abs, theta_abs, side)
        return ([arc], "") if arc else ([], "弧长与弦长解不出圆")

    raise CalcError(f"不支持的弧参数 {which}", details={"field": which,
                                                        "allowed": ["bulge", "sagitta", "radius",
                                                                    "angle_deg", "arc_length"]})


def arc_point(arc: Arc, fraction: float) -> tuple[float, float]:
    cx, cy = arc.center
    a = arc.a0_rad + arc.sweep_rad * fraction
    return (cx + arc.radius * math.cos(a), cy + arc.radius * math.sin(a))


def arc_tangent_deg(arc: Arc, fraction: float) -> float:
    cx, cy = arc.center
    a = arc.a0_rad + arc.sweep_rad * fraction
    dirn = 1.0 if arc.sweep_rad >= 0 else -1.0
    return math_angle_deg(-math.sin(a) * dirn, math.cos(a) * dirn)


def arc_extents(arc: Arc) -> list[tuple[float, float]]:
    """弧的极值点：扫掠跨过四个轴向角处，真正的边界比弦的端点更远。"""
    cx, cy = arc.center
    out = []
    span = abs(arc.sweep_rad)
    start = arc.a0_rad
    step = 1.0 if arc.sweep_rad >= 0 else -1.0
    for k in range(4):
        target = k * math.pi / 2.0
        rel = ((target - start) * step) % TAU
        if rel <= span + REL_EPS:
            out.append((cx + arc.radius * math.cos(target), cy + arc.radius * math.sin(target)))
    return out


@dataclass(frozen=True, slots=True)
class PolyStat:
    n_seg: int
    n_arc: int
    length_straight: float
    length_arc: float
    signed_area: float
    centroid: tuple[float, float] | None
    bbox: tuple[float, float, float, float] | None
    orientation: str


def poly_metrics(points: Sequence[Sequence[float]], closed: bool) -> PolyStat:
    """折线度量：长度按弧精确算；面积/重心用「弦三角形 + 带符号扇形 − 圆心三角形」分解，
    所以带凸度的边不做弦近似，优弧与整圈也照常闭合。"""
    pts = [(float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0) for p in points]
    if len(pts) < 2:
        raise CalcError("折线至少两个点", details={"got": len(pts)})
    pairs = list(zip(pts, pts[1:])) + ([(pts[-1], pts[0])] if closed else [])
    total_s = total_a = area = sx = sy = 0.0
    n_arc = 0
    xs: list[float] = []
    ys: list[float] = []
    for (ax, ay, b), (bx, by, _nb) in pairs:
        xs += [ax, bx]
        ys += [ay, by]
        arc = arc_from_bulge(ax, ay, bx, by, b) if b else None
        if arc is None:
            total_s += dist2(ax, ay, bx, by)
            a_chord = 0.5 * _cross(0.0, 0.0, ax, ay, bx, by)
            area += a_chord
            sx += a_chord * (ax + bx) / 3.0
            sy += a_chord * (ay + by) / 3.0
            continue
        n_arc += 1
        total_a += arc.arc_length
        for ex, ey in arc_extents(arc):
            xs.append(ex)
            ys.append(ey)
        a_chord = 0.5 * _cross(0.0, 0.0, ax, ay, bx, by)
        area += a_chord
        sx += a_chord * (ax + bx) / 3.0
        sy += a_chord * (ay + by) / 3.0
        cx, cy = arc.center
        a_sector = 0.5 * arc.radius * arc.radius * arc.sweep_rad
        mid = arc.a0_rad + arc.sweep_rad / 2.0
        d_sector = (4.0 * arc.radius * math.sin(arc.sweep_rad / 2.0)) / (3.0 * arc.sweep_rad)
        gx, gy = cx + d_sector * math.cos(mid), cy + d_sector * math.sin(mid)
        area += a_sector
        sx += a_sector * gx
        sy += a_sector * gy
        a_tri = 0.5 * _cross(cx, cy, ax, ay, bx, by)
        area -= a_tri
        sx -= a_tri * (cx + ax + bx) / 3.0
        sy -= a_tri * (cy + ay + by) / 3.0
    if not closed:
        centroid, orientation = None, "open"
    elif abs(area) <= REL_EPS:
        centroid, orientation = None, "degenerate"
    else:
        centroid, orientation = (sx / area, sy / area), ("ccw" if area > 0 else "cw")
    bbox = (min(xs), min(ys), max(xs), max(ys)) if xs else None
    return PolyStat(len(pairs), n_arc, total_s, total_a, area, centroid, bbox, orientation)


def arc_flatten(points: Sequence[Sequence[float]], closed: bool,
                step_rad: float = ARC_FLATTEN_STEP) -> tuple[list[tuple[float, float]], float]:
    """带凸度的边按弦逼近（默认每段不超过 15°），返回点列与最大弦高误差。
    凡是要两两求交、绕数判定、自交检查的地方都先走这里——「弧怎么处理」只准有一处口径。"""
    pts = [(float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0) for p in points]
    pairs = list(zip(pts, pts[1:])) + ([(pts[-1], pts[0])] if closed else [])
    out: list[tuple[float, float]] = []
    max_dev = 0.0
    for (ax, ay, b), (bx, by, _nb) in pairs:
        out.append((ax, ay))
        arc = arc_from_bulge(ax, ay, bx, by, b) if b else None
        if arc is None:
            continue
        steps = max(2, int(math.ceil(abs(arc.sweep_rad) / step_rad)))
        max_dev = max(max_dev, abs(arc.radius * (1.0 - math.cos(arc.sweep_rad / (2.0 * steps)))))
        for k in range(1, steps):
            out.append(arc_point(arc, k / steps))
    out.append((pts[-1][0], pts[-1][1]) if not closed else out[0])
    return out, max_dev


def self_intersections(points: Sequence[tuple[float, float]], cap: int = 50
                       ) -> tuple[list[tuple[int, int]], bool]:
    """顶点级两两求交（弧须先按弦逼近过）；返回前 cap 对与被截标记。"""
    segs = list(zip(points, points[1:]))
    found: list[tuple[int, int]] = []
    truncated = False
    for i in range(len(segs)):
        (ax, ay), (bx, by) = segs[i]
        for j in range(i + 2, len(segs)):
            if i == 0 and j == len(segs) - 1:
                continue  # 闭合环首尾共点，不算自交
            (cx, cy), (dx, dy) = segs[j]
            hit = line_line(ax, ay, bx, by, cx, cy, dx, dy)
            if hit.relation != "intersect" or hit.t is None or hit.u is None:
                continue
            if 0.0 <= hit.t <= 1.0 and 0.0 <= hit.u <= 1.0:
                if len(found) >= cap:
                    truncated = True
                    break
                found.append((i, j))
        if truncated:
            break
    return found, truncated


def winding_number(ring: Sequence[tuple[float, float]], px: float, py: float) -> int:
    w = 0
    for (ax, ay), (bx, by) in zip(ring, ring[1:]):
        if ay <= py:
            if by > py and _cross(ax, ay, bx, by, px, py) > 0:
                w += 1
        elif by <= py and _cross(ax, ay, bx, by, px, py) < 0:
            w -= 1
    return w


def boundary_closest(ring: Sequence[tuple[float, float]], px: float, py: float
                     ) -> tuple[float, int, tuple[float, float]]:
    best = (float("inf"), 0, ring[0])
    for i, ((ax, ay), (bx, by)) in enumerate(zip(ring, ring[1:])):
        h = seg_hit(px, py, ax, ay, bx, by)
        if h.dist_segment < best[0]:
            best = (h.dist_segment, i, h.closest)
    return best


def normal_offset(px: float, py: float, tx: float, ty: float, offset: float
                  ) -> tuple[float, float]:
    """沿切向左手侧偏移（offset 为正=左）：边桩、沟边线、双线间距全用这一处。"""
    L = math.hypot(tx, ty)
    if L <= REL_EPS:
        raise CalcError("参考方向的长度为 0，无法求法向偏移", details={"field": "tangent"})
    return (px + (-ty / L) * offset, py + (tx / L) * offset)


def miter_offset(points: Sequence[Sequence[float]], offset: float, closed: bool,
                 miter_limit: float) -> tuple[list[list[float]], list[str], list[int], list[tuple[int, int]], bool]:
    """折线平行偏移：逐顶点把相邻两边的等距线求交（斜接）。
    弧边偏移成同心弧，所以凸度原样带走，结果可直接喂 cad.draw_polyline。"""
    pts = [(float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0) for p in points]
    if len(pts) < 2:
        raise CalcError("折线至少两个点", details={"got": len(pts)})
    verts = pts + ([pts[0]] if closed else [])
    count = len(verts) - 1
    edges: list[tuple[float, float, float, float]] = []  # (等距线上一点, 该边方向)
    for i in range(count):
        (ax, ay, b), (bx, by, _nb) = verts[i], verts[i + 1]
        if b:
            arc = arc_from_bulge(ax, ay, bx, by, b)
            if arc is not None:
                nx, ny = ax - arc.center[0], ay - arc.center[1]
                L = math.hypot(nx, ny)
                sgn = 1.0 if (arc.sweep_rad >= 0) == (offset >= 0) else -1.0
                edges.append((ax + offset * sgn * nx / L, ay + offset * sgn * ny / L, bx - ax, by - ay))
                continue
        L = dist2(ax, ay, bx, by)
        if L <= REL_EPS:
            raise CalcError("折线里有重合的相邻顶点，无法定方向", details={"index": i})
        edges.append((ax - (by - ay) / L * offset, ay + (bx - ax) / L * offset, bx - ax, by - ay))
    # 末点盖帽要把**最后一个顶点**沿末边法向移过去。早先这里直接取 edges[-1] 的前两位，
    # 可那是末边**起点**偏移后的位置：单段折线两点会重成一个点，L 形末点退回拐角处
    # （真机 T33 抓到 (7,0) 而非 (7,10)）。首点用 edges[0] 是对的——末边没有对称的"首"可借。
    lx, ly = verts[-2][0], verts[-2][1]
    ex, ey = verts[-1][0], verts[-1][1]
    last_arc = arc_from_bulge(lx, ly, ex, ey, verts[-2][2]) if verts[-2][2] else None
    if last_arc is not None:
        tnx, tny = ex - last_arc.center[0], ey - last_arc.center[1]
        tl = math.hypot(tnx, tny) or 1.0
        tsgn = 1.0 if (last_arc.sweep_rad >= 0) == (offset >= 0) else -1.0
        tail = (ex + offset * tsgn * tnx / tl, ey + offset * tsgn * tny / tl)
    else:
        tl = dist2(lx, ly, ex, ey) or 1.0
        tail = (ex - (ey - ly) / tl * offset, ey + (ex - lx) / tl * offset)

    out: list[list[float]] = []
    kinds: list[str] = []
    degen: list[int] = []
    for i in range(len(verts)):
        bulge = verts[i][2] if i < len(verts) else 0.0
        if i == 0 and not closed:
            out.append([edges[0][0], edges[0][1], bulge]); kinds.append("end"); continue
        if i == len(verts) - 1 and not closed:
            out.append([tail[0], tail[1], 0.0]); kinds.append("end"); continue
        prev = edges[(i - 1) % count]
        nxt = edges[i % count]
        q1 = verts[i][:2]
        # 斜接 = 相邻两条**等距线**的交点；拿原线与等距线求交会偏掉半个偏移量
        inter = line_line(prev[0], prev[1], prev[0] + prev[2], prev[1] + prev[3],
                          nxt[0], nxt[1], nxt[0] + nxt[2], nxt[1] + nxt[3])
        if inter.point is None:
            out.append([nxt[0], nxt[1], bulge]); kinds.append("parallel_edges"); degen.append(i); continue
        miter_len = dist2(q1[0], q1[1], inter.point[0], inter.point[1]) / max(abs(offset), REL_EPS)
        out.append([inter.point[0], inter.point[1], bulge])
        if miter_len > miter_limit:
            kinds.append("miter_over_limit")
            degen.append(i)
        else:
            kinds.append("miter")
    flat, _dev = arc_flatten([(o[0], o[1]) for o in out], closed)
    pairs, trunc = self_intersections(flat)
    return out, kinds, degen, pairs, trunc


def simplify(points: Sequence[Sequence[float]], tolerance: float, keep_endpoints: bool
             ) -> tuple[list[list[float]], list[int], list[str], float]:
    """去重复顶点、去过共线顶点；被删的每个都点名原因与偏离量。"""
    pts = [(float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0) for p in points]
    n = len(pts)
    if n < 3:
        return [[p[0], p[1], p[2]] for p in pts], [], [], 0.0
    removed: dict[int, str] = {}
    max_dev = 0.0
    last = n - 1
    for i in range(1, n):
        prev = i - 1
        while prev >= 0 and prev in removed:
            prev -= 1
        d = dist2(pts[i][0], pts[i][1], pts[prev][0], pts[prev][1])
        if d <= tolerance and not (keep_endpoints and i == last):
            removed[i] = f"duplicate(距离 {r(d)})"
            continue
        nxt = i + 1
        if nxt >= n or prev < 0:
            continue
        a, b = pts[prev], pts[nxt]
        L = dist2(a[0], a[1], b[0], b[1])
        if L <= REL_EPS:
            continue
        dev = abs(_cross(a[0], a[1], b[0], b[1], pts[i][0], pts[i][1])) / L
        if dev <= tolerance and not (keep_endpoints and i == last):
            removed[i] = f"collinear(偏离 {r(dev)})"
            max_dev = max(max_dev, dev)
    kept = [[p[0], p[1], p[2]] for i, p in enumerate(pts) if i not in removed]
    return kept, sorted(removed), [removed[i] for i in sorted(removed)], max_dev


def regular_polygon(sides: int, center: tuple[float, float], start_deg: float,
                    which: str, value: float) -> tuple[list[tuple[float, float]], dict[str, float]]:
    if sides < 3:
        raise CalcError("多边形边数至少 3", details={"field": "sides", "got": sides})
    R = float(value)
    if which == "inradius":
        R = R / math.cos(math.pi / sides)
    elif which == "side_length":
        R = R / (2.0 * math.sin(math.pi / sides))
    elif which != "circumradius":
        raise CalcError(f"不支持的正多边形给定量 {which}",
                        details={"field": "which", "allowed": ["circumradius", "inradius", "side_length"]})
    cx, cy = center
    step = TAU / sides
    verts = [(cx + R * math.cos(math.radians(start_deg) + k * step),
              cy + R * math.sin(math.radians(start_deg) + k * step)) for k in range(sides)]
    side = 2.0 * R * math.sin(math.pi / sides)
    derived = {"circumradius": R, "inradius": R * math.cos(math.pi / sides), "side_length": side,
               "interior_angle_deg": (sides - 2) * 180.0 / sides, "exterior_turn_deg": 360.0 / sides,
               "center_angle_deg": 360.0 / sides, "area": 0.5 * sides * R * R * math.sin(step),
               "perimeter": sides * side}
    return verts, derived


def rect_array(base: tuple[float, float], dx: float, dy: float, rows: int, cols: int,
               rotate_deg: float) -> list[tuple[float, float]]:
    if rows < 1 or cols < 1:
        raise CalcError("行数列数至少 1", details={"rows": rows, "cols": cols})
    ux, uy = math.cos(math.radians(rotate_deg)), math.sin(math.radians(rotate_deg))
    out = []
    for j in range(rows):
        for i in range(cols):
            ox, oy = dx * i, dy * j
            out.append((base[0] + ox * ux - oy * uy, base[1] + ox * uy + oy * ux))
    return out


def polar_array(center: tuple[float, float], count: int, radius: float, start_deg: float,
                end_deg: float | None) -> list[tuple[float, float]]:
    if count < 2:
        raise CalcError("环形阵列至少 2 个", details={"field": "count", "got": count})
    step = 360.0 / count if end_deg is None else (end_deg - start_deg) / (count - 1)
    cx, cy = center
    return [(cx + radius * math.cos(math.radians(start_deg + k * step)),
             cy + radius * math.sin(math.radians(start_deg + k * step))) for k in range(count)]


@dataclass(frozen=True, slots=True)
class Corner:
    corner: tuple[float, float]
    ray_a: tuple[float, float]
    ray_b: tuple[float, float]
    budget_a: float
    budget_b: float
    interior_deg: float


def corners_of(ax1: float, ay1: float, ax2: float, ay2: float,
               bx1: float, by1: float, bx2: float, by2: float) -> tuple[list[Corner], str]:
    """两条直线交出的四个角（各取两条线的一端为一侧），每个角带着沿两边还剩多少可用长度。"""
    hit = line_line(ax1, ay1, ax2, ay2, bx1, by1, bx2, by2)
    if hit.relation != "intersect" or hit.point is None:
        return ([], "两条线平行或重合，夹不出角来：圆角/倒角要先有一个交点")
    cx, cy = hit.point
    out: list[Corner] = []
    for end_a in ((ax2, ay2), (ax1, ay1)):
        for end_b in ((bx2, by2), (bx1, by1)):
            va, vb = (end_a[0] - cx, end_a[1] - cy), (end_b[0] - cx, end_b[1] - cy)
            la, lb = math.hypot(*va), math.hypot(*vb)
            if la <= REL_EPS or lb <= REL_EPS:
                continue
            ang = angle_between(va, vb)
            if ang <= 1e-9 or ang >= 179.999:
                continue
            out.append(Corner((cx, cy), (va[0] / la, va[1] / la), (vb[0] / lb, vb[1] / lb), la, lb, ang))
    if not out:
        return ([], "两条线在四个方向上都不成夹角（交点处退化）")
    return (out, "")


def fillet_solutions(corners: Sequence[Corner], radius: float) -> tuple[list[dict[str, object]], str]:
    """每个角试一次：t = R/tan(θ/2)，圆心在角平分线上 R/sin(θ/2)。装不下的解附最大可用半径。"""
    out: list[dict[str, object]] = []
    tight = 0.0
    for c in corners:
        half = math.radians(c.interior_deg / 2.0)
        t = radius / math.tan(half)
        d_center = radius / math.sin(half)
        bx, by = c.corner
        mx, my = c.ray_a[0] + c.ray_b[0], c.ray_a[1] + c.ray_b[1]
        L = math.hypot(mx, my)
        if L <= REL_EPS:
            continue
        center = (bx + mx / L * d_center, by + my / L * d_center)
        ta = (bx + c.ray_a[0] * t, by + c.ray_a[1] * t)
        tb = (bx + c.ray_b[0] * t, by + c.ray_b[1] * t)
        theta = math.pi - 2.0 * half
        turn = _cross(bx, by, ta[0], ta[1], tb[0], tb[1])
        sweep = theta if turn > 0 else -theta
        a0 = math.atan2(ta[1] - center[1], ta[0] - center[0])
        arc = Arc(center, radius, sweep, a0, a0 + sweep, dist2(ta[0], ta[1], tb[0], tb[1]),
                  radius * (1.0 - math.cos(sweep / 2.0)), radius * abs(sweep), bulge_from_sweep(sweep))
        limit = min(c.budget_a, c.budget_b) * math.tan(half)
        tight = max(tight, limit)
        fits = t <= c.budget_a + REL_EPS and t <= c.budget_b + REL_EPS
        out.append({"corner": c.corner, "interior_deg": c.interior_deg, "center": center,
                    "tangent_a": ta, "tangent_b": tb, "tangent_distance": t, "arc": arc,
                    "trim_a": ta, "trim_b": tb, "max_radius": limit, "fits": fits})
    good = [o for o in out if o["fits"]]
    if good:
        return (good, "")
    return ([], f"半径 {r(radius)} 在这几个角上都装不下：切点会跑出线段端点，最大可用约 {r(tight)}")


def chamfer_solutions(corners: Sequence[Corner], d_a: float, d_b: float
                      ) -> tuple[list[dict[str, object]], str]:
    out = []
    for c in corners:
        pa = (c.corner[0] + c.ray_a[0] * d_a, c.corner[1] + c.ray_a[1] * d_a)
        pb = (c.corner[0] + c.ray_b[0] * d_b, c.corner[1] + c.ray_b[1] * d_b)
        fits = d_a <= c.budget_a + REL_EPS and d_b <= c.budget_b + REL_EPS
        out.append({"corner": c.corner, "interior_deg": c.interior_deg, "point_a": pa, "point_b": pb,
                    "line_length": dist2(pa[0], pa[1], pb[0], pb[1]),
                    "budget_a": c.budget_a, "budget_b": c.budget_b, "fits": fits})
    good = [o for o in out if o["fits"]]
    return (good, "" if good else "倒角距离超出了两边各自还剩的长度")


def chamfer_other_distance(interior_deg: float, d_a: float, angle_deg: float) -> float:
    """已知一边倒角距离与该边上的倒角角 → 另一边距离（正弦定理）。"""
    theta, phi = math.radians(interior_deg), math.radians(angle_deg)
    denom = math.sin(theta + phi)
    if abs(denom) <= REL_EPS:
        raise CalcError("这个倒角角与转角之和成了平角，解不出另一边的距离",
                        details={"interior_deg": interior_deg, "angle_deg": angle_deg})
    return d_a * math.sin(phi) / denom


def tangent_from_point(px: float, py: float, cx: float, cy: float, radius: float
                       ) -> tuple[str, list[tuple[float, float]], float, list[float], float]:
    """(情形, 切点, 切线长, 各切点半径角, 两切点弦长)。情形里 inside/center 就是无解，附判据数字。"""
    d = dist2(px, py, cx, cy)
    scale = max(1.0, d, radius)
    if d <= REL_EPS * scale:
        return ("center", [], 0.0, [], 0.0)
    if abs(d - radius) <= REL_EPS * scale:
        return ("on", [(px, py)], 0.0, [math_angle_deg(px - cx, py - cy)], 0.0)
    if d < radius:
        return ("inside", [], 0.0, [], 0.0)
    length = math.sqrt(max(0.0, d * d - radius * radius))
    base = math.atan2(py - cy, px - cx)
    beta = math.acos(max(-1.0, min(1.0, radius / d)))
    pts = [(cx + radius * math.cos(base + s * beta), cy + radius * math.sin(base + s * beta))
           for s in (1.0, -1.0)]
    angs = [math_angle_deg(p[0] - cx, p[1] - cy) for p in pts]
    return ("outside", pts, length, angs, dist2(pts[0][0], pts[0][1], pts[1][0], pts[1][1]))


def tangents_between_circles(c1x: float, c1y: float, r1: float, c2x: float, c2y: float, r2: float
                             ) -> tuple[list[dict[str, object]], list[dict[str, object]], list[str]]:
    """两圆公切线：外公切与内公切各 0/2 条，给不出的那一类附原因（不许静默少给）。"""
    d = dist2(c1x, c1y, c2x, c2y)
    ext: list[dict[str, object]] = []
    intl: list[dict[str, object]] = []
    notes: list[str] = []
    if d <= REL_EPS * max(1.0, r1, r2):
        return ([], [], ["两圆同心：没有公切线"])
    base = math.atan2(c2y - c1y, c2x - c1x)
    diff = r1 - r2
    if d + REL_EPS * max(1.0, d) >= abs(diff):
        v = math.acos(max(-1.0, min(1.0, diff / d)))
        for s in (1.0, -1.0):
            a = base + s * v
            u = (math.cos(a), math.sin(a))
            ext.append({"contact_a": (c1x + r1 * u[0], c1y + r1 * u[1]),
                        "contact_b": (c2x + r2 * u[0], c2y + r2 * u[1]),
                        "length": math.sqrt(max(0.0, d * d - diff * diff)),
                        "angle_deg": math_angle_deg(u[0], u[1])})
        if abs(d - abs(diff)) <= REL_EPS * max(1.0, d):
            notes.append("内含相切：两条外公切重合成一条")
    else:
        notes.append(f"内含：圆心距 {r(d)} < 半径差 {r(abs(diff))}，没有外公切线")
    total = r1 + r2
    if d > total + REL_EPS * max(1.0, d):
        v = math.acos(max(-1.0, min(1.0, total / d)))
        for s in (1.0, -1.0):
            a = base + s * v
            u = (math.cos(a), math.sin(a))
            intl.append({"contact_a": (c1x + r1 * u[0], c1y + r1 * u[1]),
                         "contact_b": (c2x - r2 * u[0], c2y - r2 * u[1]),
                         "length": math.sqrt(max(0.0, d * d - total * total)),
                         "angle_deg": math_angle_deg(u[0], u[1])})
    elif abs(d - total) <= REL_EPS * max(1.0, d):
        notes.append("外切：两条内公切线重合成一条，过切点")
    else:
        notes.append(f"相交或内含：圆心距 {r(d)} ≤ 半径和 {r(total)}，没有内公切线")
    return (ext, intl, notes)


def transform_points(points: Sequence[Sequence[float]], *, mirror: str | None = None,
                     mirror_axis_deg: float | None = None,
                     mirror_point: tuple[float, float] = (0.0, 0.0),
                     rotate_deg: float | None = None, about: tuple[float, float] = (0.0, 0.0),
                     sx: float = 1.0, sy: float = 1.0, dx: float = 0.0, dy: float = 0.0
                     ) -> list[list[float]]:
    """固定顺序：镜像 → 旋转 → 缩放 → 平移（与块参照的 position/rotation/scale 一致）。
    镜像会把凸度反向，所以带弧的折线镜像后 bulge 取负——这条只在 transform_points 一处判。"""
    out = []
    for p in points:
        x, y = float(p[0]), float(p[1])
        b = float(p[2]) if len(p) > 2 else 0.0
        if mirror:
            mx, my = mirror_point
            if mirror == "x":
                x, b = 2 * mx - x, -b
            elif mirror == "y":
                y, b = 2 * my - y, -b
            elif mirror == "both":
                x, y, b = 2 * mx - x, 2 * my - y, -b
            elif mirror == "axis":
                if mirror_axis_deg is None:
                    raise CalcError("mirror=axis 必须同时给 mirror_axis_deg",
                                    details={"field": "mirror_axis_deg"})
                a = 2.0 * math.radians(mirror_axis_deg)
                ux, uy = math.cos(a), math.sin(a)
                vx, vy = x - mx, y - my
                along = ux * vx + uy * vy
                across = ux * vy - uy * vx
                x, y = mx + along * ux - across * uy, my + along * uy + across * ux
                b = -b
            else:
                raise CalcError("mirror 只认 x、y、both 或 axis",
                                details={"field": "mirror", "got": mirror,
                                         "allowed": ["x", "y", "both", "axis"]})
        if rotate_deg:
            a = math.radians(rotate_deg)
            vx, vy = x - about[0], y - about[1]
            x = about[0] + vx * math.cos(a) - vy * math.sin(a)
            y = about[1] + vx * math.sin(a) + vy * math.cos(a)
        if sx != 1.0 or sy != 1.0:
            x = about[0] + (x - about[0]) * sx
            y = about[1] + (y - about[1]) * sy
        out.append([x + dx, y + dy, b])
    return out


def fit_line(points: Sequence[tuple[float, float]]) -> dict[str, object]:
    """最小二乘直线：自变量取方差大的一轴（竖线不会算出无穷斜率），残差用垂距。"""
    n = len(points)
    if n < 2:
        raise CalcError("拟合至少两个点", details={"got": n})
    mx = sum(p[0] for p in points) / n
    my = sum(p[1] for p in points) / n
    sxx = sum((p[0] - mx) ** 2 for p in points)
    syy = sum((p[1] - my) ** 2 for p in points)
    sxy = sum((p[0] - mx) * (p[1] - my) for p in points)
    if sxx < syy:
        k = sxy / syy if syy > REL_EPS else 0.0
        b = mx - k * my
        res = [abs(k * p[1] - p[0] + b) / math.hypot(1.0, k) for p in points]
        # x_of_y 时直线方向是 (k, 1)——写成 (1, k) 会把方向角算成余角
        return {"orientation": "x_of_y", "slope": k, "intercept": b, "point_on_line": (b, my),
                "angle_deg": math_angle_deg(k, 1.0), "rms": _rms(res), "residuals": res,
                "worst_index": _worst(res, n), "n": n}
    k = sxy / sxx if sxx > REL_EPS else 0.0
    b = my - k * mx
    res = [abs(k * p[0] - p[1] + b) / math.hypot(1.0, k) for p in points]
    return {"orientation": "y_of_x", "slope": k, "intercept": b, "point_on_line": (mx, my),
            "angle_deg": math_angle_deg(1.0, k), "rms": _rms(res), "residuals": res,
            "worst_index": _worst(res, n), "n": n}


def _rms(res: Sequence[float]) -> float:
    return math.sqrt(sum(v * v for v in res) / len(res)) if res else 0.0


def _worst(res: Sequence[float], n: int) -> int:
    return max(range(n), key=lambda i: res[i]) if res else 0


def fit_circle(points: Sequence[tuple[float, float]]) -> dict[str, object]:
    """代数圆拟合（Kasa）：解 3×3 正规方程。这不是迭代加权最小二乘，method 要如实写明。"""
    n = len(points)
    if n < 3:
        raise CalcError("拟合圆至少三个点", details={"got": n})
    Sx = Sy = Sxx = Syy = Sxy = 0.0
    Sxxx = Syyy = Sxxy = Sxyy = 0.0
    Sz = Sxz = Syz = 0.0
    for (x, y) in points:
        z = x * x + y * y
        Sx += x; Sy += y; Sxx += x * x; Syy += y * y; Sxy += x * y
        Sxxx += x * x * x; Syyy += y * y * y; Sxxy += x * x * y; Sxyy += x * y * y
        Sz += z; Sxz += x * z; Syz += y * z
    A = [[Sxx, Sxy, Sx], [Sxy, Syy, Sy], [Sx, Sy, float(n)]]
    b = [-Sxz, -Syz, -Sz]
    a_, b_, c_ = solve_linear(A, b)
    cx, cy = -a_ / 2.0, -b_ / 2.0
    rad2 = cx * cx + cy * cy - c_
    if rad2 <= 0:
        raise CalcError("这些点解不出圆（拟合半径为虚数）", details={"n": n})
    radius = math.sqrt(rad2)
    res = [abs(dist2(x, y, cx, cy) - radius) for (x, y) in points]
    return {"center": (cx, cy), "radius": radius, "rms": _rms(res), "residuals": res,
            "worst_index": _worst(res, n), "n": n, "method": "algebraic_Kasa"}


def solve_linear(A: Sequence[Sequence[float]], b: Sequence[float]) -> list[float]:
    """高斯消元（部分主元）。只服务拟合与仿射求解，不引外部线性代数库。"""
    n = len(b)
    M = [list(row) + [b[i]] for i, row in enumerate(A)]
    for k in range(n):
        piv = max(range(k, n), key=lambda i: abs(M[i][k]))
        if abs(M[piv][k]) <= REL_EPS:
            raise CalcError("系数矩阵奇异，解不出唯一解：点可能共线或重合", details={"row": k})
        M[k], M[piv] = M[piv], M[k]
        pv = M[k][k]
        for j in range(k + 1, n):
            f = M[j][k] / pv
            for c in range(k, n + 1):
                M[j][c] -= f * M[k][c]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (M[i][n] - sum(M[i][j] * x[j] for j in range(i + 1, n))) / M[i][i]
    return x


# --------------------------------------------------------------------------- 坐标正反算


def coord_forward(x: float, y: float, distance: float, angle_rad: float, north_cw: bool
                  ) -> tuple[float, float]:
    """正算：从 (x,y) 沿一个方向走 distance。north_cw=True 走测量方位角（+Y 为北、顺时针），
    False 走数学角（+X 为 0、逆时针）。两种口径差一次换轴，调用方必须自己选并回显。"""
    if north_cw:
        return (x + distance * math.sin(angle_rad), y + distance * math.cos(angle_rad))
    return (x + distance * math.cos(angle_rad), y + distance * math.sin(angle_rad))


def coord_inverse(ax: float, ay: float, bx: float, by: float, az: float | None = None,
                  bz: float | None = None) -> dict[str, object]:
    """反算：两点求平距、斜距、增量、两种角与度分秒。"""
    dx, dy = bx - ax, by - ay
    dz = 0.0 if (az is None or bz is None) else float(bz) - float(az)
    flat = math.hypot(dx, dy)
    return {"dx": dx, "dy": dy, "dz": dz, "length_2d": flat,
            "length_3d": math.sqrt(flat * flat + dz * dz),
            "angle_deg": math_angle_deg(dx, dy), "azimuth_deg": azimuth_deg(dx, dy),
            "angle_rad": math.radians(math_angle_deg(dx, dy)),
            "dms": dms_text(math_angle_deg(dx, dy))}


# ------------------------------------------------------------------ 折线链与里程投影


@dataclass(slots=True)
class ChainLink:
    kind: str
    length: float
    station0: float
    line: tuple[float, float, float, float] | None
    arc: Arc | None


class Chain:
    """带凸度的折线链：桩号沿弧精确累计，投影与定点都走同一条链。"""

    def __init__(self, points: Sequence[Sequence[float]], closed: bool, start_station: float = 0.0):
        pts = [(float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0) for p in points]
        if len(pts) < 2:
            raise CalcError("折线至少两个点", details={"got": len(pts)})
        pairs = list(zip(pts, pts[1:])) + ([(pts[-1], pts[0])] if closed else [])
        self.links: list[ChainLink] = []
        cum = float(start_station)
        for (ax, ay, b), (bx, by, _nb) in pairs:
            arc = arc_from_bulge(ax, ay, bx, by, b) if b else None
            length = arc.arc_length if arc else dist2(ax, ay, bx, by)
            self.links.append(ChainLink("arc" if arc else "line", length, cum,
                                        None if arc else (ax, ay, bx, by), arc))
            cum += length
        self.start_station = float(start_station)
        self.total_length = cum - float(start_station)
        self.closed = closed

    def link_at(self, station: float) -> ChainLink | None:
        for link in self.links:
            if link.station0 - REL_EPS <= station <= link.station0 + link.length + REL_EPS:
                return link
        return None

    def point_at(self, station: float) -> dict[str, object]:
        link = self.link_at(station)
        if link is None:
            first, last = self.links[0].station0, self.links[-1].station0 + self.links[-1].length
            return {"in_range": False, "range": (first, last), "overshoot": station - last
                    if station > last else station - first}
        frac = 0.0 if link.length <= REL_EPS else (station - link.station0) / link.length
        if link.kind == "arc" and link.arc is not None:
            p = arc_point(link.arc, frac)
            tang = arc_tangent_deg(link.arc, frac)
        else:
            ax, ay, bx, by = link.line
            p = (ax + (bx - ax) * frac, ay + (by - ay) * frac)
            tang = math_angle_deg(bx - ax, by - ay)
        rad = math.radians(tang)
        return {"in_range": True, "point": p, "tangent_deg": tang,
                "tangent": (math.cos(rad), math.sin(rad)), "segment_index": self.links.index(link),
                "radius": link.arc.radius if link.arc else None}

    def station_of(self, px: float, py: float) -> dict[str, object]:
        best: dict[str, object] | None = None
        for idx, link in enumerate(self.links):
            cand: dict[str, object] | None = None
            if link.kind == "arc" and link.arc is not None:
                arc = link.arc
                cx, cy = arc.center
                ang = math.atan2(py - cy, px - cx)
                step = 1.0 if arc.sweep_rad >= 0 else -1.0
                rel = ((ang - arc.a0_rad) * step) % TAU
                if rel <= abs(arc.sweep_rad) + REL_EPS:
                    foot = (cx + arc.radius * math.cos(ang), cy + arc.radius * math.sin(ang))
                    cand = {"distance": dist2(px, py, foot[0], foot[1]),
                            "station": link.station0 + arc.radius * rel, "foot": foot,
                            "segment_index": idx}
            else:
                ax, ay, bx, by = link.line
                h = seg_hit(px, py, ax, ay, bx, by)
                if h.within:
                    cand = {"distance": h.dist_segment, "station": link.station0
                            + h.t * link.length, "foot": h.closest, "segment_index": idx}
            if cand is None:
                for s, p in ((link.station0, (link.line[0], link.line[1]) if link.line
                              else arc_point(link.arc, 0.0)),
                             (link.station0 + link.length, (link.line[2], link.line[3]) if link.line
                              else arc_point(link.arc, 1.0))):
                    d = dist2(px, py, p[0], p[1])
                    if best is None or d < best["distance"]:
                        best = {"distance": d, "station": s, "foot": p, "segment_index": idx,
                                "endpoint": True}
                continue
            if best is None or cand["distance"] < best["distance"]:
                best = dict(cand)
        info = self.point_at(best["station"])
        tangent = info.get("tangent") if isinstance(info, dict) else None
        foot = best["foot"]
        # 偏距以左手为正：把前进向量逆时针转 90° 当法向，再与 (点 − 垂足) 点乘
        offset = 0.0 if not tangent else (-tangent[1] * (px - foot[0]) + tangent[0] * (py - foot[1]))
        best["tangent_deg"] = info.get("tangent_deg")
        best["offset"] = offset
        best["side"] = "left" if offset > REL_EPS else ("right" if offset < -REL_EPS else "on")
        best["radius"] = info.get("radius")
        best["projected_point"] = best.pop("foot")
        return best


# --------------------------------------------------------------------- 截面几何特性


def polygon_moments(ring: Sequence[tuple[float, float]]) -> dict[str, float]:
    """关于原点的面积/一次矩/二次矩（弦多边形，标准平行轴前的那一份）。"""
    A = Sx = Sy = Ix = Iy = Ixy = 0.0
    for (ax, ay), (bx, by) in zip(ring, ring[1:]):
        cr = ax * by - bx * ay
        A += cr
        Sx += (ax + bx) * cr
        Sy += (ay + by) * cr
        Ix += (ay * ay + ay * by + by * by) * cr
        Iy += (ax * ax + ax * bx + bx * bx) * cr
        Ixy += (2 * ax * ay + ax * by + bx * ay + 2 * bx * by) * cr
    A *= 0.5
    return {"area": A, "Qx": Sy / 6.0, "Qy": Sx / 6.0,
            "Ix0": Ix / 12.0, "Iy0": Iy / 12.0, "Ixy0": Ixy / 24.0}


def section_props(ring: Sequence[Sequence[float]], axis: str,
                  origin: tuple[float, float] | None) -> dict[str, object]:
    """截面特性：面积、形心、形心轴惯性矩、主惯性矩与主轴角、四个抵抗矩、回转半径。
    带凸度的边先按弦逼近（误差随 `flattened.max_deviation` 回显），所以圆角截面也是可算的。"""
    pts = [(float(p[0]), float(p[1])) for p in ring]
    if len(pts) < 3:
        raise CalcError("截面轮廓至少三个点", details={"got": len(pts)})
    if pts[0] != pts[-1]:
        pts = pts + [pts[0]]
    flat, dev = arc_flatten([(p[0], p[1], 0.0) for p in pts], True)
    m = polygon_moments(flat)
    a_signed = m["area"]
    if abs(a_signed) <= REL_EPS:
        raise CalcError("这个轮廓面积为 0：自交或全部共线，形心与惯性矩都没有定义")
    cx = m["Qy"] / a_signed
    cy = m["Qx"] / a_signed
    Ixc = m["Ix0"] - a_signed * cy * cy
    Iyc = m["Iy0"] - a_signed * cx * cx
    Ixyc = m["Ixy0"] - a_signed * cx * cy
    area = abs(a_signed)
    avg = (Ixc + Iyc) / 2.0
    dif = math.hypot((Ixc - Iyc) / 2.0, Ixyc)
    principal_deg = math.degrees(0.5 * math.atan2(2.0 * Ixyc, Ixc - Iyc))
    ys = [p[1] for p in flat]
    xs = [p[0] for p in flat]
    if axis == "centroid":
        ref = (cx, cy)
    elif axis == "bbox_bottom":
        ref = (cx, min(ys))
    elif axis == "bbox_top":
        ref = (cx, max(ys))
    elif axis == "origin":
        ref = origin if origin else (0.0, 0.0)
    else:
        raise CalcError("axis 只认 centroid、bbox_bottom、bbox_top 或 origin",
                        details={"field": "axis", "got": axis})
    I_ref_x = Ixc + area * (cy - ref[1]) ** 2
    I_ref_y = Iyc + area * (cx - ref[0]) ** 2
    return {"area": area, "centroid": (cx, cy),
            "Ix_centroid": Ixc, "Iy_centroid": Iyc, "Ixy_centroid": Ixyc,
            "I1": avg + dif, "I2": avg - dif, "principal_angle_deg": principal_deg,
            "Ix_about_axis": I_ref_x, "Iy_about_axis": I_ref_y, "axis_applied": axis,
            "neutral_axis": ref,
            "section_modulus": {"top": section_modulus(Ixc, max(ys) - cy),
                                "bottom": section_modulus(Ixc, cy - min(ys)),
                                "right": section_modulus(Iyc, max(xs) - cx),
                                "left": section_modulus(Iyc, cx - min(xs))},
            "radius_of_gyration": {"x": math.sqrt(abs(Ixc) / area),
                                   "y": math.sqrt(abs(Iyc) / area)},
            "extremes": {"y_max": max(ys), "y_min": min(ys), "x_max": max(xs), "x_min": min(xs)},
            "flattened": {"max_deviation": dev, "vertices": len(flat)},
            "method": "chord_polygon_parallel_axis"}


def section_modulus(I: float, c: float) -> float:
    """抵抗矩 = 惯性矩 / 到最外纤维的距离；距离为 0 时给 0，不给无穷大。"""
    return abs(I) / c if c > REL_EPS else 0.0


# ------------------------------------------------------------------- 单位、比例与修约

INSUNITS = {
    0: ("unitless", 1.0), 1: ("inch", 0.0254), 2: ("foot", 0.3048), 3: ("mile", 1609.344),
    4: ("millimeter", 0.001), 5: ("centimeter", 0.01), 6: ("meter", 1.0), 7: ("kilometer", 1000.0),
    8: ("microinch", 2.54e-8), 9: ("mil", 2.54e-5), 10: ("yard", 0.9144),
    11: ("angstrom", 1e-10), 12: ("nanometer", 1e-9), 13: ("micron", 1e-6),
    14: ("decimeter", 0.1), 15: ("decameter", 10.0), 16: ("hectometer", 100.0),
    17: ("gigameter", 1e9), 18: ("astronomical_unit", 1.495978707e11),
    19: ("light_year", 9.4607304725808e15), 20: ("parsec", 3.0856775814913673e16),
}
UNIT_ALIASES = {
    "mm": 4, "millimeter": 4, "millimeters": 4, "厘米": 5, "cm": 5, "centimeter": 5,
    "m": 6, "meter": 6, "meters": 6, "米": 6, "km": 7, "kilometer": 7, "公里": 7,
    "in": 1, "inch": 1, "inches": 1, "英尺": 2, "ft": 2, "foot": 2, "feet": 2,
    "mi": 3, "mile": 3, "英里": 3, "um": 13, "micron": 13, "微米": 13, "nm": 12,
    "dm": 14, "decimeter": 14, "dam": 15, "hm": 16, "yd": 10, "yard": 10, "mil": 9,
    "unitless": 0, "none": 0,
}


def unit_resolution(unit: object) -> tuple[int, str, float]:
    """单位名或 INSUNITS code → (code, 全名, 每单位对米)。"""
    known_names = {name.replace("_", "").lower() for name, _f in INSUNITS.values()}
    if isinstance(unit, str):
        key = unit.strip().lower()
        if key in UNIT_ALIASES:
            code = UNIT_ALIASES[key]
        elif key.replace("_", "") in known_names:
            code = next(c for c, (n, _f) in INSUNITS.items() if n.replace("_", "").lower() == key.replace("_", ""))
        else:
            raise CalcError(f"不认得这个单位名 {unit}",
                            details={"field": "unit", "known_names": sorted(UNIT_ALIASES)})
    elif isinstance(unit, bool) or not isinstance(unit, (int, float)):
        raise CalcError("单位要写成名字或 INSUNITS 代号（整数）", details={"field": "unit",
                                                                          "got": str(unit)[:40]})
    else:
        code = int(unit)
    if code not in INSUNITS:
        raise CalcError(f"不认得这个 INSUNITS 代号 {code}",
                        details={"field": "unit", "known_codes": sorted(INSUNITS)})
    name, factor = INSUNITS[code]
    return (code, name, factor)


def parse_scale(scale: object) -> tuple[float, str]:
    """比例尺：接受 1:500 / 1/500 / 0.002 / [1,500]。因子 = 图上 1 单位对实地多少同单位。"""
    if isinstance(scale, (int, float)) and not isinstance(scale, bool):
        f = float(scale)
        if f <= 0:
            raise CalcError("比例因子要大于 0", details={"got": f})
        return (f, str(scale))
    if isinstance(scale, (list, tuple)) and len(scale) == 2:
        a, b = float(scale[0]), float(scale[1])
        if b == 0:
            raise CalcError("比例尺的后项不能为 0", details={"got": list(scale)})
        return (a / b, f"{scale[0]}:{scale[1]}")
    text = str(scale or "").strip().replace("：", ":").replace("/", ":")
    if ":" in text:
        p1, p2 = text.split(":", 1)
        a, b = float(p1), float(p2)
        if b == 0:
            raise CalcError("比例尺的后项不能为 0", details={"got": text})
        return (a / b, f"{p1}:{p2}")
    f = float(text)
    if f <= 0:
        raise CalcError("比例尺要写成正数或 1:N 这种形式", details={"got": text})
    return (f, text)


def round_to(value: float, digits: int, mode: str) -> float:
    """修约口径：half_up 是日常「四舍五入」，half_even 是 Python round 的银行家舍入。
    两者对 2.5 给出 3 与 2，所以必须让调用方挑并回显生效的那一个。"""
    x = float(value)
    m = 10.0 ** int(digits)
    if mode == "half_up":
        sgn = -1.0 if x < 0 else 1.0
        return sgn * math.floor(abs(x) * m + 0.5) / m
    if mode in ("half_even", "banker"):
        return round(x, int(digits))
    if mode == "truncate":
        return math.trunc(x * m) / m
    raise CalcError("修约口径只认 half_up、half_even 或 truncate",
                    details={"field": "rounding_mode", "got": mode})


def unit_convert(value: float, src: object, dst: object, kind: str, scale: object,
                 direction: str, digits: int, rounding_mode: str) -> dict[str, object]:
    if kind not in ("length", "area", "volume"):
        raise CalcError("kind 只认 length、area、volume", details={"field": "kind", "got": kind})
    power = {"length": 1, "area": 2, "volume": 3}[kind]
    cs, ns, fs = unit_resolution(src)
    cd, nd, fd = unit_resolution(dst)
    factor = (fs / fd) ** power
    applied_scale, scale_text = (1.0, "")
    out = float(value) * factor
    if scale is not None:
        applied_scale, scale_text = parse_scale(scale)
        if direction == "drawing_to_real":
            # 1:500 的因子是 1/500：图上量出来的要**除以**它才是实地距离（等于乘 500）
            out /= applied_scale
        elif direction == "real_to_drawing":
            out *= applied_scale
        else:
            raise CalcError("给了 scale 就要说明方向：drawing_to_real 或 real_to_drawing",
                            details={"field": "direction", "got": direction})
    return {"result": round_to(out, digits, rounding_mode), "factor": factor,
            "from": {"code": cs, "name": ns}, "to": {"code": cd, "name": nd}, "kind": kind,
            "power": power, "scale": applied_scale, "scale_text": scale_text,
            "direction": direction, "rounding_mode": rounding_mode}


# ----------------------------------------------------------- 两套坐标系之间的换算参数


def similarity_fit(from_pts: Sequence[tuple[float, float]], to_pts: Sequence[tuple[float, float]],
                   params: str) -> dict[str, object]:
    """求「把 from 搬到 to」的换算参数。similarity4 = 平移+旋转+尺度（测量四参数），
    rigid3 尺度固定为 1，affine6 放开各向异性与轴斜（含五参数的情形）。"""
    n = len(from_pts)
    if n != len(to_pts):
        raise CalcError("from_points 与 to_points 要一一对应，条数不同",
                        details={"from": n, "to": len(to_pts), "field": "from_points,to_points"})
    if n < 2:
        raise CalcError("换算参数至少两对控制点（三对以上才有残差可判）", details={"got": n})
    if params == "affine6":
        Am = [[0.0] * 3 for _ in range(3)]
        bx = [0.0] * 3
        by = [0.0] * 3
        for (x, y), (u, v) in zip(from_pts, to_pts):
            row = [x, y, 1.0]
            for i in range(3):
                for j in range(3):
                    Am[i][j] += row[i] * row[j]
                bx[i] += row[i] * u
                by[i] += row[i] * v
        sol_x = solve_linear(Am, bx)
        sol_y = solve_linear(Am, by)
        a, b, tx = sol_x
        c, d, ty = sol_y
        rot = math.degrees(math.atan2(c, d)) if math.hypot(c, d) > REL_EPS else 0.0
        sx = math.hypot(a, b)
        sy = math.hypot(c, d)
        apply = lambda p: (a * p[0] + b * p[1] + tx, c * p[0] + d * p[1] + ty)
        derived = {"form": "affine6", "a": a, "b": b, "c": c, "d": d,
                   "dx": tx, "dy": ty, "rotate_deg": rot, "sx": sx, "sy": sy}
    else:
        mx = sum(p[0] for p in from_pts) / n
        my = sum(p[1] for p in from_pts) / n
        nx = sum(p[0] for p in to_pts) / n
        ny = sum(p[1] for p in to_pts) / n
        dot = sum((p[0] - mx) * (q[0] - nx) + (p[1] - my) * (q[1] - ny) for p, q in zip(from_pts, to_pts))
        crs = sum((p[0] - mx) * (q[1] - ny) - (p[1] - my) * (q[0] - nx) for p, q in zip(from_pts, to_pts))
        ssum = sum((p[0] - mx) ** 2 + (p[1] - my) ** 2 for p in from_pts)
        tsum = sum((q[0] - nx) ** 2 + (q[1] - ny) ** 2 for q in to_pts)
        if abs(crs) <= REL_EPS and abs(dot) <= REL_EPS:
            raise CalcError("控制点全重合或解不出方向：至少要有两个不重合的公共点",
                            details={"n": n, "spread": ssum})
        rot = math.degrees(math.atan2(crs, dot))
        scale = 1.0 if params == "rigid3" else (math.sqrt(tsum / ssum) if ssum > REL_EPS else 1.0)
        rad = math.radians(rot)
        ca, sa = math.cos(rad), math.sin(rad)
        tx = nx - scale * (ca * mx - sa * my)
        ty = ny - scale * (sa * mx + ca * my)
        apply = lambda p: (scale * (ca * p[0] - sa * p[1]) + tx, scale * (sa * p[0] + ca * p[1]) + ty)
        derived = {"form": params, "dx": tx, "dy": ty, "rotate_deg": rot, "scale": scale}
    res = [dist2(*apply(p), *q) for p, q in zip(from_pts, to_pts)]
    return {"params": derived, "residuals": res, "rms": _rms(res), "max_residual": max(res),
            "n_used": n, "method": {"rigid3": "least_squares_rigid3",
                                    "similarity4": "least_squares_similarity4",
                                    "affine6": "least_squares_affine6"}[params],
            "usable_with": "calc.transform_points"}


# --------------------------------------------------------------------- 放样交会求点


def setout_point(a: tuple[float, float], b: tuple[float, float], kind: str,
                 obs: dict[str, float]) -> tuple[list[dict[str, object]], str]:
    """两类控制求待定点：距离-距离 / 距离-方位 / 方位-方位 / 角-角（前方交会，从基线起算）。"""
    ab = coord_inverse(a[0], a[1], b[0], b[1])
    az_ab = float(ab["azimuth_deg"])
    az_ba = norm_deg(az_ab + 180.0)
    if kind == "dist_dist":
        rel, pts, d, gap = circle_circle(a[0], a[1], obs["dist_a"], b[0], b[1], obs["dist_b"])
        if not pts:
            why = {"separate": f"两距离之和 {r(obs['dist_a'] + obs['dist_b'])} 小于控制点间距 {r(d)}"
                   "（还差 " + r(-gap) + "）",
                   "inside": f"一个距离比另一个与控制间距之差还小，圆圈套不住：|差| {r(abs(obs['dist_a'] - obs['dist_b']))} > 间距 {r(d)}",
                   "concentric": "两个控制点重合，距离交会定不出方向",
                   "concentric_coincident": "两个控制点重合，距离交会定不出方向"}
            return ([], why.get(rel, "距离交会无解"))
        out = []
        for p in pts:
            inv = coord_inverse(a[0], a[1], p[0], p[1])
            out.append({"point": p, "azimuth_a_deg": inv["azimuth_deg"],
                        "azimuth_b_deg": coord_inverse(b[0], b[1], p[0], p[1])["azimuth_deg"],
                        "check_dist_a": inv["length_2d"],
                        "check_dist_b": coord_inverse(b[0], b[1], p[0], p[1])["length_2d"]})
        return (out, "")
    if kind == "dist_azimuth":
        p = coord_forward(a[0], a[1], obs["dist_a"], math.radians(obs["azimuth_a_deg"]), True)
        inv = coord_inverse(b[0], b[1], p[0], p[1])
        return ([{"point": p, "azimuth_a_deg": obs["azimuth_a_deg"], "dist_a": obs["dist_a"],
                  "check_dist_b": inv["length_2d"], "check_azimuth_b_deg": inv["azimuth_deg"]}], "")
    if kind == "azimuth_azimuth":
        pa = coord_forward(a[0], a[1], 1.0, math.radians(obs["azimuth_a_deg"]), True)
        pb = coord_forward(b[0], b[1], 1.0, math.radians(obs["azimuth_b_deg"]), True)
        hit = line_line(a[0], a[1], pa[0], pa[1], b[0], b[1], pb[0], pb[1])
        if hit.relation != "intersect" or hit.point is None:
            return ([], f"两条方向线平行（方位角 {r(obs['azimuth_a_deg'])} 与 "
                        f"{r(obs['azimuth_b_deg'])} 差 {r(wrap_signed(obs['azimuth_a_deg'] - obs['azimuth_b_deg']))}°），交会不出点")
        if (hit.t or 0) <= 0 or (hit.u or 0) <= 0:
            return ([], f"两条方向线的交点在观测方向的反侧（A 侧参数 {r(hit.t)}、B 侧 {r(hit.u)}）："
                        "照这个角度交会不出前方的点，检查方位角或改测")
        return ([{"point": hit.point, "ray_parameter_a": hit.t, "ray_parameter_b": hit.u,
                  "azimuth_a_deg": obs["azimuth_a_deg"], "azimuth_b_deg": obs["azimuth_b_deg"]}], "")
    if kind == "angle_angle":
        az_a = norm_deg(az_ab + obs["angle_a_deg"])
        az_b = norm_deg(az_ba - obs["angle_b_deg"])
        pa = coord_forward(a[0], a[1], 1.0, math.radians(az_a), True)
        pb = coord_forward(b[0], b[1], 1.0, math.radians(az_b), True)
        hit = line_line(a[0], a[1], pa[0], pa[1], b[0], b[1], pb[0], pb[1])
        if hit.relation != "intersect" or hit.point is None:
            return ([], "两个水平角把方向线凑成平行，交会不出点")
        p = hit.point
        ang_p = angle_between((a[0] - p[0], a[1] - p[1]), (b[0] - p[0], b[1] - p[1]))
        total = obs["angle_a_deg"] + obs["angle_b_deg"] + ang_p
        inv_a = coord_inverse(a[0], a[1], p[0], p[1])
        inv_b = coord_inverse(b[0], b[1], p[0], p[1])
        return ([{"point": p, "azimuth_a_deg": inv_a["azimuth_deg"],
                  "azimuth_b_deg": inv_b["azimuth_deg"], "dist_a": inv_a["length_2d"],
                  "dist_b": inv_b["length_2d"], "angle_p_deg": ang_p,
                  "triangle_sum_deg": total, "triangle_residual_deg": total - 180.0}], "")
    raise CalcError(f"不支持的交会类型 {kind}", details={"field": "kind",
                                                        "allowed": ["dist_dist", "dist_azimuth",
                                                                    "azimuth_azimuth", "angle_angle"]})


# ----------------------------------------------------------------------- 导线计算


@dataclass(slots=True)
class Leg:
    distance: float
    azimuth_deg: float
    raw_azimuth_deg: float
    angle_correction_deg: float


def traverse(start: tuple[float, float], start_azimuth_deg: float | None,
            legs: Sequence[dict[str, float]], end: dict[str, float] | None,
            tolerance_denominator: float) -> dict[str, object]:
    """导线：逐边方位角与坐标增量 → 角度闭合差等分改正 → 坐标增量闭合差按边长比例改正。
    两种改法的口径都写进 method，混用是最常见的自证式错误。"""
    n = len(legs)
    if n < 2:
        raise CalcError("导线至少两条边", details={"got": n})
    # 混合两种读法以前会把后面那一发炸成裸 IndexError（`adjusted_az[i]` 越界）：
    # 方位角直给的边不进 `angles`，可角度闭合差与改正都按「边数 n」算，两条路混在一起
    # 数学上就没有共同的判据（Σ转折角 ≡ 180n 里的 n 到底是边数还是转角数会两个答案）。
    # 现在点名拒了并给出路；真要支持混写是判据设计问题，不在这里偷偷选一个 n。
    az_idx = [i for i, lg in enumerate(legs) if lg.get("azimuth_deg") is not None]
    ang_idx = [i for i, lg in enumerate(legs)
               if lg.get("angle_left_deg") is not None or lg.get("angle_right_deg") is not None]
    if az_idx and ang_idx:
        raise CalcError("每条边只能同一种读法：要么全部直接给 azimuth_deg，要么全部给 "
                        f"angle_left_deg/angle_right_deg（配 start_azimuth_deg）。"
                        f"这次第 {az_idx} 条给了方位角、第 {ang_idx} 条给了转折角",
                        details={"field": "legs", "azimuth_indices": [i + 1 for i in az_idx],
                                 "angle_indices": [i + 1 for i in ang_idx]})
    az = start_azimuth_deg
    raw: list[float] = []
    angles: list[float] = []
    kind = None
    for i, lg in enumerate(legs):
        d = float(lg["distance"])
        if d < 0:
            raise CalcError("边长不能为负", details={"index": i, "got": d})
        if "azimuth_deg" in lg and lg["azimuth_deg"] is not None:
            az = float(lg["azimuth_deg"])
        else:
            if kind is None:
                if "angle_left_deg" in lg and lg["angle_left_deg"] is not None:
                    kind = "left"
                elif "angle_right_deg" in lg and lg["angle_right_deg"] is not None:
                    kind = "right"
                else:
                    raise CalcError("每条边要么直接给 azimuth_deg，要么给 angle_left_deg 或 angle_right_deg",
                                    details={"index": i})
            if az is None:
                raise CalcError("用转折角算导线必须给 start_azimuth_deg", details={"field": "start_azimuth_deg"})
            if kind == "left":
                beta = float(lg["angle_left_deg"])
                angles.append(beta)
                az = norm_deg(az + 180.0 - beta)
            else:
                beta = float(lg["angle_right_deg"])
                angles.append(beta)
                az = norm_deg(az - 180.0 + beta)
        raw.append(az)
    angles_sum = sum(angles) if angles else None
    theoretical_sum: float | None = None
    if angles and end is not None and end.get("azimuth_deg") is not None:
        theoretical_sum = float(end["azimuth_deg"])
        f_ang = wrap_signed(raw[-1] - theoretical_sum)  # 附合到已知方位角：终边方位角就是判据
    elif angles and end is None:
        # 闭合导线：绕一圈方向必须回到起始边方向，即 Σ转折角 ≡ 180n (mod 360)
        k = round((angles_sum - 180.0 * n) / 360.0)
        theoretical_sum = 180.0 * n + 360.0 * k
        f_ang = angles_sum - theoretical_sum
    else:
        f_ang = 0.0  # 方位角直给：没有观测角可闭合，角度闭合差不装作算过
    corr = (-f_ang / n) if angles else 0.0
    adjusted_az: list[float] = []
    if angles:
        cur = start_azimuth_deg
        for i, beta in enumerate(angles):
            if kind == "left":
                cur = norm_deg(cur + 180.0 - (beta + corr))
            else:
                cur = norm_deg(cur - 180.0 + (beta + corr))
            adjusted_az.append(cur)
    else:
        adjusted_az = list(raw)
    per = [float(lg["distance"]) for lg in legs]
    total = sum(per)
    if total <= REL_EPS:
        raise CalcError("所有边长都是 0，导线算不出坐标", details={"n": n})
    px, py = float(start[0]), float(start[1])
    pts1: list[tuple[float, float]] = []
    dxs, dys = [], []
    for i in range(n):
        rad = math.radians(adjusted_az[i])
        dx, dy = per[i] * math.sin(rad), per[i] * math.cos(rad)
        dxs.append(dx)
        dys.append(dy)
        px, py = px + dx, py + dy
        pts1.append((px, py))
    if end is not None:
        fx = pts1[-1][0] - float(end["x"])
        fy = pts1[-1][1] - float(end["y"])
    else:
        fx = pts1[-1][0] - float(start[0])
        fy = pts1[-1][1] - float(start[1])
    closing = math.hypot(fx, fy)
    vdx = [-fx * d / total for d in per]
    vdy = [-fy * d / total for d in per]
    ax_, ay_ = float(start[0]), float(start[1])
    adjusted = []
    rows = []
    for i in range(n):
        dx2 = dxs[i] + vdx[i]
        dy2 = dys[i] + vdy[i]
        ax_, ay_ = ax_ + dx2, ay_ + dy2
        adjusted.append((ax_, ay_))
        rows.append({"index": i, "azimuth_deg": adjusted_az[i], "raw_azimuth_deg": raw[i],
                     "distance": per[i], "dx": dx2, "dy": dy2,
                     "dx_correction": vdx[i], "dy_correction": vdy[i], "point": (ax_, ay_)})
    precision = total / closing if closing > REL_EPS else float("inf")
    return {"legs": rows, "points": adjusted, "length_total": total,
            "fx": fx, "fy": fy, "closing_error": closing,
            "precision_denominator": precision,
            "precision_1_K": f"1/{int(precision) if math.isfinite(precision) else '无穷'}",
            "angular_residual_deg": f_ang, "angle_correction_each_deg": corr,
            "angles_observed_sum": (sum(angles) if angles else None),
            "angles_theoretical_sum": (theoretical_sum if angles else None),
            "allowed_closing_error": total / tolerance_denominator,
            "tolerance_denominator": tolerance_denominator,
            "within_tolerance": closing <= total / tolerance_denominator + REL_EPS,
            "method": {"angular": "equal_division" if angles else "none(方位角直给)",
                       "coordinate": "proportional_to_length"},
            "angle_kind": kind, "start_azimuth_deg": start_azimuth_deg}


# --------------------------------------------------------------------- 高斯投影

ELLIPSOIDS = {
    "CGCS2000": (6378137.0, 1.0 / 298.257222101),
    "WGS84": (6378137.0, 1.0 / 298.257223563),
    "Krassovsky": (6378245.0, 1.0 / 298.3),
    "sphere": (6378137.0, 0.0),
}


def make_ellipsoid(name_or_pair: object) -> tuple[str, float, float, float, float]:
    """→ (name, a, f, e2, ep2)。sphere 的 f=0，专门用来给门做「退化成球面时必须对上解析解」的对照。"""
    if isinstance(name_or_pair, str):
        key = name_or_pair.strip()
        if key not in ELLIPSOIDS:
            raise CalcError(f"不认得这个椭球 {name_or_pair}",
                            details={"field": "ellipsoid", "known": sorted(ELLIPSOIDS)})
        name, (a, f) = key, ELLIPSOIDS[key]
    elif isinstance(name_or_pair, (list, tuple)) and len(name_or_pair) == 2:
        name, (a, f) = "custom", (float(name_or_pair[0]), float(name_or_pair[1]))
    else:
        raise CalcError("ellipsoid 要写名字或 [长半轴, 扁率]", details={"field": "ellipsoid"})
    if a <= 0 or f < 0 or f >= 1:
        raise CalcError("椭球参数不合法：长半轴要大于 0，扁率要在 [0,1)", details={"a": a, "f": f})
    e2 = 2 * f - f * f
    b = a * (1 - f)
    ep2 = e2 / (1 - e2) if e2 < 1 else 0.0
    return (name, a, f, e2, ep2)


def meridian_radius(phi: float, a: float, e2: float) -> float:
    s = math.sin(phi)
    return a * (1 - e2) / (1 - e2 * s * s) ** 1.5


def prime_vertical_radius(phi: float, a: float, e2: float) -> float:
    s = math.sin(phi)
    return a / math.sqrt(1 - e2 * s * s)


def gauss_zone(lon_deg: float, width: int) -> tuple[int, float]:
    """带号与中央子午线：6° 带从 Greenwich 起算（带号 1 覆盖 0~6°E 的 30°E 起算口径见文档），
    3° 带从 1°30′ 起算——国内常用口径：6° 带 L0 = 6n − 3，3° 带 L0 = 3n。"""
    if width == 6:
        z = int(math.floor((lon_deg + 3.0) / 6.0)) + 1 if lon_deg >= -3 else int(math.floor((lon_deg - 3.0) / 6.0)) + 1
        return (z, 6.0 * z - 3.0)
    if width == 3:
        z = int(round(lon_deg / 3.0))
        return (z, 3.0 * z)
    raise CalcError("分带只认 3 度带或 6 度带", details={"field": "zone", "got": width})


MERIDIAN_SEGMENTS = 400


def isometric_latitude(B: float, e: float) -> float:
    """等角纬度 ψ(B)：椭球上的共形坐标，(ψ, l) 构成共形网。"""
    s = math.sin(B)
    return (math.log(math.tan(math.pi / 4.0 + B / 2.0))
            + (e / 2.0) * math.log((1.0 - e * s) / (1.0 + e * s)))


def d_isometric_dB(B: float, e2: float) -> float:
    return (1.0 - e2) / (math.cos(B) * (1.0 - e2 * math.sin(B) ** 2))


def _B_from_psi(psi: float, e: float, e2: float) -> float:
    B = 2.0 * math.atan(math.exp(psi)) - math.pi / 2.0
    for _ in range(60):
        step = (isometric_latitude(B, e) - psi) / d_isometric_dB(B, e2)
        B -= step
        if abs(step) < 1e-15:
            break
    return B


def meridian_arc(phi: float, a: float, e2: float) -> float:
    """赤道到 phi 的子午线弧长：固定 400 段 Simpson 积分 M(φ)dφ。
    闭式级数与它等价，但级数系数靠记忆抄会抄错——积分是独立的一条路，门里拿它当权威值。"""
    if phi == 0:
        return 0.0
    n = MERIDIAN_SEGMENTS if MERIDIAN_SEGMENTS % 2 == 0 else MERIDIAN_SEGMENTS + 1
    h = phi / n
    total = meridian_radius(0.0, a, e2) + meridian_radius(phi, a, e2)
    for i in range(1, n):
        total += meridian_radius(i * h, a, e2) * (4 if i % 2 else 2)
    return total * h / 3.0


def _taylor_X(psi0: float, a: float, e2: float, order: int, window: float
              ) -> list[float]:
    """把 X(ψ) 在 ψ0 展开成泰勒系数 t[n] = X⁽ⁿ⁾(ψ0)/n!，靠 15 点最小二乘多项式求导。
    高斯的各级系数就这样从子午线弧长自己长出来，不抄任何人的公式。"""
    e = math.sqrt(e2)
    pts = 15
    us = [-1.0 + 2.0 * i / (pts - 1) for i in range(pts)]
    Xs = [meridian_arc(_B_from_psi(psi0 + window * u, e, e2), a, e2) for u in us]
    m = order + 1
    A = [[sum(u ** (i + j) for u in us) for j in range(m)] for i in range(m)]
    b = [sum(u ** i * X for u, X in zip(us, Xs)) for i in range(m)]
    p = solve_linear(A, b)
    return [p[0]] + [p[n] / window ** n for n in range(1, m)]


def gauss_forward(lat_deg: float, lon_deg: float, central_meridian_deg: float,
                  ell: tuple[str, float, float, float, float], false_easting: float,
                  order: int = 7, zone_number: int | None = None) -> dict[str, object]:
    """高斯正算（中央子午线长度比 = 1）：x + iy = Σ tₙ(i·l)ⁿ 在等角纬度处展开。
    这条实现自动满足「中央子午线上 x=子午线弧长、自然 y=0、收敛角 0、μ=1」，
    且扁率取 0 时必须对上球面横轴墨卡托的解析解——门里两头都钉。

    y 给三种：`y_natural`（自然坐标，可负）、`y`（加假东）、`y_with_zone`（再冠带号）。
    """
    name, a, f, e2, ep2 = ell
    if abs(lat_deg) > 88.0:
        raise CalcError("本工具的高斯投影只做到纬度 ±88°（极地区域不适用横轴墨卡托）",
                        details={"field": "lat_deg", "got": lat_deg})
    B = math.radians(lat_deg)
    l = math.radians(lon_deg - central_meridian_deg)
    e = math.sqrt(e2)
    psi0 = isometric_latitude(B, e)
    t = _taylor_X(psi0, a, e2, order, 0.03)
    w = complex(0.0, l)
    pows = [1.0 + 0j]
    for _ in range(len(t) - 1):
        pows.append(pows[-1] * w)
    z = sum(c * p for c, p in zip(t, pows))
    # dz = Σ n·tₙ·w^(n−1)：幂次表单独取，别在同一个累乘器里边用边乘（那会把 n=1 项乘成 0）
    dz = sum(n * c * pows[n - 1] for n, c in enumerate(t) if n)
    B0 = _B_from_psi(psi0, e, e2)
    N = prime_vertical_radius(B0, a, e2)
    x = z.real
    y_natural = z.imag
    y_fe = y_natural + false_easting
    out = {"x": x, "y_natural": y_natural, "y": y_fe, "false_easting_applied": false_easting,
           "grid_convergence_deg": math.degrees(math.atan2(dz.imag, dz.real)),
           "scale_factor": abs(dz) / (N * math.cos(B0)) if N * math.cos(B0) > REL_EPS else 1.0,
           "meridian_arc": t[0], "ellipsoid": name, "central_meridian_deg": central_meridian_deg,
           "N": N, "t": math.tan(B0), "eta2": ep2 * math.cos(B0) ** 2,
           "series_order": order, "method": "conformal_taylor_on_meridian"}
    if zone_number is not None:
        out["y_with_zone"] = float(zone_number) * 1e6 + y_fe
        out["zone_number_applied"] = int(zone_number)
    return out


def _gauss_eval(psi: float, l: float, a: float, e2: float) -> complex:
    """f(ψ + i l)：正算与反算共用同一份泰勒系数，绝不在反算里再抄一套级数。"""
    t = _taylor_X(psi, a, e2, 7, 0.03)
    z = 0j
    power = 1.0 + 0j
    w = complex(0.0, l)
    for cn in t:
        z += cn * power
        power *= w
    return z


def _gauss_dpsi(psi: float, a: float, e2: float) -> float:
    """中央子午线上的 ∂x/∂ψ = t₁ = N cosB，拿来当牛顿步的近似雅可比。"""
    t = _taylor_X(psi, a, e2, 7, 0.03)
    return t[1] if abs(t[1]) > REL_EPS else 1.0


def gauss_inverse(x: float, y_natural: float, central_meridian_deg: float,
                  ell: tuple[str, float, float, float, float], false_easting: float
                  ) -> dict[str, object]:
    """高斯反算：在共形坐标里用牛顿迭代解 f(w)=z（复用正算那一份系数，不再抄第二套级数）。

    y 传**自然坐标**（不含假东、不含带号）；工具层负责把三种写法先归一化到这里。
    """
    name, a, f, e2, ep2 = ell
    e = math.sqrt(e2)
    target = complex(float(x), float(y_natural))
    # 初值走「子午线弧长反解纬度」这条路：中央子午线上就是精确解，偏出去也是一级近似
    B = max(-1.5, min(1.5, math.atan2(float(x), a)))
    for _ in range(40):
        arc = meridian_arc(B, a, e2)
        M = meridian_radius(B, a, e2)
        if M <= REL_EPS:
            break
        step = (arc - float(x)) / M
        B -= step          # d(弧长)/dB = M：牛顿步是减，写成加会一路发散到极点
        if abs(step) < 1e-13:
            break
    psi = isometric_latitude(B, e)
    N0 = prime_vertical_radius(B, a, e2)
    lon_off = target.imag / (N0 * math.cos(B)) if N0 * math.cos(B) > REL_EPS else 0.0
    residual = float("inf")
    best = (psi, lon_off, residual)
    iters = 0
    for iters in range(1, 26):
        got = _gauss_eval(psi, lon_off, a, e2)
        err = complex(got.real - target.real, got.imag - target.imag)
        residual = math.hypot(err.real, err.imag)
        if residual < best[2]:
            best = (psi, lon_off, residual)
        if residual <= 1e-4:
            break
        jacobian = _gauss_dpsi(psi, a, e2)
        if jacobian <= REL_EPS:
            break
        step = err / complex(jacobian, 0.0)
        psi -= step.real
        lon_off -= step.imag
        if abs(psi) > 3.2 or not math.isfinite(psi) or not math.isfinite(lon_off):
            break
    psi, lon_off, residual = best
    B_out = _B_from_psi(psi, e, e2)
    lat_deg = math.degrees(B_out)
    lon_deg = central_meridian_deg + math.degrees(lon_off)
    back = gauss_forward(lat_deg, lon_deg, central_meridian_deg, ell, false_easting)
    return {"lat_deg": lat_deg, "lon_deg": lon_deg,
            "grid_convergence_deg": back["grid_convergence_deg"],
            "scale_factor": back["scale_factor"],
            "footpoint_lat_deg": lat_deg, "ellipsoid": name,
            "central_meridian_deg": central_meridian_deg,
            "meridian_arc": back["meridian_arc"],
            "converged": residual <= 1e-4, "residual_m": residual, "iterations": iters,
            "check_x": back["x"], "check_y_natural": back["y_natural"]}


def spherical_tm(lat_deg: float, lon_offset_rad: float, radius: float) -> tuple[float, float]:
    """球面横轴墨卡托的解析解，只给门当对照用：椭球扁率取 0 时 `gauss_forward` 必须与它一致。
    x = R·atan2(tanφ, cos l)，y = R·atanh(cosφ·sin l)——中央子午线上 y=0、x=Rφ，与子午线弧长同一口径。"""
    phi = math.radians(lat_deg)
    l = lon_offset_rad
    x = radius * math.atan2(math.tan(phi), math.cos(l))
    v = math.cos(phi) * math.sin(l)
    y = radius * 0.5 * math.log((1 + v) / (1 - v)) if abs(v) < 1 else float("inf")
    return (x, y)


def line_circle_points(ax: float, ay: float, bx: float, by: float, cx: float, cy: float,
                       radius: float) -> tuple[list[tuple[float, float, float]], str]:
    """直线（无限）与圆求交，返回点列（带直线参数 t）与关系。t∈[0,1] 才落在那条线段上。"""
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 <= REL_EPS:
        return ([], "直线两端点重合，没有方向")
    t = ((cx - ax) * dx + (cy - ay) * dy) / L2
    foot = (ax + t * dx, ay + t * dy)
    d = dist2(cx, cy, foot[0], foot[1])
    scale = max(1.0, radius, d)
    if d > radius + REL_EPS * scale:
        return ([], f"直线到圆心 {r(d)} 大于半径 {r(radius)}，不相交")
    h2 = radius * radius - d * d
    h = math.sqrt(max(0.0, h2))
    L = math.sqrt(L2)
    ux, uy = dx / L, dy / L
    if h <= REL_EPS * scale:
        return ([(foot[0], foot[1], t)], "tangent")
    dt = h / L
    return ([(foot[0] - dt * dx, foot[1] - dt * dy, t - dt),
             (foot[0] + dt * dx, foot[1] + dt * dy, t + dt)], "intersect")


def _on_arc(arc: Arc, px: float, py: float) -> tuple[bool, float]:
    """点是否在弧的扫掠范围内；返回 (在/不在, 该处的弧长参数 fraction)。"""
    cx, cy = arc.center
    ang = math.atan2(py - cy, px - cx)
    step = 1.0 if arc.sweep_rad >= 0 else -1.0
    rel = ((ang - arc.a0_rad) * step) % TAU
    span = abs(arc.sweep_rad)
    frac = rel / span if span > REL_EPS else 0.0
    return (rel <= span + 1e-9, frac)


def _carrier_dir(seg: Sequence[float], arc: Arc | None, px: float, py: float) -> tuple[float, float]:
    """在某个点上该图元的方向：直线段取自身方向，弧取该处的切线方向（带走向）。"""
    if arc is None:
        return (float(seg[2]) - float(seg[0]), float(seg[3]) - float(seg[1]))
    ang = math.atan2(py - arc.center[1], px - arc.center[0])
    sgn = 1.0 if arc.sweep_rad >= 0 else -1.0
    return (-math.sin(ang) * sgn, math.cos(ang) * sgn)


def arc_arc_intersect(a: Sequence[float], b: Sequence[float]) -> dict[str, object]:
    """两段圆弧求交：先在所在的线/圆上求候选，再按各自的扫掠范围裁剪。

    被裁掉的候选要留下并点名原因——真机上模型把「延长线交点」当成「线段交点」用，
    只看一个 boolean 它不知道差在哪，只有把候选与判据一起给它才能自查。
    """
    ax, ay, bx, by = float(a[0]), float(a[1]), float(a[2]), float(a[3])
    ab = float(a[4]) if len(a) > 4 else 0.0
    cx, cy, dx, dy = float(b[0]), float(b[1]), float(b[2]), float(b[3])
    bb = float(b[4]) if len(b) > 4 else 0.0
    arc_a = arc_from_bulge(ax, ay, bx, by, ab) if ab else None
    arc_b = arc_from_bulge(cx, cy, dx, dy, bb) if bb else None
    accepted: list[dict[str, object]] = []
    rejected: list[dict[str, object]] = []
    notes: list[str] = []
    candidates: list[tuple[float, float, dict[str, object]]] = []
    if arc_a is None and arc_b is None:
        hit = line_line(ax, ay, bx, by, cx, cy, dx, dy)
        if hit.relation == "collinear":
            notes.append("两段都在同一条直线上：要么重合要么分离，没有唯一交点")
        elif hit.relation == "parallel":
            notes.append(f"两段平行，间距 {r(hit.gap)}：不相交，要斜接就得先有一对相交的边")
        elif hit.point is not None:
            candidates.append((hit.point[0], hit.point[1],
                               {"t_a": hit.t, "t_b": hit.u, "angle_deg": hit.angle_deg}))
    elif arc_a is None and arc_b is not None:
        pts, rel = line_circle_points(ax, ay, bx, by, arc_b.center[0], arc_b.center[1], arc_b.radius)
        if rel != "intersect" and rel != "tangent":
            notes.append(rel)
        for (px, py, t) in pts:
            candidates.append((px, py, {"t_a": t, "on_b": _on_arc(arc_b, px, py)[0],
                                        "frac_b": _on_arc(arc_b, px, py)[1],
                                        "carrier_b": "arc"}))
    elif arc_a is not None and arc_b is None:
        pts, rel = line_circle_points(cx, cy, dx, dy, arc_a.center[0], arc_a.center[1], arc_a.radius)
        if rel != "intersect" and rel != "tangent":
            notes.append(rel)
        for (px, py, t) in pts:
            candidates.append((px, py, {"t_b": t, "on_a": _on_arc(arc_a, px, py)[0],
                                        "frac_a": _on_arc(arc_a, px, py)[1],
                                        "carrier_a": "arc"}))
    else:
        rel, pts, d, gap = circle_circle(arc_a.center[0], arc_a.center[1], arc_a.radius,
                                         arc_b.center[0], arc_b.center[1], arc_b.radius)
        if not pts:
            notes.append(f"所在圆不相交（关系 {rel}，圆心距 {r(d)}，间隙 {r(gap)}）")
        for (px, py) in pts:
            in_a, fa = _on_arc(arc_a, px, py)
            in_b, fb = _on_arc(arc_b, px, py)
            candidates.append((px, py, {"on_a": in_a, "on_b": in_b, "frac_a": fa, "frac_b": fb,
                                        "carrier_a": "arc", "carrier_b": "arc",
                                        "circle_relation": rel}))
    for (px, py, meta) in candidates:
        def side(v: object, default: bool, carrier: str, frac: object) -> tuple[bool, str]:
            if v is None:
                return (default, "")
            if isinstance(v, bool):
                if v:
                    return (True, "")
                return (False, f"落在这段{carrier}的扫掠范围外（弧上位置比例 {r(frac)}，要在 0 到 1 之间）")
            inside = 0.0 <= float(v) <= 1.0
            return (inside, "" if inside
                    else f"落在这段{carrier}之外（参数 {r(v)}，要在 0 到 1 之间）")
        ok_a, why_a = side(meta.get("on_a"), True, "弧" if meta.get("carrier_a") else "线段",
                           meta.get("frac_a"))
        ok_b, why_b = side(meta.get("on_b"), True, "弧" if meta.get("carrier_b") else "线段",
                           meta.get("frac_b"))
        if "t_a" in meta:
            ok_a, why_a = side(meta["t_a"], False, "线段", None)
        if "t_b" in meta:
            ok_b, why_b = side(meta["t_b"], False, "线段", None)
        entry: dict[str, object] = {"point": (px, py)}
        entry.update(meta)
        # 相切与否由「交点处两个方向的夹角」说了算，不看候选个数：
        # 两条相交直线也只有一个交点，把它标成 tangent 就是谎报（门 B55 钉这条）
        ca = _carrier_dir(a, arc_a, px, py)
        cb = _carrier_dir(b, arc_b, px, py)
        cross = angle_between(ca, cb)
        entry["cross_angle_deg"] = min(cross, 180.0 - cross)
        if ok_a and ok_b:
            accepted.append(entry)
        else:
            entry["why_rejected"] = "；".join(w for w in (why_a, why_b) if w)
            rejected.append(entry)
    if arc_a is not None and arc_b is not None:
        for e in accepted:
            e["bulge_a"] = arc_a.bulge
            e["bulge_b"] = arc_b.bulge
    return {"accepted": accepted, "rejected": rejected, "notes": notes,
            "carrier_a": "arc" if arc_a else "line", "carrier_b": "arc" if arc_b else "line",
            "tangent": any(float(e.get("cross_angle_deg", 90.0)) < 1e-6 for e in accepted)}

