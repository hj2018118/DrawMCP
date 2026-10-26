"""FreeCAD 侧的写操作。

只实现 FreeCAD 的 App 层真能做到的部分：文档生命周期、Part 几何、实体增删移转复制、
命名事务的 undo/redo、批量，以及用 App::Link 指向 Group 来承担"插入块"的语义。
图层、填充、圆角/倒角、布局、缩放、PDF 导出这些要么在 GUI 线程上、要么 FreeCAD
根本没有对应概念，一律返回 supported:false —— 宁可少报能力，也不返回假的 ok:true。
"""

from __future__ import annotations

from typing import Any

try:
    import FreeCAD as App
    import Part
except Exception:  # pragma: no cover - 非 FreeCAD 进程里导入失败是正常降级
    App = None
    Part = None

from CadMcpWorkbench.server.freecad_ops import _bounds_from_obj, _err, _props
from CadMcpWorkbench.server import view

UNSUPPORTED_PREFIX = "freecad_unsupported"


def _unsupported(reason: str, **extra: Any) -> dict[str, Any]:
    """按桥端约定返回失败并带 reason，让 tools/list 过滤与错误信息都能解释清楚。"""

    return {"ok": False, "error": UNSUPPORTED_PREFIX, "reason": reason, "data": {"backend": "freecad", "supported": False, "reason": reason, **extra}}


def _active_doc():
    """返回 (doc, 错误响应)。doc 为 None 时第二个元素非空。"""

    if App is None:
        return None, _err("FreeCAD module not available")
    doc = getattr(App, "ActiveDocument", None)
    if doc is None:
        return None, _err("No active FreeCAD document")
    return doc, None


def _find(doc: Any, entity_id: str) -> Any | None:
    """实体 id 沿用读接口的对象 Name。"""

    if not entity_id:
        return None
    try:
        return doc.getObject(str(entity_id))
    except Exception:
        return None


def _transact(doc: Any, label: str):
    """每次改动包一个命名事务，cad.undo 才有可回退的单位。"""

    _ensure_undo_history(doc)
    try:
        doc.openTransaction(str(label))
        return True
    except Exception:
        return False


def _finish(doc: Any, opened: bool) -> None:
    """执行_finish相关逻辑。"""

    if opened:
        try:
            doc.commitTransaction()
        except Exception:
            pass
    try:
        view.commit(doc)
    except Exception:
        pass


def _abort(doc: Any) -> None:
    """执行_abort相关逻辑。"""

    try:
        doc.abortTransaction()
    except Exception:
        pass


def _ensure_undo_history(doc: Any) -> None:
    """FreeCAD 1.1 默认 UndoMode=0（不记历史），此时 undo() 静默无事可做。

    不打开它就没法兑现 cad.undo/cad.redo 的能力声明，所以每个写入入口先确保为 2。
    """

    try:
        if int(getattr(doc, "UndoMode", 0) or 0) == 0:
            doc.UndoMode = 2
    except Exception:
        pass


def _undo_count(doc: Any) -> int:
    """执行_undo_count相关逻辑。"""

    try:
        return int(getattr(doc, "UndoCount", 0) or 0)
    except Exception:
        return 0


def _object_names(doc: Any) -> set[str]:
    """执行_object_names相关逻辑。"""

    return {str(o.Name) for o in (getattr(doc, "Objects", []) or [])}


def _moved(obj: Any, dx: float, dy: float) -> None:
    """执行平移相关逻辑。"""

    p = obj.Placement
    b = p.Base
    p.Base = App.Vector(float(b.x) + float(dx), float(b.y) + float(dy), float(b.z))
    obj.Placement = p


