"""模块功能封装。"""

from __future__ import annotations

import re
from typing import Any

try:
    import FreeCAD as App
except Exception:
    App = None


def _err(msg: str) -> dict[str, Any]:
    """执行_err相关逻辑。"""
    
    return {"ok": False, "error": msg}

# GET 的 query string 过来的是字符串：bool("False") 是 True，显式传 false 会被读成 true。
# 缺省（不带这个参数）仍然按 False，与今天一致；只有显式写下来时才认。
_TRUE_WORDS = ("1", "true", "yes", "on")
# 用一个足够大的数当"不限"，是为了让所有比较语句保持原样、不必再加 None 分支。
_NO_LIMIT = 1 << 62


def _echo_cap(v: Any) -> Any:
    """回显生效上限：不限时给 null，而不是把 4611686018427387904 甩到界面上。"""

    try:
        return None if int(v) >= _NO_LIMIT else int(v)
    except Exception:
        return None


def _flag(v: Any) -> bool:
    """执行_flag相关逻辑。"""

    if isinstance(v, bool):
        return v
    if v is None:
        return False
    return str(v).strip().lower() in _TRUE_WORDS

def _bounds_from_obj(obj: Any) -> dict[str, Any] | None:
    """执行_bounds_from_obj相关逻辑。"""
    
    try:
        shape = getattr(obj, "Shape", None)
        if shape is None:
            return None
        bb = shape.BoundBox
        return {"min": [float(bb.XMin), float(bb.YMin)], "max": [float(bb.XMax), float(bb.YMax)]}
    except Exception:
        return None

def _shape_stats(obj: Any) -> dict[str, Any] | None:
    """执行_shape_stats相关逻辑。"""
    
    try:
        shape = getattr(obj, "Shape", None)
        if shape is None:
            return None
        return {
            "shape_type": getattr(shape, "ShapeType", None),
            "solids": len(getattr(shape, "Solids", []) or []),
            "faces": len(getattr(shape, "Faces", []) or []),
            "edges": len(getattr(shape, "Edges", []) or []),
            "vertices": len(getattr(shape, "Vertexes", []) or []),
            "bounds": _bounds_from_obj(obj),
        }
    except Exception:
        return None


def _props(obj: Any) -> dict[str, Any]:
    """执行_props相关逻辑。"""
    
    out: dict[str, Any] = {}
    out["name"] = getattr(obj, "Name", None)
    out["label"] = getattr(obj, "Label", None)
    out["type"] = getattr(obj, "TypeId", None)
    try:
        p = getattr(obj, "Placement", None)
        if p is not None:
            b = p.Base
            out["placement_base"] = [float(b.x), float(b.y), float(b.z)]
    except Exception:
        pass
    try:
        vo = getattr(obj, "ViewObject", None)
        if vo is not None:
            out["visible"] = bool(getattr(vo, "Visibility", True))
    except Exception:
        pass
    return out


# 本工作台真正能应答的 MCP 工具；服务端 /health 会拿它去收窄 tools/list，
# 没列进来的（画图/改图层/导出 PDF/布局/块定义/样式）在 freecad 档里根本不会出现，
# 而不是被调出来再 404。
SUPPORTED_TOOLS = [
    "cad.ping",
    "cad.list_documents",
    "cad.get_active_document",
    "cad.get_drawing_info",
    "cad.list_entities",
    "cad.get_entity",
    "cad.search_text",
    "cad.get_document_summary",
    "cad.get_document_tree",
    "cad.list_blocks",
    "cad.select_by_window",
    "cad.measure_distance",
    "cad.measure_area",
    "cad.measure_polyline_length",
    "cad.new_document",
    "cad.activate_document",
    "cad.save_document",
    "cad.save_document_as",
    "cad.close_document",
    "cad.draw_line",
    "cad.draw_circle",
    "cad.draw_arc",
    "cad.draw_rectangle",
    "cad.draw_polyline",
    "cad.add_text",
    "cad.delete_entity",
    "cad.move_entity",
    "cad.rotate_entity",
    "cad.copy_entity",
    "cad.insert_block",
    "cad.batch",
    "cad.undo",
    "cad.redo",
]

