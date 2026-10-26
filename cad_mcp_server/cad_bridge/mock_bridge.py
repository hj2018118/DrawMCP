"""CAD Bridge 相关模块。"""

from __future__ import annotations

import os
import time
import uuid
from typing import Any

from cad_mcp_server.cad_bridge.base import CadResponse

# 取数不设限制：不传条数参数就是全量，传了才分页，没有任何硬顶。
# 假件与三端插件必须同一套语义，否则离线门验的就不是产品那条路。
_NO_LIMIT = 1 << 62


def _echo_cap(v: Any) -> Any:
    """回显生效上限：不限时给 null，而不是把天文数字甩到界面上。"""

    try:
        return None if int(v) >= _NO_LIMIT else int(v)
    except Exception:
        return None


class MockCadBridge:
    """CAD、CAD Bridge 相关类型封装。"""
    
    def __init__(self) -> None:
        """初始化对象。"""
        
        self._next_id = 3
        self._created_blocks: dict[str, list[str]] = {}
        # mock 也得讲真话：句柄/图层/块名只认台账里存在的，否则离线门永远走不到 not found 那条路
        self._entities: dict[str, dict[str, Any]] = {
            "MOCK-1": {"type": "LINE", "layer": "0", "name": "Line-1", "bounds": {"min": [0, 0], "max": [100, 0]}},
            "MOCK-2": {"type": "LWPOLYLINE", "layer": "0", "name": "Polyline-1", "bounds": {"min": [0, 0], "max": [50, 50]}},
        }
        self._layers: dict[str, dict[str, Any]] = {
            "0": {"color_aci": 7, "linetype": "CONTINUOUS", "is_off": False, "is_frozen": False},
        }
        self._blocks: set[str] = {"TitleBlock", "A3_FRAME"}
        self._current_layer: str = "0"

    def _new_entity_id(self, entity_type: str = "UNKNOWN", layer: str | None = None, **extra: Any) -> str:
        """执行实体相关逻辑。"""
        
        v = self._next_id
        self._next_id += 1
        eid = f"MOCK-{v}"
        self._entities[eid] = {"type": entity_type, "layer": layer or self._current_layer, **extra}
        return eid

    def _missing(self, key: str, error: str, **extra: Any) -> CadResponse:
        """执行CAD Bridge相关逻辑。"""
        
        return CadResponse(
            ok=False,
            data={"bridge_mode": "mock", "backend": "mock", key: extra.get(key), "error": error},
            request_id=str(uuid.uuid4()),
        )

    def _entity_missing(self, entity_id: str) -> CadResponse | None:
        """执行实体相关逻辑。"""
        
        if entity_id in self._entities:
            return None
        return self._missing("entity_id", f"entity not found: {entity_id}", entity_id=entity_id)

    def _layer_missing(self, name: str) -> CadResponse | None:
        """执行图层相关逻辑。"""
        
        if name in self._layers:
            return None
        return self._missing("layer", "layer not found", layer=name)

    def _block_missing(self, name: str) -> CadResponse | None:
        """执行块相关逻辑。"""
        
        if name in self._blocks:
            return None
        return self._missing("block", "block not found", block=name)

    async def health(self) -> CadResponse:
        """执行health相关逻辑。"""
        
        return CadResponse(ok=True, data={"bridge_mode": "mock", "cad": "mock", "version": "0.1.0", "ts": time.time()}, request_id=str(uuid.uuid4()))

    async def capabilities(self) -> set[str] | None:
        """mock 后端不过滤工具：返回 None 让全部工具可见。"""
        
        return None
    async def list_documents(self) -> CadResponse:
        """列出list_documents相关逻辑。"""
        
        return CadResponse(
            ok=True,
            data={"bridge_mode": "mock", "documents": [{"id": "doc-1", "name": "mock.dwg", "path": "mock/mock.dwg", "active": True}]},
            request_id=str(uuid.uuid4()),
        )

    async def get_drawing_info(self) -> CadResponse:
        """获取get_drawing_info相关逻辑。"""
        
        return CadResponse(
            ok=True,
            data={"bridge_mode": "mock", "units": "Millimeters", "units_code": 4, "layout": "Model", "ucs": {"origin": [0, 0], "xdir": [1, 0], "ydir": [0, 1]}},
            request_id=str(uuid.uuid4()),
        )

    async def list_entities(
        self,
        *,
        entity_type: str | None = None,
        layer: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
        space: str | None = None,
        min_x: float | None = None,
        min_y: float | None = None,
        max_x: float | None = None,
        max_y: float | None = None,
        name_regex: str | None = None,
        include_props: bool | None = None,
        include_total: bool | None = None,
        include_stats: bool | None = None,
    ) -> CadResponse:
        """列出实体相关逻辑。"""
        
        items = [
            {
                "entity_id": eid,
                "type": e.get("type"),
                "layer": e.get("layer") or "0",
                "name": e.get("name"),
                "bounds": e.get("bounds") or {"min": [0, 0], "max": [0, 0]},
                "props": {"color": "ByLayer", "linetype": "ByLayer"} if include_props else None,
            }
            for eid, e in self._entities.items()
        ]
        if entity_type:
            items = [it for it in items if str(it.get("type") or "").upper() == entity_type.upper()]
        if layer:
            items = [it for it in items if it.get("layer") == layer]
        # 与插件同口径：offset 数的是「过滤后第几条匹配」，不是第几个实体（老 mock 与 C# 在这里本来就分家）
        off = int(offset) if (offset is not None and int(offset) > 0) else 0
        cap = int(limit) if (limit is not None and int(limit) > 0) else _NO_LIMIT
        matched = len(items) - off
        if matched < 0:
            matched = 0
        page = items[off:off + cap]
        returned = len(page)
        has_more = (off + returned) < len(items)
        count_all = bool(include_total)
        truncated = has_more and not count_all
        total_all = len(items) if (count_all or not truncated) else None
        stats = None
        if include_stats:
            by_type: dict[str, int] = {}
            by_layer: dict[str, int] = {}
            # 与插件同口径：统计走**全部匹配**，不是走这一页。空结果时服务端要靠这份分布
            # 告诉调用方「这一层上到底有什么」，按页算就变成"只有一页里那点东西"
            for it in items:
                t = str(it.get("type") or "")
                by_type[t] = by_type.get(t, 0) + 1
                lyr = str(it.get("layer") or "")
                by_layer[lyr] = by_layer.get(lyr, 0) + 1
            stats = {"by_type": by_type, "by_layer": by_layer}
        return CadResponse(
            ok=True,
            data={
                "bridge_mode": "mock",
                "backend": "mock",
                "filters": {"type": entity_type, "layer": layer, "space": space, "limit": _echo_cap(cap), "offset": off},
                "bounds": {"min_x": min_x, "min_y": min_y, "max_x": max_x, "max_y": max_y},
                "name_regex": name_regex,
                "include_props": include_props,
                "entities": page,
                "returned": returned,
                "limit": _echo_cap(cap),
                "offset": off,
                "truncated": truncated,
                "has_more": has_more,
                "next_offset": (off + returned) if has_more else None,
                "total": total_all,
                "stats": stats,
            },
            request_id=str(uuid.uuid4()),
        )

    async def get_entity(self, *, entity_id: str, include_geometry: bool = True) -> CadResponse:
        """获取实体相关逻辑。"""
        
        miss = self._entity_missing(entity_id)
        if miss is not None:
            return miss
        e = self._entities[entity_id]
        return CadResponse(
            ok=True,
            data={
                "bridge_mode": "mock",
                "backend": "mock",
                "entity_id": entity_id,
                "entity": {
                    "type": e.get("type"),
                    "layer": e.get("layer") or "0",
                    "geometry": e.get("geometry") if include_geometry else None,
                },
            },
            request_id=str(uuid.uuid4()),
        )

    async def select_by_window(self, *, x1: float, y1: float, x2: float, y2: float, mode: str | None = None) -> CadResponse:
        """执行select_by_window相关逻辑。"""
        
        return CadResponse(
            ok=True,
            data={"bridge_mode": "mock", "mode": mode or "crossing", "window": {"x1": x1, "y1": y1, "x2": x2, "y2": y2}, "entity_ids": ["MOCK-1", "MOCK-2"]},
            request_id=str(uuid.uuid4()),
        )

    async def search_text(
        self,
        *,
        query: str,
        mode: str | None = None,
        case_sensitive: bool | None = None,
        space: str | None = None,
        include_blocks: bool | None = None,
        max_results: int | None = None,
        offset: int | None = None,
        include_total: bool | None = None,
        min_x: float | None = None,
        min_y: float | None = None,
        max_x: float | None = None,
        max_y: float | None = None,
    ) -> CadResponse:
        """搜索文字相关逻辑。

        分页算术与三端插件逐字对齐：`cap` 缺省 200（不是"不限"），`truncated` 只在"到上限就停手"
        时为真，`include_total` 时扫完整个语料所以 truncated=false 而 has_more=true。
        假件与宿主语义不一致的话，离线门验的就不是产品那条路。
        """

        corpus = [
            {
                "entity_id": f"MOCK-T{i}",
                "type": "TEXT",
                "layer": "0",
                "plain_text": f"{query} #{i}",
                "position": [float(i), float(i)],
                "rotation_deg": 0.0,
                "height": 2.5,
                "space": space or "model",
                "block_path": None,
            }
            for i in range(1, 8)
        ]
        cap = int(max_results) if (max_results is not None and int(max_results) > 0) else _NO_LIMIT
        off = int(offset) if (offset is not None and int(offset) > 0) else 0
        page = corpus[off:off + cap]
        returned = len(page)
        has_more = (off + returned) < len(corpus)
        count_all = bool(include_total)
        # 总数什么时候给得起：整个范围扫完了（没夹住），或者本来就是来数总数的。
        # 夹住又没扫完时不许报数——那一刻剩下的实体没打开，报出来的数是编的。
        truncated = has_more and not count_all
        total_known = count_all or not truncated
        data: dict[str, Any] = {
            "bridge_mode": "mock",
            "backend": "mock",
            "matches": page,
            "returned": returned,
            "offset": off,
            "max_results": _echo_cap(cap),
            "truncated": truncated,
            "has_more": has_more,
            "next_offset": (off + returned) if has_more else None,
        }
        if total_known:
            data["total_matched"] = len(corpus)
        return CadResponse(ok=True, data=data, request_id=str(uuid.uuid4()))
    async def measure_distance(self, *, x1: float, y1: float, x2: float, y2: float) -> CadResponse:
        """执行测量相关逻辑。"""
        
        dx = x2 - x1
        dy = y2 - y1
        return CadResponse(ok=True, data={"bridge_mode": "mock", "distance": (dx * dx + dy * dy) ** 0.5}, request_id=str(uuid.uuid4()))

    async def measure_entity(self, *, entity_id: str, kind: str) -> CadResponse:
        """执行测量、实体相关逻辑。"""
        
        miss = self._entity_missing(entity_id)
        if miss is not None:
            return miss
        v = 0.0
        if kind == "length":
            v = 100.0
        if kind == "area":
            v = 2500.0
        return CadResponse(ok=True, data={"bridge_mode": "mock", "entity_id": entity_id, "kind": kind, "value": v}, request_id=str(uuid.uuid4()))

    async def get_active_document(self) -> CadResponse:
        """获取文档相关逻辑。"""
        
        return CadResponse(ok=True, data={"bridge_mode": "mock", "document": {"id": "doc-1", "name": "mock.dwg", "path": "mock/mock.dwg"}}, request_id=str(uuid.uuid4()))

    async def activate_document(self, *, name: str | None = None, path: str | None = None) -> CadResponse:
        """执行文档相关逻辑。"""
        
        return CadResponse(ok=True, data={"bridge_mode": "mock", "activated": True, "name": name, "path": path}, request_id=str(uuid.uuid4()))

    async def new_document(self, *, template: str | None = None) -> CadResponse:
        """执行文档相关逻辑。"""
        
        return CadResponse(ok=True, data={"bridge_mode": "mock", "created": True, "template": template, "document": {"id": "doc-2", "name": "new.dwg"}}, request_id=str(uuid.uuid4()))

    async def save_document(self) -> CadResponse:
        """保存文档相关逻辑。"""
        
        return CadResponse(ok=True, data={"bridge_mode": "mock", "saved": True}, request_id=str(uuid.uuid4()))

    async def save_document_as(self, *, output_path: str) -> CadResponse:
        """保存文档相关逻辑。"""
        
        low = str(output_path or "").lower()
        if not low.endswith(".dwg"):
            ext = "." + low.rsplit(".", 1)[-1] if "." in low.rsplit("/", 1)[-1] else "（无扩展名）"
            return CadResponse(
                ok=False,
                data={"bridge_mode": "mock", "backend": "mock", "output_path": output_path, "error": "output_path 必须以 .dwg 结尾，收到 " + ext},
                request_id=str(uuid.uuid4()),
            )
        return CadResponse(
            ok=True,
            data={"bridge_mode": "mock", "saved_as": True, "output_path": output_path, "overwrote": os.path.exists(output_path)},
            request_id=str(uuid.uuid4()),
        )

    async def close_document(self, *, save_changes: bool | None = None) -> CadResponse:
        """执行文档相关逻辑。"""
        
        return CadResponse(ok=True, data={"bridge_mode": "mock", "closed": True, "save_changes": save_changes}, request_id=str(uuid.uuid4()))

    async def list_layouts(self) -> CadResponse:
        """列出list_layouts相关逻辑。"""
        
        return CadResponse(ok=True, data={"bridge_mode": "mock", "layouts": ["Model", "Layout1"]}, request_id=str(uuid.uuid4()))

    async def set_current_layout(self, *, name: str) -> CadResponse:
        """设置set_current_layout相关逻辑。"""
        
        return CadResponse(ok=True, data={"bridge_mode": "mock", "current_layout": name}, request_id=str(uuid.uuid4()))

    async def batch(self, *, atomic: bool, ops: list[dict[str, object]]) -> CadResponse:
        """执行batch相关逻辑。"""
        
        return CadResponse(
            ok=True,
            data={"bridge_mode": "mock", "atomic": atomic, "results": [{"ok": True, "tool": op.get("tool"), "data": op.get("arguments")} for op in ops]},
            request_id=str(uuid.uuid4()),
        )

    async def undo(self, *, steps: int | None = None) -> CadResponse:
        """执行undo相关逻辑。"""
        
        # 和两份插件同一口径：命令只是排队，不能说已经撤销了
        return CadResponse(ok=True, data={"bridge_mode": "mock", "undo": True, "applied": "queued", "steps": steps or 1}, request_id=str(uuid.uuid4()))

    async def redo(self, *, steps: int | None = None) -> CadResponse:
        """执行redo相关逻辑。"""
        
        return CadResponse(ok=True, data={"bridge_mode": "mock", "redo": True, "applied": "queued", "steps": steps or 1}, request_id=str(uuid.uuid4()))

    async def draw_line(self, *, x1: float, y1: float, x2: float, y2: float, layer: str | None = None) -> CadResponse:
        """绘制draw_line相关逻辑。"""
        
        return CadResponse(
            ok=True,
            data={
                "bridge_mode": "mock",
                "entity_id": self._new_entity_id("LINE", layer),
                "entity": {"type": "LINE", "from": [x1, y1], "to": [x2, y2], "layer": layer},
            },
            request_id=str(uuid.uuid4()),
        )

    async def draw_polyline(self, *, points: list[tuple[float, float, float]], closed: bool = False, layer: str | None = None) -> CadResponse:
        """绘制draw_polyline相关逻辑。"""
        
        return CadResponse(
            ok=True,
            data={
                "bridge_mode": "mock",
                "entity_id": self._new_entity_id("LWPOLYLINE", layer),
                "entity": {"type": "LWPOLYLINE", "points": [[x, y, b] for x, y, b in points], "closed": bool(closed), "layer": layer},
            },
            request_id=str(uuid.uuid4()),
        )

    async def draw_circle(self, *, center_x: float, center_y: float, radius: float, layer: str | None = None) -> CadResponse:
        """绘制draw_circle相关逻辑。"""
        
        return CadResponse(
            ok=True,
            data={
                "bridge_mode": "mock",
                "entity_id": self._new_entity_id("CIRCLE", layer),
                "entity": {"type": "CIRCLE", "center": [center_x, center_y], "radius": radius, "layer": layer},
            },
            request_id=str(uuid.uuid4()),
        )

    async def draw_rectangle(
        self,
        *,
        x: float,
        y: float,
        width: float,
        height: float,
        rotation_deg: float = 0.0,
        layer: str | None = None,
    ) -> CadResponse:
        """绘制draw_rectangle相关逻辑。"""
        
        return CadResponse(
            ok=True,
            data={
                "bridge_mode": "mock",
                "entity_id": self._new_entity_id("LWPOLYLINE", layer),
                "entity": {"type": "LWPOLYLINE", "kind": "rectangle", "x": x, "y": y, "width": width, "height": height, "rotation_deg": rotation_deg, "layer": layer},
            },
            request_id=str(uuid.uuid4()),
        )

    async def draw_arc(
        self,
        *,
        center_x: float,
        center_y: float,
        radius: float,
        start_angle_deg: float,
        end_angle_deg: float,
        layer: str | None = None,
    ) -> CadResponse:
        """绘制draw_arc相关逻辑。"""
        
        return CadResponse(
            ok=True,
            data={
                "bridge_mode": "mock",
                "entity_id": self._new_entity_id("ARC", layer),
                "entity": {"type": "ARC", "center": [center_x, center_y], "radius": radius, "start_angle_deg": start_angle_deg, "end_angle_deg": end_angle_deg, "layer": layer},
            },
            request_id=str(uuid.uuid4()),
        )

    async def add_text(
        self,
        *,
        x: float | None,
        y: float | None,
        text: str,
        height: float,
        rotation_deg: float = 0.0,
        layer: str | None = None,
        style: str | None = None,
        align: str | None = None,
        on_entity_id: str | None = None,
    ) -> CadResponse:
        """添加文字相关逻辑。"""
        
        # 与插件同语义：锚到对象中心时按台账里的 bounds 算中点；句柄不存在/没有几何就回失败，
        # 并且**不建实体**——假件悄悄画成功，门就永远验不到真机那条失败分支
        position_from = "arguments"
        anchor = ""
        pos: list[Any] = [x, y]
        if on_entity_id and str(on_entity_id).strip():
            anchor = str(on_entity_id).strip()
            ent = self._entities.get(anchor)
            if ent is None:
                return self._missing("entity_id", f"entity not found: {anchor}", entity_id=anchor)
            b = ent.get("bounds") or {}
            mn, mx = b.get("min"), b.get("max")
            if not isinstance(mn, (list, tuple)) or not isinstance(mx, (list, tuple)) \
                    or len(mn) < 2 or len(mx) < 2:
                return CadResponse(
                    ok=False,
                    data={"bridge_mode": "mock", "entity_id": anchor,
                          "error": f"entity has no geometric extents: {anchor}"},
                    request_id=str(uuid.uuid4()),
                )
            pos = [(float(mn[0]) + float(mx[0])) / 2.0, (float(mn[1]) + float(mx[1])) / 2.0]
            position_from = "entity_center"
            if align is None or not str(align).strip():
                align = "center"
        # 与插件同语义：没给 align 就是 left，并把生效值回显，调用方才看得见锚点口径
        align_applied = align.strip().lower() if align is not None and align.strip().lower() in ("left", "center") else "left"
        return CadResponse(
            ok=True,
            data={
                "bridge_mode": "mock",
                "entity_id": self._new_entity_id("TEXT", layer, text=text),
                "position": pos,
                "entity": {"type": "TEXT", "at": pos, "text": text, "height": height, "rotation_deg": rotation_deg,
                           "layer": layer, "style": style, "align_applied": align_applied,
                           "position_from": position_from, "anchor_entity_id": anchor},
            },
            request_id=str(uuid.uuid4()),
        )

    async def add_dimension(
        self,
        *,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        offset: float,
        mode: str = "aligned",
        text_height: float | None = None,
        layer: str | None = None,
    ) -> CadResponse:
        """添加标注相关逻辑。"""
        
        return CadResponse(
            ok=True,
            data={
                "bridge_mode": "mock",
                "entity_id": self._new_entity_id("DIMENSION", layer),
                "entity": {"type": "DIMENSION", "mode": mode, "p1": [x1, y1], "p2": [x2, y2], "offset": offset, "text_height": text_height, "layer": layer},
            },
            request_id=str(uuid.uuid4()),
        )

    async def zoom_extents(self) -> CadResponse:
        """缩放zoom_extents相关逻辑。"""
        
        return CadResponse(ok=True, data={"bridge_mode": "mock", "view": "extents", "applied": "queued"}, request_id=str(uuid.uuid4()))

    async def export_pdf(self, *, output_path: str, layout: str | None = None) -> CadResponse:
        """导出导出相关逻辑。"""
        
        return CadResponse(ok=True, data={"bridge_mode": "mock", "output_path": output_path, "layout": layout, "generated": False}, request_id=str(uuid.uuid4()))

    async def delete_entity(self, *, entity_id: str) -> CadResponse:
        """删除实体相关逻辑。"""
        
        miss = self._entity_missing(entity_id)
        if miss is not None:
            return miss
        self._entities.pop(entity_id, None)
        return CadResponse(ok=True, data={"bridge_mode": "mock", "entity_id": entity_id, "deleted": True}, request_id=str(uuid.uuid4()))

    async def move_entity(self, *, entity_id: str, dx: float, dy: float) -> CadResponse:
        """执行实体相关逻辑。"""
        
        miss = self._entity_missing(entity_id)
        if miss is not None:
            return miss
        return CadResponse(ok=True, data={"bridge_mode": "mock", "entity_id": entity_id, "dx": dx, "dy": dy, "changed": True}, request_id=str(uuid.uuid4()))

    async def rotate_entity(self, *, entity_id: str, base_x: float, base_y: float, angle_deg: float) -> CadResponse:
        """执行实体相关逻辑。"""
        
        miss = self._entity_missing(entity_id)
        if miss is not None:
            return miss
        return CadResponse(
            ok=True,
            data={"bridge_mode": "mock", "entity_id": entity_id, "base": [base_x, base_y], "angle_deg": angle_deg, "changed": True},
            request_id=str(uuid.uuid4()),
        )

    async def copy_entity(self, *, entity_id: str, dx: float, dy: float) -> CadResponse:
        """执行实体相关逻辑。"""
        
        miss = self._entity_missing(entity_id)
        if miss is not None:
            return miss
        new_id = self._new_entity_id(str(self._entities[entity_id].get("type") or "UNKNOWN"), self._entities[entity_id].get("layer"))
        return CadResponse(ok=True, data={"bridge_mode": "mock", "source_entity_id": entity_id, "entity_id": new_id, "dx": dx, "dy": dy}, request_id=str(uuid.uuid4()))

    async def list_layers(self) -> CadResponse:
        """列出图层相关逻辑。"""
        
        return CadResponse(
            ok=True,
            data={
                "bridge_mode": "mock",
                "layers": [
                    {"name": name, **props}
                    for name, props in self._layers.items()
                ],
            },
            request_id=str(uuid.uuid4()),
        )

    async def create_layer(self, *, name: str, color_aci: int | None = None, linetype: str | None = None) -> CadResponse:
        """创建图层相关逻辑。"""
        
        if name in self._layers:
            # 和插件同口径：create 不能顺手变成 update
            return CadResponse(
                ok=True,
                data={
                    "bridge_mode": "mock",
                    "created": False,
                    "existed": True,
                    "name": name,
                    "message": "图层已存在，未做任何修改；要改颜色/线型请用 set_layer_props",
                },
                request_id=str(uuid.uuid4()),
            )
        self._layers[name] = {"color_aci": color_aci, "linetype": linetype, "is_off": False, "is_frozen": False}
        return CadResponse(ok=True, data={"bridge_mode": "mock", "layer": {"name": name, "color_aci": color_aci, "linetype": linetype}, "created": True}, request_id=str(uuid.uuid4()))

    async def set_current_layer(self, *, name: str) -> CadResponse:
        """设置图层相关逻辑。"""
        
        miss = self._layer_missing(name)
        if miss is not None:
            return miss
        self._current_layer = name
        return CadResponse(ok=True, data={"bridge_mode": "mock", "current_layer": name}, request_id=str(uuid.uuid4()))

    async def set_layer_props(self, *, name: str, color_aci: int | None = None, linetype: str | None = None) -> CadResponse:
        """设置图层相关逻辑。"""
        
        miss = self._layer_missing(name)
        if miss is not None:
            return miss
        props = self._layers[name]
        if color_aci is not None:
            props["color_aci"] = color_aci
        if linetype is not None:
            props["linetype"] = linetype
        return CadResponse(ok=True, data={"bridge_mode": "mock", "layer": {"name": name, "color_aci": props.get("color_aci"), "linetype": props.get("linetype")}, "changed": True}, request_id=str(uuid.uuid4()))

    async def set_entity_layer(self, *, entity_id: str, layer: str) -> CadResponse:
        """设置实体、图层相关逻辑。"""
        
        miss = self._entity_missing(entity_id)
        if miss is not None:
            return miss
        miss = self._layer_missing(layer)
        if miss is not None:
            return miss
        self._entities[entity_id]["layer"] = layer
        return CadResponse(ok=True, data={"bridge_mode": "mock", "entity_id": entity_id, "layer": layer, "changed": True}, request_id=str(uuid.uuid4()))

    async def list_blocks(self) -> CadResponse:
        """列出块相关逻辑。"""
        
        return CadResponse(ok=True, data={"bridge_mode": "mock", "blocks": ["TitleBlock", "A3_FRAME"] + list(self._created_blocks.keys())}, request_id=str(uuid.uuid4()))

    async def create_block(
        self,
        *,
        block_name: str,
        base_x: float,
        base_y: float,
        entity_ids: list[str],
        erase_source: bool = False,
    ) -> CadResponse:
        """执行块相关逻辑。"""
        
        if not block_name or not str(block_name).strip():
            return CadResponse(ok=False, data={"bridge_mode": "mock", "ok": False, "error": "block_name required"}, request_id=str(uuid.uuid4()))
        if not entity_ids:
            return CadResponse(ok=False, data={"bridge_mode": "mock", "ok": False, "error": "entity_ids required"}, request_id=str(uuid.uuid4()))
        for eid in entity_ids:
            miss = self._entity_missing(eid)
            if miss is not None:
                return miss
        if str(block_name).strip() in self._created_blocks or str(block_name).strip() in self._blocks:
            return CadResponse(ok=False, data={"bridge_mode": "mock", "ok": False, "error": f"block already exists: {block_name}"}, request_id=str(uuid.uuid4()))
        self._created_blocks[str(block_name).strip()] = list(entity_ids)
        self._blocks.add(str(block_name).strip())
        if erase_source:
            for eid in entity_ids:
                self._entities.pop(eid, None)
        return CadResponse(
            ok=True,
            data={
                "bridge_mode": "mock",
                "block_name": str(block_name).strip(),
                "entity_count": len(entity_ids),
                "erased_source": bool(erase_source),
                "base_point": [base_x, base_y],
            },
            request_id=str(uuid.uuid4()),
        )

    async def get_block_definition(
        self,
        *,
        block_name: str,
        depth: int | None = None,
        include_geometry: bool | None = None,
        max_entities: int | None = None,
    ) -> CadResponse:
        """获取块相关逻辑。"""
        
        miss = self._block_missing(str(block_name).strip())
        if miss is not None:
            return miss
        cap = int(max_entities) if (max_entities is not None and int(max_entities) > 0) else _NO_LIMIT
        # 语料故意给 3 个成员：只有 1 个的话 max_entities=1 也触发不了上限，门会假绿
        stub = [
            {
                "def_entity_id": f"MOCK-B{i}",
                "type": "LINE",
                "layer": "0",
                "props": {},
                "geometry": {"from": [0, 0], "to": [10, 0]} if include_geometry else None,
                "block_path": [block_name],
            }
            for i in range(1, 4)
        ]
        page = stub[:cap]
        has_more = len(stub) > cap
        return CadResponse(
            ok=True,
            data={
                "bridge_mode": "mock",
                "backend": "mock",
                "block": {"name": block_name, "is_xref": False, "xref_path": None},
                "entities": page,
                "returned": len(page),
                "max_entities": _echo_cap(cap),
                "truncated": has_more,
                "has_more": has_more,
                "depth_capped": False,
            },
            request_id=str(uuid.uuid4()),
        )

    async def expand_block_reference(
        self,
        *,
        entity_id: str,
        depth: int | None = None,
        include_geometry: bool | None = None,
        max_entities: int | None = None,
        include_local: bool | None = None,
        include_wcs: bool | None = None,
    ) -> CadResponse:
        """展开块相关逻辑。"""
        
        miss = self._entity_missing(entity_id)
        if miss is not None:
            return miss
        ent = self._entities[entity_id]
        if str(ent.get("type") or "") != "INSERT":
            return self._missing("entity_id", "entity is not a block reference", entity_id=entity_id)
        children: list[dict[str, Any]] = []
        for i in range(1, 4):
            child: dict[str, Any] = {"def_entity_id": f"MOCK-B{i}", "type": "LINE", "layer": "0", "props": {}, "block_path": [str(ent.get("block_name") or "TitleBlock")]}
            if include_local is None or include_local:
                child["local_geometry"] = {"from": [0, 0], "to": [10, 0]}
            if include_wcs is None or include_wcs:
                child["wcs_geometry"] = {"from": [100, 100], "to": [110, 100]}
            children.append(child)
        cap = int(max_entities) if (max_entities is not None and int(max_entities) > 0) else _NO_LIMIT
        page = children[:cap]
        has_more = len(children) > cap
        return CadResponse(
            ok=True,
            data={
                "bridge_mode": "mock",
                "backend": "mock",
                "block_name": str(ent.get("block_name") or "TitleBlock"),
                "instance_transform": {"matrix4x4": [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], "translation": [100, 100, 0], "rotation_deg": 0.0, "scale": [1.0, 1.0, 1.0]},
                "children": page,
                "returned": len(page),
                "max_entities": _echo_cap(cap),
                "truncated": has_more,
                "has_more": has_more,
                "depth_capped": False,
            },
            request_id=str(uuid.uuid4()),
        )

    async def insert_block(
        self,
        *,
        block_name: str,
        x: float,
        y: float,
        scale: float = 1.0,
        rotation_deg: float = 0.0,
        layer: str | None = None,
    ) -> CadResponse:
        """执行块相关逻辑。"""
        
        miss = self._block_missing(str(block_name).strip())
        if miss is not None:
            return miss
        return CadResponse(
            ok=True,
            data={
                "bridge_mode": "mock",
                "entity_id": self._new_entity_id("INSERT", layer, block_name=str(block_name).strip()),
                "entity": {"type": "INSERT", "block_name": block_name, "at": [x, y], "scale": scale, "rotation_deg": rotation_deg, "layer": layer},
            },
            request_id=str(uuid.uuid4()),
        )

    async def hatch(
        self,
        *,
        boundary_entity_id: str,
        pattern: str,
        scale: float = 1.0,
        angle_deg: float = 0.0,
        color_aci: int | None = None,
        layer: str | None = None,
    ) -> CadResponse:
        """执行hatch相关逻辑。"""
        
        miss = self._entity_missing(boundary_entity_id)
        if miss is not None:
            return miss
        return CadResponse(
            ok=True,
            data={
                "bridge_mode": "mock",
                "entity_id": self._new_entity_id("HATCH", layer),
                "hatch": {"boundary_entity_id": boundary_entity_id, "pattern": pattern, "scale": scale, "angle_deg": angle_deg, "color_aci": color_aci, "layer": layer},
            },
            request_id=str(uuid.uuid4()),
        )

    async def fillet_lines(self, *, line1_entity_id: str, line2_entity_id: str, radius: float, trim: bool = True) -> CadResponse:
        """执行fillet_lines相关逻辑。"""
        
        for lid in (line1_entity_id, line2_entity_id):
            miss = self._entity_missing(lid)
            if miss is not None:
                return miss
        return CadResponse(
            ok=True,
            data={"bridge_mode": "mock", "entity_id": self._new_entity_id("ARC"), "kind": "FILLET", "radius": radius, "trim": trim, "modified_lines": [line1_entity_id, line2_entity_id]},
            request_id=str(uuid.uuid4()),
        )

    async def chamfer_lines(self, *, line1_entity_id: str, line2_entity_id: str, d1: float, d2: float, trim: bool = True) -> CadResponse:
        """执行chamfer_lines相关逻辑。"""
        
        for lid in (line1_entity_id, line2_entity_id):
            miss = self._entity_missing(lid)
            if miss is not None:
                return miss
        return CadResponse(
            ok=True,
            data={"bridge_mode": "mock", "entity_id": self._new_entity_id("LINE"), "kind": "CHAMFER", "d1": d1, "d2": d2, "trim": trim, "modified_lines": [line1_entity_id, line2_entity_id]},
            request_id=str(uuid.uuid4()),
        )

    async def list_linetypes(self) -> CadResponse:
        """列出list_linetypes相关逻辑。"""
        
        return CadResponse(ok=True, data={"bridge_mode": "mock", "backend": "mock", "supported": True, "items": ["ByLayer", "Continuous"]}, request_id=str(uuid.uuid4()))

    async def list_text_styles(self) -> CadResponse:
        """列出文字相关逻辑。"""
        
        return CadResponse(ok=True, data={"bridge_mode": "mock", "backend": "mock", "supported": True, "items": ["Standard"]}, request_id=str(uuid.uuid4()))

    async def list_dim_styles(self) -> CadResponse:
        """列出list_dim_styles相关逻辑。"""
        
        return CadResponse(ok=True, data={"bridge_mode": "mock", "backend": "mock", "supported": True, "items": ["Standard"]}, request_id=str(uuid.uuid4()))

    async def get_document_summary(self) -> CadResponse:
        """获取文档相关逻辑。"""
        
        # 计数和包围盒都从台账现算，不能继续报写死的 2 个实体 / 0-100 那圈假范围
        known = [e["bounds"] for e in self._entities.values() if isinstance(e.get("bounds"), dict)]
        mins = [b["min"] for b in known if isinstance(b.get("min"), (list, tuple)) and len(b["min"]) >= 2]
        maxs = [b["max"] for b in known if isinstance(b.get("max"), (list, tuple)) and len(b["max"]) >= 2]
        bounds = None
        if mins and maxs:
            bounds = {
                "min": [min(m[0] for m in mins), min(m[1] for m in mins)],
                "max": [max(m[0] for m in maxs), max(m[1] for m in maxs)],
            }
        data: dict[str, Any] = {
            "bridge_mode": "mock",
            "backend": "mock",
            "supported": True,
            "document": {"name": "mock.dwg", "active": True},
            "counts": {"entities": len(self._entities), "layers": len(self._layers), "blocks": len(self._blocks)},
            "bounds": bounds,
        }
        if bounds is not None and len(known) < len(self._entities):
            data["bounds_partial"] = True
            data["bounds_note"] = f"台账里只有 {len(known)}/{len(self._entities)} 个实体带包围盒，其余没记几何"
        return CadResponse(ok=True, data=data, request_id=str(uuid.uuid4()))

    async def get_document_tree(self, *, max_nodes: int | None = None) -> CadResponse:
        """获取文档相关逻辑。

        封顶语义与两份 C# 插件对齐：默认 500、硬顶 2000，到上限就停止遍历，
        并把 `nodes` / `max_nodes` / `truncated` / `has_more` 一起说清楚（这条没有游标）。
        """

        corpus = [{"entity_id": f"MOCK-{i}", "label": f"Line-{i}"} for i in range(1, 7)]
        cap = int(max_nodes) if (max_nodes is not None and int(max_nodes) > 0) else _NO_LIMIT
        taken = corpus[:cap]
        has_more = len(taken) < len(corpus)
        return CadResponse(
            ok=True,
            data={
                "bridge_mode": "mock",
                "backend": "mock",
                "supported": True,
                "tree": {
                    "label": "mock.dwg",
                    "children": [{"label": "Model", "children": list(taken)}],
                },
                "nodes": len(taken),
                "max_nodes": _echo_cap(cap),
                "truncated": has_more,
                "has_more": has_more,
            },
            request_id=str(uuid.uuid4()),
        )

    async def get_layout_info(self, *, name: str | None = None) -> CadResponse:
        """获取get_layout_info相关逻辑。"""
        
        return CadResponse(ok=True, data={"bridge_mode": "mock", "backend": "mock", "supported": True, "layout": name or "Model"}, request_id=str(uuid.uuid4()))