def _rotated(obj: Any, base_x: float, base_y: float, angle_deg: float) -> None:
    """绕基准点旋转：T(c) · R(θ) · T(-c) · P_old。"""

    c = App.Vector(float(base_x), float(base_y), 0.0)
    rot = App.Placement(App.Vector(0.0, 0.0, 0.0), App.Rotation(App.Vector(0.0, 0.0, 1.0), float(angle_deg)))
    fwd = App.Placement(c, App.Rotation())
    back = App.Placement(App.Vector(-c.x, -c.y, -c.z), App.Rotation())
    obj.Placement = fwd * rot * back * obj.Placement


def _shape_obj(doc: Any, name_hint: str, shape: Any, layer: str | None) -> dict[str, Any]:
    """把一个 TopoShape 装进 Part::Feature 并写回模型空间。"""

    obj = doc.addObject("Part::Feature", name_hint)
    obj.Shape = shape
    _finish(doc, False)
    return {
        "ok": True,
        "entity_id": obj.Name,
        "entity": _props(obj),
        "layer_ignored": _layer_note(layer),
    }


def _layer_note(layer: Any) -> str | None:
    """图层参数在 FreeCAD 里没有落点，明说而不是假装接受。"""

    s = str(layer or "").strip()
    if not s:
        return None
    return "FreeCAD 没有 ACI 图层表，layer 参数未生效"


# ---------- documents 生命周期 ----------

def new_document(template: str | None) -> dict[str, Any]:
    """新建文档。FreeCAD 没有 DWG 模板概念，template 只当作初始对象名提示忽略。"""

    if App is None:
        return _err("FreeCAD module not available")
    name = ""
    try:
        doc = App.newDocument()
    except Exception as e:
        return _err(f"newDocument failed: {type(e).__name__}: {e}")
    _ensure_undo_history(doc)
    return {
        "ok": True,
        "data": {"backend": "freecad", "supported": True, "document": {"name": doc.Name, "label": getattr(doc, "Label", None)}, "template_ignored": bool(template)},
    }


def activate_document(name: str | None, path: str | None) -> dict[str, Any]:
    """按名字或文件名激活文档。"""

    if App is None:
        return _err("FreeCAD module not available")
    target = str(name or "").strip()
    if not target and path:
        # 传进来的是完整路径时，用已打开文档的 FileName 反查
        for d in list(getattr(App, "listDocuments", lambda: {})() or {}).values():
            if str(getattr(d, "FileName", "") or "").lower() == str(path).lower():
                target = getattr(d, "Name", "") or ""
                break
    if not target:
        return _err("name or an already-open path required")
    docs = getattr(App, "listDocuments", lambda: {})() or {}
    if target not in docs:
        if path:
            try:
                App.openDocument(str(path))
            except Exception as e:
                return _err(f"openDocument failed: {type(e).__name__}: {e}")
        else:
            return _err(f"document not found: {target}")
    try:
        App.setActiveDocument(target)
    except Exception as e:
        return _err(f"setActiveDocument failed: {type(e).__name__}: {e}")
    doc = getattr(App, "ActiveDocument", None)
    return {"ok": True, "data": {"backend": "freecad", "supported": True, "document": {"name": getattr(doc, "Name", None), "label": getattr(doc, "Label", None)}}}


def save_document() -> dict[str, Any]:
    """执行save_document相关逻辑。"""

    doc, err = _active_doc()
    if err:
        return err
    fn = str(getattr(doc, "FileName", "") or "")
    if not fn:
        return _err("document has never been saved; use cad.save_document_as")
    try:
        doc.save()
    except Exception as e:
        return _err(f"save failed: {type(e).__name__}: {e}")
    return {"ok": True, "data": {"backend": "freecad", "supported": True, "path": fn}}


def save_document_as(output_path: str | None) -> dict[str, Any]:
    """执行另存相关逻辑。"""

    doc, err = _active_doc()
    if err:
        return err
    target = str(output_path or "").strip()
    if not target:
        return _err("output_path required")
    try:
        doc.saveAs(target)
    except Exception as e:
        return _err(f"saveAs failed: {type(e).__name__}: {e}")
    return {"ok": True, "data": {"backend": "freecad", "supported": True, "path": str(getattr(doc, "FileName", target))}}