# 明确不支持的：列在这里是给自己看的对照表，门会断言它们绝不能出现在 SUPPORTED_TOOLS 里
NOT_SUPPORTED_TOOLS = [
    "cad.add_dimension",
    "cad.hatch",
    "cad.create_block",
    "cad.fillet_lines",
    "cad.chamfer_lines",
    "cad.set_entity_layer",
    "cad.list_layers",
    "cad.create_layer",
    "cad.set_current_layer",
    "cad.set_layer_props",
    "cad.list_layouts",
    "cad.get_layout_info",
    "cad.set_current_layout",
    "cad.zoom_extents",
    "cad.export_pdf",
    "cad.get_block_definition",
    "cad.expand_block_reference",
    "cad.list_linetypes",
    "cad.list_text_styles",
    "cad.list_dim_styles",
]


def health() -> dict[str, Any]:
    """执行health相关逻辑。"""
    
    if App is None:
        return _err("FreeCAD module not available")
    doc = getattr(App, "ActiveDocument", None)
    doc_name = getattr(doc, "Name", None) if doc is not None else None
 
    from CadMcpWorkbench import startup
    from CadMcpWorkbench.server import routes

    return {
        "ok": True,
        "capabilities": SUPPORTED_TOOLS,
        "data": {
            "backend": "freecad",
            "supported": True,
            "active_document": doc_name,
            "main_thread_drain": routes._drain_enabled(),
            "queue_depth": routes.queue_depth(),
            # 大于 1 就是同一个 routes 被加载成了两份：InitGui 在一份上开开关、
            # HTTP 服务在另一份上读开关，永远读不到。别再让人靠抓栈反推这件事。
            "routes_copies": routes.loaded_copies(),
            # 装配走到哪一步：install 有没有跑、定时器有没有真装上、最后一次失败原因
            "startup": startup.diag(),
        },
    }


def list_documents() -> dict[str, Any]:
    """列出list_documents相关逻辑。"""
    
    if App is None:
        return _err("FreeCAD module not available")
    docs = getattr(App, "listDocuments", None)
    if not callable(docs):
        return _err("FreeCAD.listDocuments not available")
    all_docs = docs() or {}
    active = getattr(getattr(App, "ActiveDocument", None), "Name", None)
    items: list[dict[str, Any]] = []
    for name, doc in all_docs.items():
        items.append({"name": name, "active": name == active})
    return {"ok": True, "data": {"backend": "freecad", "supported": True, "documents": items}}

def get_active_document() -> dict[str, Any]:
    """获取文档相关逻辑。"""
    
    if App is None:
        return _err("FreeCAD module not available")
    doc = getattr(App, "ActiveDocument", None)
    if doc is None:
        return _err("No active document")
    return {"ok": True, "data": {"backend": "freecad", "supported": True, "document": {"name": doc.Name, "label": getattr(doc, "Label", None)}}}


# units_code 与 AutoCAD 的 INSUNITS 数值码对齐（4=毫米、5=厘米、6=米、1=英寸、2=英尺），
# 三端共用一张表，消费方不必按后端分支。认不出的单位系统给 None，不猜。
_UNIT_SYSTEM_TO_INSUNITS = {
    "mmgs": 4,
    "millimeters": 4,
    "cmgs": 5,
    "centimeters": 5,
    "mks": 6,
    "meters": 6,
    "inches": 1,
    "decimalfeet": 2,
    "feet": 2,
    "ussurveyfeet": 2,
}


def _units_code(unit_system: Any) -> int | None:
    """执行_units_code相关逻辑。"""

    if not unit_system:
        return None
    key = str(unit_system).strip().lower().replace(" ", "").replace("-", "")
    return _UNIT_SYSTEM_TO_INSUNITS.get(key)


