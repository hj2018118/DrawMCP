"""模块功能封装。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class InvalidArguments(Exception):
    """类型封装。"""
    
    message: str
    field: str | None = None
    details: dict[str, Any] | None = None
    def as_details(self) -> dict[str, Any]:
        """执行as_details相关逻辑。"""
        
        d: dict[str, Any] = {}
        if self.field:
            d["field"] = self.field
        if self.details:
            d.update(self.details)
        return d

def _req(args: dict[str, Any], key: str) -> Any:
    """执行_req相关逻辑。"""
    
    if key not in args:
        raise InvalidArguments("missing required field", field=key)
    v = args[key]
    if v is None:
        # 客户端显式传 null 与漏字段同等对待，否则 str(None) 会写出名为 "None" 的图层/路径
        raise InvalidArguments("required field must not be null", field=key)
    return v

def get_str(args: dict[str, Any], key: str, *, required: bool = True, allow_empty: bool = False) -> str | None:
    """获取get_str相关逻辑。"""
    
    v = _req(args, key) if required else args.get(key)
    if v is None:
        return None
    if not isinstance(v, str):
        raise InvalidArguments("expected string", field=key)
    s = v.strip()
    if not allow_empty and not s and required:
        raise InvalidArguments("empty string not allowed", field=key)
    return s


def get_bool(args: dict[str, Any], key: str, *, required: bool = True) -> bool | None:
    """获取get_bool相关逻辑。"""
    
    v = _req(args, key) if required else args.get(key)
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    raise InvalidArguments("expected boolean", field=key)


def _finite(v: float, key: str) -> float:
    """NaN/Infinity 一律拦下：它们会一路穿到 Point3d/Color，变成图上的脏数据。"""

    if v != v or v in (float("inf"), float("-inf")):
        raise InvalidArguments(f"{key} must be a finite number", field=key)
    return v


def get_int(args: dict[str, Any], key: str, *, required: bool = True,
            minimum: int | None = None, maximum: int | None = None) -> int | None:
    """获取get_int相关逻辑；给了 minimum/maximum 就必须在范围内。

    范围必须在这里拦：ACI 颜色越界以前会被 C# 的 (short) 强转静默回绕
    （实测 color_aci=65543 画成颜色 7，工具还报 ok:true）。
    """

    v = _req(args, key) if required else args.get(key)
    if v is None:
        return None
    if isinstance(v, bool):
        raise InvalidArguments("expected integer", field=key)
    if isinstance(v, int):
        n = v
    elif isinstance(v, float) and v.is_integer():
        n = int(v)
    else:
        raise InvalidArguments("expected integer", field=key)
    if minimum is not None and n < minimum:
        raise InvalidArguments(f"{key} must be >= {minimum}, got {n}", field=key, details={"minimum": minimum, "got": n})
    if maximum is not None and n > maximum:
        raise InvalidArguments(f"{key} must be <= {maximum}, got {n}", field=key, details={"maximum": maximum, "got": n})
    return n


def get_float(args: dict[str, Any], key: str, *, required: bool = True,
              minimum: float | None = None, positive: bool = False) -> float | None:
    """获取get_float相关逻辑：拒 NaN/Infinity，可选要求严格大于 0 或不低于下限。"""

    v = _req(args, key) if required else args.get(key)
    if v is None:
        return None
    if isinstance(v, bool):
        raise InvalidArguments("expected number", field=key)
    if not isinstance(v, (int, float)):
        raise InvalidArguments("expected number", field=key)
    f = _finite(float(v), key)
    if positive and f <= 0:
        raise InvalidArguments(f"{key} must be > 0, got {f}", field=key, details={"got": f})
    if minimum is not None and f < minimum:
        raise InvalidArguments(f"{key} must be >= {minimum}, got {f}", field=key, details={"minimum": minimum, "got": f})
    return f


def get_str_list(args: dict[str, Any], key: str, *, required: bool = True) -> list[str] | None:
    """获取get_str_list相关逻辑。"""
    
    v = _req(args, key) if required else args.get(key)
    if v is None:
        return None
    if not isinstance(v, list):
        raise InvalidArguments("expected array", field=key)
    out: list[str] = []
    for i, it in enumerate(v):
        if not isinstance(it, str):
            raise InvalidArguments("expected string array", field=key, details={"index": i})
        out.append(it)
    return out


def get_polyline_points(args: dict[str, Any], key: str, *, min_count: int = 2,
                        max_count: int | None = None) -> list[tuple[float, float, float]]:
    """折线顶点的唯一解析处：每个点是 `[x,y]` 或 `[x,y,bulge]`，坐标必须是有限数字。

    这条判据以前有两份（`get_points_2d` 只收两元、`geometry._parse_polyline_points` 收三元），
    现在合成一份：画图工具与计算工具共用同一个读法，谁都不许再本地抄一遍——
    抄一份就早晚在「凸度缺省算 0 还是算报错」上分家。
    """
    v = _req(args, key)
    if not isinstance(v, list):
        raise InvalidArguments(f"{key} 要写成点数组，例如 [[0, 0], [10, 0], [10, 5]] 或带凸度的 [x, y, bulge]",
                               field=key)
    if len(v) < min_count:
        raise InvalidArguments(f"{key} 至少 {min_count} 个点（这次给了 {len(v)} 个）",
                               field=key, details={"min": min_count, "got": len(v)})
    if max_count is not None and len(v) > max_count:
        raise InvalidArguments(f"{key} 一次最多 {max_count} 个点（这次给了 {len(v)} 个）："
                               "要给几百个对象做同一件事，用 cad.batch 的 from+each，别把清单搬到这里",
                               field=key, details={"max": max_count, "got": len(v)})
    out: list[tuple[float, float, float]] = []
    for i, it in enumerate(v):
        if not isinstance(it, (list, tuple)) or len(it) < 2:
            raise InvalidArguments(f"{key} 第 {i} 个点要写成 [x, y] 或 [x, y, bulge]",
                                   field=key, details={"index": i})
        x, y = it[0], it[1]
        if any(isinstance(q, bool) or not isinstance(q, (int, float)) for q in (x, y)):
            raise InvalidArguments(f"{key} 第 {i} 个点的坐标要是数字，不能是文字或布尔",
                                   field=key, details={"index": i})
        fx, fy = _finite(float(x), key), _finite(float(y), key)
        bulge = 0.0
        if len(it) >= 3 and it[2] is not None:
            b = it[2]
            if isinstance(b, bool) or not isinstance(b, (int, float)):
                raise InvalidArguments(f"{key} 第 {i} 个点的凸度要是数字（tan(圆心角/4)，正为逆时针）",
                                       field=key, details={"index": i})
            bulge = _finite(float(b), key)
        out.append((fx, fy, bulge))
    return out