def close_document(save_changes: Any) -> dict[str, Any]:
    """执行关闭相关逻辑。"""

    if App is None:
        return _err("FreeCAD module not available")
    doc, err = _active_doc()
    if err:
        return err
    name = getattr(doc, "Name", None)
    if save_changes:
        try:
            if str(getattr(doc, "FileName", "") or ""):
                doc.save()
        except Exception:
            pass
    try:
        App.closeDocument(str(name))
    except Exception as e:
        return _err(f"closeDocument failed: {type(e).__name__}: {e}")
    return {"ok": True, "data": {"backend": "freecad", "supported": True, "closed": name}}


# ---------- /geometry/draw ----------

def draw(body: dict[str, Any] | None) -> dict[str, Any]:
    """一个入口按 kind 分派，字段名与桥端 _post('/geometry/draw') 一致。"""

    doc, err = _active_doc()
    if err:
        return err
    b = body or {}
    kind = str(b.get("kind") or "").strip().lower()
    layer = b.get("layer")
    if App is None or Part is None:
        return _err("Part module not available")
    if kind == "dimension":
        # 必须在开事务之前拒绝：漏一次 abort 会让整份文档的事务栈卡住，
        # 之后所有 undo/redo/批量回滚都失真（实测踩过）
        return _unsupported("FreeCAD 尺寸标注属于 TechDraw 视图，不能像 DWG 那样直接落在模型空间")
    if kind not in {"line", "circle", "arc", "rectangle", "polyline", "text"}:
        return _err(f"unsupported kind: {kind}")

    opened = _transact(doc, f"mcp draw_{kind}")
    committed = False
    try:
        if kind == "line":
            shape = Part.makeLine(App.Vector(float(b["x1"]), float(b["y1"]), 0.0), App.Vector(float(b["x2"]), float(b["y2"]), 0.0))
            out = _shape_obj(doc, "Line", shape, layer)
        elif kind == "circle":
            shape = Part.makeCircle(float(b["radius"]), App.Vector(float(b["center_x"]), float(b["center_y"]), 0.0))
            out = _shape_obj(doc, "Circle", shape, layer)
        elif kind == "arc":
            import math

            cx, cy, r = float(b["center_x"]), float(b["center_y"]), float(b["radius"])
            a0 = float(b["start_angle_deg"]) * math.pi / 180.0
            a1 = float(b["end_angle_deg"]) * math.pi / 180.0
            if a1 < a0:
                a1 += 2.0 * math.pi
            mid = (a0 + a1) * 0.5
            p0 = App.Vector(cx + r * math.cos(a0), cy + r * math.sin(a0), 0.0)
            pm = App.Vector(cx + r * math.cos(mid), cy + r * math.sin(mid), 0.0)
            p1 = App.Vector(cx + r * math.cos(a1), cy + r * math.sin(a1), 0.0)
            out = _shape_obj(doc, "Arc", Part.Arc(p0, pm, p1).toShape(), layer)
        elif kind == "rectangle":
            x, y, w, h = float(b["x"]), float(b["y"]), float(b["width"]), float(b["height"])
            pts = [App.Vector(x, y, 0.0), App.Vector(x + w, y, 0.0), App.Vector(x + w, y + h, 0.0), App.Vector(x, y + h, 0.0), App.Vector(x, y, 0.0)]
            out = _shape_obj(doc, "Rectangle", Part.makePolygon(pts), layer)
        elif kind == "polyline":
            raw = b.get("points") or []
            pts = []
            for p in raw:
                if not isinstance(p, (list, tuple)) or len(p) < 2:
                    raise ValueError("each point must be [x,y] or [x,y,bulge]")
                pts.append(App.Vector(float(p[0]), float(p[1]), 0.0))
            if bool(b.get("closed")) and pts and pts[0] != pts[-1]:
                pts.append(pts[0])
            if len(pts) < 2:
                raise ValueError("at least two points required")
            out = _shape_obj(doc, "Polyline", Part.makePolygon(pts), layer)
            if any(isinstance(p, (list, tuple)) and len(p) >= 3 and float(p[2]) != 0.0 for p in raw):
                out["bulge_ignored"] = "FreeCAD 多段线没有凸度，圆弧段被拉直"
        else:  # text
            # 锚到对象中心：中心由这张图自己算（调用方抄坐标会抄成等差数列，实测 0/50 命中）。
            # 解析放在 addObject 之前：句柄不存在时不该留下一个半截对象。
            ax, ay = b.get("x"), b.get("y")
            anchor = str(b.get("on_entity_id") or "").strip()
            position_from = "arguments"
            if anchor:
                tgt = doc.getObject(anchor)
                if tgt is None:
                    return _err(f"entity not found: {anchor}")
                # 用读路径同一个取边界的函数：两处各写一份，早晚一份算 Shape.BoundBox 一份算别的
                bb = _bounds_from_obj(tgt)
                if bb is None:
                    return _err(f"entity has no geometric extents: {anchor}")
                ax, ay = (bb["min"][0] + bb["max"][0]) / 2.0, (bb["min"][1] + bb["max"][1]) / 2.0
                position_from = "entity_center"
            elif ax is None or ay is None:
                return _err("text needs x and y, or on_entity_id")
            obj = doc.addObject("App::Annotation", "Text")
            obj.LabelText = [str(b.get("text") or "")]
            obj.Position = App.Vector(float(ax or 0.0), float(ay or 0.0), 0.0)
            out = {"ok": True, "entity_id": obj.Name, "entity": _props(obj),
                   "position": [float(ax or 0.0), float(ay or 0.0)], "position_from": position_from,
                   "anchor_entity_id": anchor,
                   "note": "文字落成 App::Annotation，不是 DBText", "layer_ignored": _layer_note(layer)}
            rot_deg = float(b.get("rotation_deg") or 0.0)
            if abs(rot_deg) > 1e-9:
                # App::Annotation 的标签没有旋转属性：只报 ok 不说等于骗人
                out["rotation_ignored"] = f"FreeCAD 注记文字不支持旋转，请求的 {rot_deg:g}° 没有生效"
            style = str(b.get("style") or "").strip()
            if style:
                # FreeCAD 没有文字样式表，样式只能在 CAD 端生效：同样不许闷着
                out["style_ignored"] = f"FreeCAD 注记文字没有样式表，请求的样式 {style} 没有生效"
            align = str(b.get("align") or "").strip()
            if align:
                # App::Annotation 的标签只能整体挂在定位点上，没有「字中心对齐」这档
                out["align_ignored"] = f"FreeCAD 注记文字没有对齐方式，请求的 align={align} 没有生效（标签仍挂在定位点左侧）"
        _finish(doc, opened)
        committed = True
        return out
    except KeyError as e:
        return _err(f"missing field for kind={kind}: {e}")
    except Exception as e:
        return _err(f"draw {kind} failed: {type(e).__name__}: {e}")
    finally:
        if opened and not committed:
            _abort(doc)