def get_drawing_info() -> dict[str, Any]:
    """获取get_drawing_info相关逻辑。"""
    
    if App is None:
        return _err("FreeCAD module not available")
    doc = getattr(App, "ActiveDocument", None)
    if doc is None:
        return _err("No active document")
    unit_system = getattr(doc, "UnitSystem", None)
    return {"ok": True, "data": {"backend": "freecad", "supported": True, "units": unit_system, "units_code": _units_code(unit_system), "layout": None, "document": {"name": doc.Name}}}


def list_entities(params: dict[str, Any]) -> dict[str, Any]:
    """列出实体相关逻辑。"""
    
    if App is None:
        return _err("FreeCAD module not available")
    doc = getattr(App, "ActiveDocument", None)
    if doc is None:
        return _err("No active document")
    objs = list(getattr(doc, "Objects", []) or [])
    type_filter = params.get("type")
    name_regex = params.get("name_regex")
    include_props = bool(params.get("include_props") or False)
    limit = params.get("limit")
    offset = params.get("offset")
    include_total = _flag(params.get("include_total"))
    include_stats = bool(params.get("include_stats") or False)
    space = params.get("space")
    layer_filter = params.get("layer")
    if str(layer_filter or "").strip():
        # 读进来不用最坏：调用方以为过滤生效，拿到的是整张图纸
        return _err("layer filter is not supported by FreeCAD (no ACI layer table); 请改用 type/name_regex/bounds 过滤")
    min_x = params.get("min_x")
    min_y = params.get("min_y")
    max_x = params.get("max_x")
    max_y = params.get("max_y")
    has_bounds = min_x is not None and min_y is not None and max_x is not None and max_y is not None
    re_obj = None
    if name_regex:
        try:
            re_obj = re.compile(str(name_regex), re.I)
        except Exception:
            re_obj = None
    out: list[dict[str, Any]] = []
    total = 0
    by_type: dict[str, int] = {}
    filtered: list[Any] = []
    for obj in objs:
        t = getattr(obj, "TypeId", None)
        if type_filter and t and str(t).lower() != str(type_filter).lower():
            continue
        label = getattr(obj, "Label", None)
        name = getattr(obj, "Name", None)
        if re_obj is not None and not re_obj.search(f"{name} {label} {t}"):
            continue
        b = _bounds_from_obj(obj)
        if has_bounds:
            if b is None:
                continue
            if b["max"][0] < float(min_x) or b["min"][0] > float(max_x) or b["max"][1] < float(min_y) or b["min"][1] > float(max_y):
                continue
        filtered.append(obj)

    if offset is None:
        offset = 0
    try:
        offset = int(offset)
        if offset < 0:
            offset = 0
    except Exception:
        offset = 0
    if limit is None:
        limit = _NO_LIMIT
    # 取数不设限制：不传就是全量，传了按这个数分页
    try:
        limit = int(limit)
        if limit <= 0:
            limit = _NO_LIMIT
    except Exception:
        limit = _NO_LIMIT

    for obj in filtered:
        total += 1
        if include_stats:
            t = str(getattr(obj, "TypeId", "") or "")
            by_type[t] = by_type.get(t, 0) + 1

    page = filtered[offset : offset + limit]
    for obj in page:
        t = getattr(obj, "TypeId", None)
        label = getattr(obj, "Label", None)
        name = getattr(obj, "Name", None)
        b = _bounds_from_obj(obj)
        item: dict[str, Any] = {"entity_id": name, "type": t, "layer": None, "name": name, "label": label, "bounds": b}
        if include_props:
            item["props"] = _props(obj)
        out.append(item)

    stats = {"by_type": by_type} if include_stats else None
    # FreeCAD 的对象表是内存里的列表，整个 filtered 已经遍历完了，所以总数给得起（truncated 恒 false 是真话）；
    # AutoCAD/中望 到上限就不再打开实体，那边只能保守报 truncated 且不给总数
    returned = len(out)
    has_more = offset + returned < total
    return {
        "ok": True,
        "data": {
            "backend": "freecad",
            "supported": True,
            "entities": out,
            "returned": returned,
            "limit": _echo_cap(limit),
            "offset": offset,
            "truncated": False,
            "has_more": has_more,
            "next_offset": (offset + returned) if has_more else None,
            "total": total,
            "stats": stats,
            "layer_note": "FreeCAD 没有 ACI 图层表：layer 恒为 null，stats 也不给 by_layer",
            "filters": {"type": type_filter, "layer": layer_filter, "space": space, "name_regex": name_regex, "include_props": include_props},
        },
    }


