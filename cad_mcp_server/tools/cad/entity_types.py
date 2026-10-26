"""实体类型值的宽容与权威清单。
"""

from __future__ import annotations

# DXF 里真实存在的类型名（三端插件的 type 过滤就是拿这个比对，别拿它当建议）
DXF_ENTITY_TYPES: tuple[str, ...] = (
    "LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE", "ELLIPSE", "SPLINE",
    "TEXT", "MTEXT", "INSERT", "HATCH", "DIMENSION", "POINT", "FACE3D", "3DFACE",
    "REGION", "BODY", "LEADER", "MULTILEADER", "VIEWPORT", "WIPEOUT", "IMAGE",
)

# 常识名 → DXF 名。只收**无歧义**的：POLYLINE 与 LWPOLYLINE 是两种实体，不许合并。
_SYNONYMS: dict[str, str] = {
    "BLOCK": "INSERT",
    "BLOCKREF": "INSERT",
    "BLOCKREFERENCE": "INSERT",
    "BLOCKINSERT": "INSERT",
    "DTEXT": "TEXT",
    "LTEXT": "TEXT",
    "MTXT": "MTEXT",
    "DIM": "DIMENSION",
}


def normalize_entity_type(value: object) -> tuple[str | None, str]:
    """返回（生效的类型名，一句说明）。说明为空表示原样可用。"""

    raw = str(value or "").strip()
    if not raw:
        return None, ""
    key = raw.upper()
    if key in DXF_ENTITY_TYPES:
        if key == raw:
            return key, ""
        return key, f"类型名按大小写归一成 {key}（你写的是 {raw}）"
    if key in _SYNONYMS:
        mapped = _SYNONYMS[key]
        return mapped, f"「{raw}」不是 DXF 的类型名，按同义收下当作 {mapped}（块引用在 DXF 里叫 INSERT）"
    return raw, (f"「{raw}」不是已知的 DXF 类型名，原样下发（很可能一条都取不到）。"
                 f"可用清单：{', '.join(DXF_ENTITY_TYPES)}")