# ---------- /entities/op ----------

def entity_op(body: dict[str, Any] | None) -> dict[str, Any]:
    """删除/移动/旋转/复制/改图层，字段与桥端一致。"""

    doc, err = _active_doc()
    if err:
        return err
    b = body or {}
    op = str(b.get("op") or "").strip().lower()
    entity_id = str(b.get("entity_id") or "")
    if op == "set_layer":
        return _unsupported("FreeCAD 没有 ACI 图层表")
    obj = _find(doc, entity_id)
    if obj is None:
        return _err(f"entity not found: {entity_id}")
    opened = _transact(doc, f"mcp {op}")
    committed = False
    try:
        if op == "delete":
            doc.removeObject(entity_id)
            _finish(doc, opened)
            committed = True
            return {"ok": True, "data": {"backend": "freecad", "supported": True, "deleted": entity_id}}
        if op == "move":
            _moved(obj, float(b.get("dx") or 0.0), float(b.get("dy") or 0.0))
            _finish(doc, opened)
            committed = True
            return {"ok": True, "entity_id": entity_id, "entity": _props(obj)}
        if op == "rotate":
            _rotated(obj, float(b.get("base_x") or 0.0), float(b.get("base_y") or 0.0), float(b.get("angle_deg") or 0.0))
            _finish(doc, opened)
            committed = True
            return {"ok": True, "entity_id": entity_id, "entity": _props(obj)}
        if op == "copy":
            shape = getattr(obj, "Shape", None)
            if shape is None:
                raise ValueError("object has no Shape, nothing to copy")
            clone = doc.addObject("Part::Feature", obj.Name + "_copy")
            clone.Shape = shape.copy()
            clone.Placement = obj.Placement
            _moved(clone, float(b.get("dx") or 0.0), float(b.get("dy") or 0.0))
            _finish(doc, opened)
            committed = True
            return {"ok": True, "entity_id": clone.Name, "entity": _props(clone), "note": "复制的是 Shape，不含属性块引用"}
        return _err(f"unsupported op: {op}")
    except Exception as e:
        return _err(f"{op} failed: {type(e).__name__}: {e}")
    finally:
        if opened and not committed:
            _abort(doc)