def get_entities(body: dict[str, Any]) -> dict[str, Any]:
    """获取实体相关逻辑。"""
    
    if App is None:
        return _err("FreeCAD module not available")
    doc = getattr(App, "ActiveDocument", None)
    if doc is None:
        return _err("No active document")
    ids = body.get("entity_ids") or []
    include_geometry = body.get("include_geometry")
    include_geometry = True if include_geometry is None else bool(include_geometry)
    out: list[dict[str, Any]] = []
    for eid in ids:
        name = str(eid)
        obj = doc.getObject(name) if hasattr(doc, "getObject") else None
        if obj is None:
            out.append({"ok": False, "entity_id": name, "error": "not found"})
            continue
        item: dict[str, Any] = {"ok": True, "entity_id": name, "type": getattr(obj, "TypeId", None), "layer": None, "props": _props(obj)}
        if include_geometry:
            item["geometry"] = _shape_stats(obj)
        out.append(item)
    return {"ok": True, "data": {"backend": "freecad", "supported": True, "entities": out}}


def get_document_summary() -> dict[str, Any]:
    """获取文档相关逻辑。"""
    
    if App is None:
        return _err("FreeCAD module not available")
    doc = getattr(App, "ActiveDocument", None)
    if doc is None:
        return _err("No active document")
    objs = list(getattr(doc, "Objects", []) or [])
    by_type: dict[str, int] = {}
    bb_min = None
    bb_max = None
    for obj in objs:
        t = str(getattr(obj, "TypeId", "") or "")
        by_type[t] = by_type.get(t, 0) + 1
        b = _bounds_from_obj(obj)
        if b is None:
            continue
        mn, mx = b["min"], b["max"]
        if bb_min is None:
            bb_min = list(mn)
            bb_max = list(mx)
        else:
            bb_min[0] = min(bb_min[0], mn[0])
            bb_min[1] = min(bb_min[1], mn[1])
            bb_max[0] = max(bb_max[0], mx[0])
            bb_max[1] = max(bb_max[1], mx[1])
    bounds = {"min": bb_min, "max": bb_max} if bb_min is not None else None
    return {
        "ok": True,
        "data": {"backend": "freecad", "supported": True, "document": {"name": doc.Name, "label": getattr(doc, "Label", None)}, "counts": {"objects": len(objs), "by_type": by_type}, "bounds": bounds},
    }


def get_document_tree(params: dict[str, Any] | None = None) -> dict[str, Any]:
    """获取文档相关逻辑。"""
    
    if App is None:
        return _err("FreeCAD module not available")
    doc = getattr(App, "ActiveDocument", None)
    if doc is None:
        return _err("No active document")
    objs = list(getattr(doc, "Objects", []) or [])
    group_objs: list[Any] = []
    group_names: set[str] = set()
    for obj in objs:
        if hasattr(obj, "Group"):
            try:
                grp = getattr(obj, "Group")
                if isinstance(grp, (list, tuple)):
                    group_objs.append(obj)
                    group_names.add(getattr(obj, "Name", ""))
            except Exception:
                pass
    used: set[str] = set()
    groups: list[dict[str, Any]] = []
    for g in group_objs:
        name = getattr(g, "Name", None)
        label = getattr(g, "Label", None) or name
        children: list[dict[str, Any]] = []
        try:
            for ch in getattr(g, "Group") or []:
                cid = getattr(ch, "Name", None)
                used.add(cid or "")
                children.append({"entity_id": cid, "label": getattr(ch, "Label", None) or cid, "type": getattr(ch, "TypeId", None)})
        except Exception:
            pass
        groups.append({"label": label, "entity_id": name, "children": children})
    others: list[dict[str, Any]] = []
    for obj in objs:
        oid = getattr(obj, "Name", None)
        if oid in used or oid in group_names:
            continue
        others.append({"entity_id": oid, "label": getattr(obj, "Label", None) or oid, "type": getattr(obj, "TypeId", None)})
    # 这档历史上不封顶（默认值不许由这里代做收紧），但调用方显式传了 max_nodes 就照办并说破剪过树
    cap: int | None = None
    raw_cap = (params or {}).get("max_nodes")
    if raw_cap is not None:
        try:
            cap = int(raw_cap)
        except Exception:
            cap = None
        if cap is not None:
            if cap <= 0:
                cap = None
            
    leaf_count = sum(len(g["children"]) for g in groups) + len(others)
    truncated = False
    nodes = leaf_count
    kept_groups = groups
    if cap is not None and leaf_count > cap:
        left = cap
        kept_groups = []
        for g in groups:
            if left <= 0:
                break
            take = g["children"][:left]
            left -= len(take)
            kept_groups.append({**g, "children": take})
        others = others[:max(left, 0)]
        truncated = True
        nodes = cap
    tree = {"label": getattr(doc, "Label", None) or doc.Name, "children": kept_groups + [{"label": "Objects", "children": others}]}
    return {"ok": True, "data": {"backend": "freecad", "supported": True, "tree": tree,
                                 "nodes": nodes, "max_nodes": cap, "truncated": truncated, "has_more": truncated}}


def list_linetypes() -> dict[str, Any]:
    """列出list_linetypes相关逻辑。"""
    
    return {"ok": True, "data": {"backend": "freecad", "supported": False, "reason": "FreeCAD has no ACI linetype table", "items": []}}


def list_text_styles() -> dict[str, Any]:
    """列出文字相关逻辑。"""
    
    return {"ok": True, "data": {"backend": "freecad", "supported": False, "reason": "FreeCAD text styles live on GUI-thread ViewObjects, not a style table", "items": []}}


def list_dim_styles() -> dict[str, Any]:
    """列出list_dim_styles相关逻辑。"""
    
    return {"ok": True, "data": {"backend": "freecad", "supported": False, "reason": "FreeCAD has no dimension style table equivalent", "items": []}}


def get_layout_info(name: str | None) -> dict[str, Any]:
    """获取get_layout_info相关逻辑。"""
    
    return {"ok": True, "data": {"backend": "freecad", "supported": False, "reason": "FreeCAD pages (TechDraw) are not CAD layouts", "layout": None}}