# ---------- /blocks/insert ----------

def insert_block(body: dict[str, Any] | None) -> dict[str, Any]:
    """用 App::Link 指向 Group 承担"块参照"，语义差异写清。"""

    doc, err = _active_doc()
    if err:
        return err
    b = body or {}
    block_name = str(b.get("block_name") or "").strip()
    if not block_name:
        return _err("block_name required")
    grp = None
    named = _find(doc, block_name)
    if named is not None and str(getattr(named, "TypeId", "")).endswith("DocumentObjectGroup"):
        grp = named
    if grp is None:
        for g in getattr(doc, "Groups", []) or []:
            if str(getattr(g, "Name", "")) == block_name or str(getattr(g, "Label", "")) == block_name:
                grp = g
                break
    if grp is None:
        return _err(f"block not found: {block_name}")
    opened = _transact(doc, "mcp insert_block")
    committed = False
    try:
        link = doc.addObject("App::Link", block_name + "_ref")
        link.LinkedObject = grp
        link.Placement = App.Placement(App.Vector(float(b.get("x") or 0.0), float(b.get("y") or 0.0), 0.0), App.Rotation(App.Vector(0, 0, 1), float(b.get("rotation_deg") or 0.0)))
        try:
            link.Scale = (float(b.get("scale") or 1.0),) * 3
        except Exception:
            pass
        _finish(doc, opened)
        committed = True
        return {
            "ok": True,
            "entity_id": link.Name,
            "entity": _props(link),
            "note": "App::Link 指向 Group，不是 DWG INSERT：没有独立块定义与属性块语义",
            "layer_ignored": _layer_note(b.get("layer")),
        }
    except Exception as e:
        return _err(f"insert_block failed: {type(e).__name__}: {e}")
    finally:
        if opened and not committed:
            _abort(doc)


# ---------- /edit/undo, /edit/redo, /batch ----------

def undo(steps: Any) -> dict[str, Any]:
    """执行undo相关逻辑。"""

    return _step_undo_redo("undo", steps)


def redo(steps: Any) -> dict[str, Any]:
    """执行redo相关逻辑。"""

    return _step_undo_redo("redo", steps)