def search_text(params: dict[str, Any]) -> dict[str, Any]:
    """搜索文字相关逻辑。"""
    
    if App is None:
        return _err("FreeCAD module not available")
    doc = getattr(App, "ActiveDocument", None)
    if doc is None:
        return _err("No active document")
    q = params.get("query")
    if not q:
        return _err("query required")
    mode = params.get("mode") or "substring"
    case_sensitive = bool(params.get("case_sensitive") or False)
    include_blocks = bool(params.get("include_blocks") or False)
    max_results = params.get("max_results") or _NO_LIMIT
    try:
        max_results = int(max_results)
        if max_results <= 0:
            max_results = _NO_LIMIT
    except Exception:
        max_results = _NO_LIMIT
    # 游标与总数开关：都不传时取数行为与今天一字不变（单页上限仍是 200）
    try:
        offset = int(params.get("offset") or 0)
    except Exception:
        offset = 0
    if offset < 0:
        offset = 0
    include_total = _flag(params.get("include_total"))
    min_x = params.get("min_x")
    min_y = params.get("min_y")
    max_x = params.get("max_x")
    max_y = params.get("max_y")
    has_bounds = min_x is not None and min_y is not None and max_x is not None and max_y is not None
    re_obj = None
    if str(mode).lower() == "regex":
        try:
            flags = 0 if case_sensitive else re.I
            re_obj = re.compile(str(q), flags)
        except Exception:
            re_obj = None

    def _match(s: str) -> bool:
        """执行_match相关逻辑。"""
        
        if re_obj is not None:
            try:
                return bool(re_obj.search(s or ""))
            except Exception:
                return False
        if s is None:
            s = ""
        return (q in s) if case_sensitive else (str(q).lower() in str(s).lower())

    matches: list[dict[str, Any]] = []
    truncated = False
    matched = 0
    for obj in list(getattr(doc, "Objects", []) or []):
        if not include_total and len(matches) >= max_results:
            truncated = True
            break
        name = getattr(obj, "Name", None)
        label = getattr(obj, "Label", None)
        t = getattr(obj, "TypeId", None)
        hay = f"{name} {label} {t}"
        if not _match(hay):
            continue
        b = _bounds_from_obj(obj)
        if has_bounds:
            if b is None:
                continue
            if b["max"][0] < float(min_x) or b["min"][0] > float(max_x) or b["max"][1] < float(min_y) or b["min"][1] > float(max_y):
                continue
        pos = None
        if b is not None:
            pos = [(b["min"][0] + b["max"][0]) * 0.5, (b["min"][1] + b["max"][1]) * 0.5]
        matched += 1
        if matched <= offset:
            continue
        if len(matches) >= max_results:
            # include_total 走到这里：到上限只计数，不再进这一页
            continue
        matches.append(
            {
                "entity_id": name,
                "type": t,
                "layer": None,
                "plain_text": str(label) if label is not None else str(name),
                "position": pos,
                "rotation_deg": None,
                "height": None,
                "space": "model",
                "block_path": [str(label)] if include_blocks and hasattr(obj, "Group") else None,
            }
        )
    returned = len(matches)
    # 总数只在真的扫完整个范围（或对方就是要总数）时给得起，口径与两份 C# 插件逐字对齐
    total_known = include_total or not truncated
    has_more = (matched > offset + returned) if total_known else True
    data: dict[str, Any] = {
        "backend": "freecad",
        "supported": True,
        "matches": matches,
        "returned": returned,
        "offset": offset,
        "max_results": _echo_cap(max_results),
        "truncated": truncated,
        "has_more": has_more,
        "next_offset": (offset + returned) if has_more else None,
    }
    if total_known:
        data["total_matched"] = matched
    return {"ok": True, "data": data}


def list_blocks() -> dict[str, Any]:
    """列出块相关逻辑。"""
    
    if App is None:
        return _err("FreeCAD module not available")
    doc = getattr(App, "ActiveDocument", None)
    if doc is None:
        return _err("No active document")
    names: list[str] = []
    for obj in list(getattr(doc, "Objects", []) or []):
        if hasattr(obj, "Group"):
            try:
                grp = getattr(obj, "Group")
                if isinstance(grp, (list, tuple)):
                    names.append(getattr(obj, "Name", None) or "")
            except Exception:
                pass
    names = [n for n in names if n]
    return {"ok": True, "data": {"backend": "freecad", "supported": True, "blocks": names}}


def get_block_definition(params: dict[str, Any]) -> dict[str, Any]:
    """获取块相关逻辑。"""
    
    if App is None:
        return _err("FreeCAD module not available")
    doc = getattr(App, "ActiveDocument", None)
    if doc is None:
        return _err("No active document")
    block_name = params.get("block_name")
    if not block_name:
        return _err("block_name required")
    include_geometry = params.get("include_geometry")
    include_geometry = True if include_geometry is None else bool(include_geometry)
     
    max_entities = params.get("max_entities") or _NO_LIMIT
    try:
        max_entities = int(max_entities)
        if max_entities <= 0:
            max_entities = _NO_LIMIT
    except Exception:
        max_entities = _NO_LIMIT
    root = doc.getObject(str(block_name)) if hasattr(doc, "getObject") else None
    if root is None or not hasattr(root, "Group"):
        return {"ok": True, "data": {"backend": "freecad", "supported": False, "reason": "block concept maps to Group object in FreeCAD"}}
    ents: list[dict[str, Any]] = []
    truncated = False
    try:
        for ch in getattr(root, "Group") or []:
            if len(ents) >= max_entities:
                truncated = True
                break
            cid = getattr(ch, "Name", None)
            item: dict[str, Any] = {"def_entity_id": cid, "type": getattr(ch, "TypeId", None), "layer": None, "props": _props(ch)}
            if include_geometry:
                item["geometry"] = _shape_stats(ch)
            ents.append(item)
    except Exception:
        pass
    return {
        "ok": True,
        "data": {"backend": "freecad", "supported": True, "block": {"name": getattr(root, "Name", None), "is_xref": False, "xref_path": None}, "entities": ents, "returned": len(ents), "max_entities": _echo_cap(max_entities), "truncated": truncated, "has_more": truncated, "depth_capped": False},
    }


def _matrix4x4_from_placement(obj: Any) -> list[list[float]] | None:
    """执行_matrix4x4_from_placement相关逻辑。"""
    
    try:
        p = getattr(obj, "Placement", None)
        if p is None:
            return None
        m = p.toMatrix()
        return [
            [float(m.A11), float(m.A12), float(m.A13), float(m.A14)],
            [float(m.A21), float(m.A22), float(m.A23), float(m.A24)],
            [float(m.A31), float(m.A32), float(m.A33), float(m.A34)],
            [float(m.A41), float(m.A42), float(m.A43), float(m.A44)],
        ]
    except Exception:
        return None


def expand_block_reference(body: dict[str, Any]) -> dict[str, Any]:
    """展开块相关逻辑。"""
    
    if App is None:
        return _err("FreeCAD module not available")
    doc = getattr(App, "ActiveDocument", None)
    if doc is None:
        return _err("No active document")
    entity_id = body.get("entity_id")
    if not entity_id:
        return _err("entity_id required")
    include_geometry = body.get("include_geometry")
    include_geometry = True if include_geometry is None else bool(include_geometry)
    include_local = body.get("include_local")
    include_local = True if include_local is None else bool(include_local)
    include_wcs = body.get("include_wcs")
    include_wcs = True if include_wcs is None else bool(include_wcs)
    max_entities = body.get("max_entities") or 2000
    try:
        max_entities = int(max_entities)
        if max_entities <= 0:
            max_entities = 2000
        if max_entities > 10000:
            max_entities = 10000
    except Exception:
        max_entities = 2000
    root = doc.getObject(str(entity_id)) if hasattr(doc, "getObject") else None
    if root is None or not hasattr(root, "Group"):
        return {"ok": True, "data": {"backend": "freecad", "supported": False, "reason": "block reference maps to Group object in FreeCAD"}}
    mat = _matrix4x4_from_placement(root) or [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]
    translation = None
    try:
        b = getattr(getattr(root, "Placement", None), "Base", None)
        if b is not None:
            translation = [float(b.x), float(b.y), float(b.z)]
    except Exception:
        translation = None
    instance_transform = {"matrix4x4": mat, "translation": translation, "rotation_deg": None, "scale": [1.0, 1.0, 1.0]}
    children: list[dict[str, Any]] = []
    truncated = False
    try:
        for ch in getattr(root, "Group") or []:
            if len(children) >= max_entities:
                truncated = True
                break
            cid = getattr(ch, "Name", None)
            item: dict[str, Any] = {"def_entity_id": cid, "type": getattr(ch, "TypeId", None), "layer": None, "props": _props(ch), "block_path": [getattr(root, "Name", None)]}
            if include_geometry:
                if include_local:
                    item["local_geometry"] = _shape_stats(ch)
                if include_wcs:
                    item["wcs_geometry"] = _shape_stats(ch)
            children.append(item)
    except Exception:
        pass
    return {
        "ok": True,
        "data": {"backend": "freecad", "supported": True, "block_name": getattr(root, "Name", None), "instance_transform": instance_transform, "children": children, "returned": len(children), "max_entities": _echo_cap(max_entities), "truncated": truncated, "has_more": truncated, "depth_capped": False},
    }