def _step_undo_redo(which: str, steps: Any) -> dict[str, Any]:
    """FreeCAD 的 undo()/redo() 没有返回值，只能靠 UndoCount/RedoCount 判断真的动了没有。"""

    doc, err = _active_doc()
    if err:
        return err
    _ensure_undo_history(doc)
    try:
        n = max(1, int(steps or 1))
    except Exception:
        n = 1
    counter = "UndoCount" if which == "undo" else "RedoCount"
    done = 0
    for _ in range(n):
        before = getattr(doc, counter, 0)
        try:
            getattr(doc, which)()
            view.commit(doc)
        except Exception as e:
            return _err(f"{which} failed: {type(e).__name__}: {e}")
        after = getattr(doc, counter, 0)
        if int(after) >= int(before):
            break
        done += 1
    return {
        "ok": done > 0,
        "steps": done,
        "requested": n,
        "applied": "executed" if done > 0 else "no_history",
        "data": {"backend": "freecad", "supported": True, "remaining": int(getattr(doc, counter, 0) or 0)},
    }


# MCP 工具名 → /geometry/draw 的 kind 或 /entities/op 的 op
_BATCH_KIND = {
    "cad.draw_line": ("draw", {"kind": "line"}),
    "cad.draw_circle": ("draw", {"kind": "circle"}),
    "cad.draw_arc": ("draw", {"kind": "arc"}),
    "cad.draw_rectangle": ("draw", {"kind": "rectangle"}),
    "cad.draw_polyline": ("draw", {"kind": "polyline"}),
    "cad.add_text": ("draw", {"kind": "text"}),
    "cad.delete_entity": ("entity_op", {"op": "delete"}),
    "cad.move_entity": ("entity_op", {"op": "move"}),
    "cad.rotate_entity": ("entity_op", {"op": "rotate"}),
    "cad.copy_entity": ("entity_op", {"op": "copy"}),
}


def batch(body: dict[str, Any] | None) -> dict[str, Any]:
    """批量：每个 op 各自成事务，失败时逐个 undo + 清掉残留新对象。

    实测 abortTransaction 不会移除本次新建的对象，所以不能只靠它保证原子性。
    """

    doc, err = _active_doc()
    if err:
        return err
    b = body or {}
    ops = b.get("ops")
    if not isinstance(ops, list) or not ops:
        return _err("ops required")
    atomic = bool(b.get("atomic", True))
    _ensure_undo_history(doc)
    baseline = _object_names(doc)
    results: list[dict[str, Any]] = []
    try:
        for i, o in enumerate(ops):
            if not isinstance(o, dict):
                raise ValueError(f"op {i} is not an object")
            tool = str(o.get("tool") or "")
            args = o.get("arguments") if isinstance(o.get("arguments"), dict) else {}
            mapped = _BATCH_KIND.get(tool)
            if mapped is None:
                raise ValueError(f"tool not batchable on freecad: {tool}")
            fn_name, extra = mapped
            payload = dict(args)
            payload.update(extra)
            res = draw(payload) if fn_name == "draw" else entity_op(payload)
            if not res.get("ok"):
                raise ValueError(f"op {i} ({tool}) failed: {res.get('error') or res.get('reason')}")
            results.append({"tool": tool, "entity_id": res.get("entity_id")})
        try:
            view.commit(doc)
        except Exception:
            pass
        return {"ok": True, "data": {"backend": "freecad", "supported": True, "atomic": atomic, "results": results}}
    except Exception as e:
        rolled_back = 0
        detail = None
        if atomic:
            for _ in results:
                before = _undo_count(doc)
                try:
                    doc.undo()
                    view.commit(doc)
                except Exception as ee:
                    detail = f"{type(ee).__name__}: {ee}"
                    break
                if _undo_count(doc) >= before:
                    break
                rolled_back += 1
            # 已经建出来但没被事务撤销掉的（例如失败那一步自己建的），按名称差集清掉
            for name in sorted(_object_names(doc) - baseline):
                try:
                    doc.removeObject(name)
                    rolled_back += 1
                except Exception:
                    pass
            try:
                view.commit(doc)
            except Exception:
                pass
        return {
            "ok": False,
            "error": "batch_rolled_back" if atomic else "batch_failed",
            "message": str(e),
            "rolled_back": rolled_back,
            "rollback_error": detail,
            "results": results,
        }