def select_by_window(body: dict[str, Any]) -> dict[str, Any]:
    """执行select_by_window相关逻辑。"""
    
    if App is None:
        return _err("FreeCAD module not available")
    doc = getattr(App, "ActiveDocument", None)
    if doc is None:
        return _err("No active document")
    try:
        x1 = float(body.get("x1"))
        y1 = float(body.get("y1"))
        x2 = float(body.get("x2"))
        y2 = float(body.get("y2"))
    except Exception:
        return _err("x1,y1,x2,y2 required")
    mode = body.get("mode") or "crossing"
    min_x = min(x1, x2)
    min_y = min(y1, y2)
    max_x = max(x1, x2)
    max_y = max(y1, y2)
    ids: list[str] = []
    for obj in list(getattr(doc, "Objects", []) or []):
        b = _bounds_from_obj(obj)
        if b is None:
            continue
        if b["max"][0] < min_x or b["min"][0] > max_x or b["max"][1] < min_y or b["min"][1] > max_y:
            continue
        oid = getattr(obj, "Name", None)
        if oid:
            ids.append(str(oid))
    return {"ok": True, "data": {"backend": "freecad", "supported": True, "mode": mode, "entity_ids": ids}}


def measure_distance(body: dict[str, Any]) -> dict[str, Any]:
    """执行测量相关逻辑。"""
    
    try:
        x1 = float(body.get("x1"))
        y1 = float(body.get("y1"))
        x2 = float(body.get("x2"))
        y2 = float(body.get("y2"))
    except Exception:
        return _err("x1,y1,x2,y2 required")
    dx = x2 - x1
    dy = y2 - y1
    return {"ok": True, "data": {"backend": "freecad", "supported": True, "distance": (dx * dx + dy * dy) ** 0.5}}


def measure_entity(body: dict[str, Any]) -> dict[str, Any]:
    """执行测量、实体相关逻辑。"""
    
    if App is None:
        return _err("FreeCAD module not available")
    doc = getattr(App, "ActiveDocument", None)
    if doc is None:
        return _err("No active document")
    entity_id = body.get("entity_id")
    if not entity_id:
        return _err("entity_id required")
    kind = str(body.get("kind") or "length").strip().lower()
    obj = doc.getObject(str(entity_id)) if hasattr(doc, "getObject") else None
    if obj is None:
        return {"ok": False, "error": "not found", "entity_id": str(entity_id)}
    shape = getattr(obj, "Shape", None)
    if shape is None:
        return {"ok": False, "error": "no Shape", "entity_id": str(entity_id)}
    value = None
    if kind == "area":
        try:
            value = float(getattr(shape, "Area"))
        except Exception:
            try:
                faces = getattr(shape, "Faces", []) or []
                value = float(sum(getattr(f, "Area", 0.0) for f in faces))
            except Exception:
                value = None
        if value is None:
            return {"ok": False, "error": "entity has no area", "entity_id": str(entity_id)}
    else:
        try:
            value = float(getattr(shape, "Length"))
        except Exception:
            try:
                edges = getattr(shape, "Edges", []) or []
                value = float(sum(getattr(e, "Length", 0.0) for e in edges))
            except Exception:
                value = None
        if value is None:
            return {"ok": False, "error": "entity has no length", "entity_id": str(entity_id)}
    return {"ok": True, "data": {"backend": "freecad", "supported": True, "entity_id": str(entity_id), "kind": kind, "value": value}}
