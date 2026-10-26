"""CAD Bridge 相关模块。"""

from __future__ import annotations

import json
import uuid
from typing import Any

import httpx

from cad_mcp_server.cad_bridge.base import CadResponse


def _failure_text(data: dict[str, Any]) -> str:
    """把插件失败响应里的 `error`/`message` 拼成一句有信息量的话。

    两个字段各有半条信息：HTTP 500 的兜底把**异常类名**放进 `error`（"Exception" 单看等于没说）、
    真消息放进 `message`（"eKeyNotFound"）；而路由自己写的失败只有 `error`（"linetype not found"）。
    """

    err = str(data.get("error") or "").strip()
    msg = str(data.get("message") or "").strip()
    if err and msg and err != msg:
        if err.lower().endswith("exception"):
            return f"{msg}（{err}）"
        return f"{err}；{msg}"
    return err or msg


def build_response(data: dict[str, Any], req_id: str) -> CadResponse:
    """由插件响应体构造结果。

    只有显式 ok:true 才算成功：缺 ok 的响应体过去被当成成功，插件把异常吞成空列表时
    MCP 侧完全看不出来；data.supported=false 同样视为失败（FreeCAD 用它表示"该后端没这个概念"）。
    """

    inner = data.get("data")
    if isinstance(inner, dict) and inner.get("supported") is False:
        reason = str(inner.get("reason") or "backend does not support this operation")
        merged = dict(data)
        merged["error"] = data.get("error") or reason
        merged["unsupported"] = True
        return CadResponse(ok=False, data=merged, request_id=req_id)

    if data.get("ok") is not True:
        merged = dict(data)
        text = _failure_text(data)
        if text:
            merged["error"] = text
        elif not merged.get("error"):
            # 插件路由的兜底是裸 {ok:false}（共 52 处），这里不能只丢一句无信息量的话
            # —— 模型看不懂就会原样重试。把"为什么没有详情"说清。
            merged["error"] = (
                "插件返回失败但没带原因（通常是这条请求被放弃/超时，或插件版本过旧没有该路由）；"
                "请查看 AutoCAD 里 CAD MCP 面板的最近一条状态，或重新 NETLOAD 插件后重试"
                if "ok" in data
                else "插件响应缺少 ok 字段（插件版本过旧，请重新构建插件）"
            )
        return CadResponse(ok=False, data=merged, request_id=req_id)

    return CadResponse(ok=True, data=data, request_id=req_id)


class HttpCadBridge:
    """CAD、CAD Bridge 相关类型封装。"""
    
    def __init__(self, *, base_url: str, token: str, timeout_seconds: float = 30.0) -> None:
        """初始化对象。"""
        
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._timeout_seconds = timeout_seconds

    def _headers(self) -> dict[str, str]:
        """执行_headers相关逻辑。"""
        
        h: dict[str, str] = {"Content-Type": "application/json"}
        if self._token:
            h["Authorization"] = f"Bearer {self._token}"
        return h
    
    def _err(self, *, req_id: str, stage: str, exc: Exception) -> CadResponse:
        """执行_err相关逻辑。"""
        
        return CadResponse(
            ok=False,
            data={"stage": stage, "error_type": type(exc).__name__, "message": str(exc)},
            request_id=req_id,
        )
    
    def _http_error(self, *, req_id: str, r: httpx.Response) -> CadResponse:
        """非 2xx 也要把插件原话抬出来。

        插件的失败形状是 `{"ok":false,"error":"<异常类名>","message":"<异常消息>"}` + HTTP 500。
        以前这里只留 `{status_code, body}`，`error`/`message` 全在 body 那个字符串里没人读，
        模型拿到的就是一句 `error`——它无从自纠，只能原样重试（真机上重试了 3 次，42 次工具调用）。
        """

        body_text = ""
        try:
            body_text = r.text
        except Exception:
            body_text = ""
        if len(body_text) > 2000:
            body_text = body_text[:2000]
        try:
            parsed = json.loads(body_text)
        except Exception:
            parsed = None
        if isinstance(parsed, dict):
            data = dict(parsed)
            data["status_code"] = r.status_code
            data.setdefault("raw_body", body_text[:500])
            return build_response(data, req_id)
        snippet = " ".join(body_text.split())[:160]
        return CadResponse(
            ok=False,
            data={
                "status_code": r.status_code,
                "body": body_text,
                "error": f"插件返回 HTTP {r.status_code}，响应体不是 JSON"
                + (f"：{snippet}" if snippet else "（空响应体：请求多半没打到插件，检查它在 CAD 里是否还在监听、或 NETLOAD 是否已重载）"),
            },
            request_id=req_id,
        )

    @staticmethod
    def _normalize_json(data: Any) -> dict[str, Any]:
        """执行_normalize_json相关逻辑。"""
        
        if isinstance(data, dict):
            return data
        return {"value": data}

    async def _get(self, path: str, *, params: dict[str, Any] | None = None) -> CadResponse:
        """执行_get相关逻辑。"""
        
        req_id = str(uuid.uuid4())
        try:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                r = await client.get(f"{self._base_url}{path}", headers=self._headers(), params=params)
                if r.status_code < 200 or r.status_code >= 300:
                    return self._http_error(req_id=req_id, r=r)
                data = self._normalize_json(r.json())
            return build_response(data, req_id)
        except Exception as e:
            return self._err(req_id=req_id, stage="get", exc=e)

    async def _post(self, path: str, payload: dict[str, Any]) -> CadResponse:
        """执行_post相关逻辑。"""
        
        req_id = str(uuid.uuid4())
        try:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                r = await client.post(f"{self._base_url}{path}", headers=self._headers(), json=payload)
                if r.status_code < 200 or r.status_code >= 300:
                    return self._http_error(req_id=req_id, r=r)
                data = self._normalize_json(r.json())
            return build_response(data, req_id)
        except Exception as e:
            return self._err(req_id=req_id, stage="post", exc=e)

    async def capabilities(self) -> set[str] | None:
        """读取插件 /health 上报的 capabilities。

        两种"没有"必须分开，否则会拿一次网络抖动去悄悄放宽工具面：
        - 返回 `None` = 插件**答了**但没有这个字段（旧插件）→ 按全部可用处理；
        - **抛异常** = 压根没问到（非 2xx / 连不上 / 响应不是 JSON）→ 调用方保留上一次的过滤。
        """

        async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
            r = await client.get(f"{self._base_url}/health", headers=self._headers())
        if r.status_code < 200 or r.status_code >= 300:
            raise RuntimeError(f"plugin /health answered {r.status_code}")
        try:
            data = self._normalize_json(r.json())
        except Exception as e:
            raise RuntimeError(f"plugin /health body is not JSON: {type(e).__name__}: {e}") from e
        if not isinstance(data, dict):
            raise RuntimeError("plugin /health body is not an object")
        raw = data.get("capabilities")
        if not isinstance(raw, list):
            return None
        names = {str(x) for x in raw if isinstance(x, str) and x.strip()}
        if not names:
            return None
        return names

    async def health(self) -> CadResponse:
        """执行health相关逻辑。"""
        
        return await self._get("/health")

    async def list_documents(self) -> CadResponse:
        """列出list_documents相关逻辑。"""
        
        return await self._get("/documents")

    async def get_drawing_info(self) -> CadResponse:
        """获取get_drawing_info相关逻辑。"""
        
        return await self._get("/drawing/info")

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
        
        params: dict[str, Any] = {}
        if entity_type:
            params["type"] = entity_type
        if layer:
            params["layer"] = layer
        if limit is not None:
            params["limit"] = int(limit)
        if offset is not None:
            params["offset"] = int(offset)
        if space:
            params["space"] = space
        if min_x is not None:
            params["min_x"] = float(min_x)
        if min_y is not None:
            params["min_y"] = float(min_y)
        if max_x is not None:
            params["max_x"] = float(max_x)
        if max_y is not None:
            params["max_y"] = float(max_y)
        if name_regex:
            params["name_regex"] = name_regex
        if include_props is not None:
            params["include_props"] = bool(include_props)
        if include_total is not None:
            params["include_total"] = bool(include_total)
        if include_stats is not None:
            params["include_stats"] = bool(include_stats)
        return await self._get("/entities", params=params or None)

    async def get_entity(self, *, entity_id: str, include_geometry: bool = True) -> CadResponse:
        """获取实体相关逻辑。"""
        
        return await self._post("/entities/get", {"entity_ids": [entity_id], "include_geometry": bool(include_geometry)})

    async def select_by_window(self, *, x1: float, y1: float, x2: float, y2: float, mode: str | None = None) -> CadResponse:
        """执行select_by_window相关逻辑。"""
        
        return await self._post("/selection/window", {"x1": x1, "y1": y1, "x2": x2, "y2": y2, "mode": mode or "crossing"})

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
        """搜索文字相关逻辑。"""
        
        params: dict[str, Any] = {"query": query}
        if mode:
            params["mode"] = mode
        if case_sensitive is not None:
            params["case_sensitive"] = bool(case_sensitive)
        if space:
            params["space"] = space
        if include_blocks is not None:
            params["include_blocks"] = bool(include_blocks)
        if max_results is not None:
            params["max_results"] = int(max_results)
        # 游标 0 也要下发：插件缺省就是 0，但下一跳要落在第几页得由请求说清楚
        if offset is not None:
            params["offset"] = int(offset)
        if include_total is not None:
            params["include_total"] = bool(include_total)
        if min_x is not None:
            params["min_x"] = float(min_x)
        if min_y is not None:
            params["min_y"] = float(min_y)
        if max_x is not None:
            params["max_x"] = float(max_x)
        if max_y is not None:
            params["max_y"] = float(max_y)
        return await self._get("/text/search", params=params)

    async def measure_distance(self, *, x1: float, y1: float, x2: float, y2: float) -> CadResponse:
        """执行测量相关逻辑。"""
        
        return await self._post("/measure/distance", {"x1": x1, "y1": y1, "x2": x2, "y2": y2})

    async def measure_entity(self, *, entity_id: str, kind: str) -> CadResponse:
        """执行测量、实体相关逻辑。"""
        
        return await self._post("/measure/entity", {"entity_id": entity_id, "kind": kind})

    async def get_active_document(self) -> CadResponse:
        """获取文档相关逻辑。"""
        
        return await self._get("/documents/active")

    async def activate_document(self, *, name: str | None = None, path: str | None = None) -> CadResponse:
        """执行文档相关逻辑。"""
        
        return await self._post("/documents/activate", {"name": name, "path": path})
    async def new_document(self, *, template: str | None = None) -> CadResponse:
        """执行文档相关逻辑。"""
        
        return await self._post("/documents/new", {"template": template})

    async def save_document(self) -> CadResponse:
        """保存文档相关逻辑。"""
        
        return await self._post("/documents/save", {})

    async def save_document_as(self, *, output_path: str) -> CadResponse:
        """保存文档相关逻辑。"""
        
        return await self._post("/documents/save_as", {"output_path": output_path})

    async def close_document(self, *, save_changes: bool | None = None) -> CadResponse:
        """执行文档相关逻辑。"""
        
        return await self._post("/documents/close", {"save_changes": save_changes})

    async def list_layouts(self) -> CadResponse:
        """列出list_layouts相关逻辑。"""
        
        return await self._get("/layouts")

    async def set_current_layout(self, *, name: str) -> CadResponse:
        """设置set_current_layout相关逻辑。"""
        
        return await self._post("/layouts/current", {"name": name})

    async def batch(self, *, atomic: bool, ops: list[dict[str, Any]]) -> CadResponse:
        """执行batch相关逻辑。"""
        
        return await self._post("/batch", {"atomic": bool(atomic), "ops": ops})

    async def undo(self, *, steps: int | None = None) -> CadResponse:
        """执行undo相关逻辑。"""
        
        return await self._post("/edit/undo", {"steps": steps})

    async def redo(self, *, steps: int | None = None) -> CadResponse:
        """执行redo相关逻辑。"""
        
        return await self._post("/edit/redo", {"steps": steps})

    async def draw_line(self, *, x1: float, y1: float, x2: float, y2: float, layer: str | None = None) -> CadResponse:
        """绘制draw_line相关逻辑。"""
        
        return await self._post("/geometry/draw", {"kind": "line", "x1": x1, "y1": y1, "x2": x2, "y2": y2, "layer": layer})

    async def draw_polyline(self, *, points: list[tuple[float, float, float]], closed: bool = False, layer: str | None = None) -> CadResponse:
        """绘制draw_polyline相关逻辑。"""
        
        return await self._post(
            "/geometry/draw",
            {"kind": "polyline", "points": [[float(x), float(y), float(b)] for x, y, b in points], "closed": bool(closed), "layer": layer},
        )

    async def draw_circle(self, *, center_x: float, center_y: float, radius: float, layer: str | None = None) -> CadResponse:
        """绘制draw_circle相关逻辑。"""
        
        return await self._post("/geometry/draw", {"kind": "circle", "center_x": center_x, "center_y": center_y, "radius": radius, "layer": layer})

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
        
        return await self._post(
            "/geometry/draw",
            {"kind": "rectangle", "x": x, "y": y, "width": width, "height": height, "rotation_deg": rotation_deg, "layer": layer},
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
        
        return await self._post(
            "/geometry/draw",
            {
                "kind": "arc",
                "center_x": center_x,
                "center_y": center_y,
                "radius": radius,
                "start_angle_deg": start_angle_deg,
                "end_angle_deg": end_angle_deg,
                "layer": layer,
            },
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
        
        body: dict[str, Any] = {"kind": "text", "text": text, "height": height,
                                "rotation_deg": rotation_deg, "layer": layer, "style": style,
                                "align": align}
        # 锚到对象中心时**整键不发**：老插件按 body["x"] 直取会当场抛，
        # 于是「插件没更新」是响的错误，不是悄悄画在原点
        if x is not None:
            body["x"] = x
        if y is not None:
            body["y"] = y
        if on_entity_id:
            body["on_entity_id"] = on_entity_id
        return await self._post("/geometry/draw", body)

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
        
        return await self._post(
            "/geometry/draw",
            {
                "kind": "dimension",
                "x1": x1,
                "y1": y1,
                "x2": x2,
                "y2": y2,
                "offset": offset,
                "mode": mode,
                "text_height": text_height,
                "layer": layer,
            },
        )

    async def zoom_extents(self) -> CadResponse:
        """缩放zoom_extents相关逻辑。"""
        
        return await self._post("/view/zoom", {"mode": "extents"})
    async def export_pdf(self, *, output_path: str, layout: str | None = None) -> CadResponse:
        """导出导出相关逻辑。"""
        
        return await self._post("/export/pdf", {"output_path": output_path, "layout": layout})

    async def delete_entity(self, *, entity_id: str) -> CadResponse:
        """删除实体相关逻辑。"""
        
        return await self._post("/entities/op", {"op": "delete", "entity_id": entity_id})
    async def move_entity(self, *, entity_id: str, dx: float, dy: float) -> CadResponse:
        """执行实体相关逻辑。"""
        
        return await self._post("/entities/op", {"op": "move", "entity_id": entity_id, "dx": dx, "dy": dy})
    async def rotate_entity(self, *, entity_id: str, base_x: float, base_y: float, angle_deg: float) -> CadResponse:
        """执行实体相关逻辑。"""
        
        return await self._post("/entities/op", {"op": "rotate", "entity_id": entity_id, "base_x": base_x, "base_y": base_y, "angle_deg": angle_deg})
    async def copy_entity(self, *, entity_id: str, dx: float, dy: float) -> CadResponse:
        """执行实体相关逻辑。"""
        
        return await self._post("/entities/op", {"op": "copy", "entity_id": entity_id, "dx": dx, "dy": dy})
    async def list_layers(self) -> CadResponse:
        """列出图层相关逻辑。"""
        
        return await self._get("/layers")

    async def create_layer(self, *, name: str, color_aci: int | None = None, linetype: str | None = None) -> CadResponse:
        """创建图层相关逻辑。"""
        
        return await self._post("/layers", {"op": "create", "name": name, "color_aci": color_aci, "linetype": linetype})

    async def set_current_layer(self, *, name: str) -> CadResponse:
        """设置图层相关逻辑。"""
        
        return await self._post("/layers/current", {"name": name})

    async def set_layer_props(self, *, name: str, color_aci: int | None = None, linetype: str | None = None) -> CadResponse:
        """设置图层相关逻辑。"""
        
        return await self._post("/layers", {"op": "set_props", "name": name, "color_aci": color_aci, "linetype": linetype})

    async def set_entity_layer(self, *, entity_id: str, layer: str) -> CadResponse:
        """设置实体、图层相关逻辑。"""
        
        return await self._post("/entities/op", {"op": "set_layer", "entity_id": entity_id, "layer": layer})

    async def list_blocks(self) -> CadResponse:
        """列出块相关逻辑。"""
        
        return await self._get("/blocks")

    async def get_block_definition(
        self,
        *,
        block_name: str,
        depth: int | None = None,
        include_geometry: bool | None = None,
        max_entities: int | None = None,
    ) -> CadResponse:
        """获取块相关逻辑。"""
        
        params: dict[str, Any] = {"block_name": block_name}
        if depth is not None:
            params["depth"] = int(depth)
        if include_geometry is not None:
            params["include_geometry"] = bool(include_geometry)
        if max_entities is not None:
            params["max_entities"] = int(max_entities)
        return await self._get("/blocks/definition", params=params)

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
        
        payload: dict[str, Any] = {"entity_id": entity_id}
        if depth is not None:
            payload["depth"] = int(depth)
        if include_geometry is not None:
            payload["include_geometry"] = bool(include_geometry)
        if max_entities is not None:
            payload["max_entities"] = int(max_entities)
        if include_local is not None:
            payload["include_local"] = bool(include_local)
        if include_wcs is not None:
            payload["include_wcs"] = bool(include_wcs)
        return await self._post("/blocks/expand", payload)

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
        
        return await self._post(
            "/blocks/insert",
            {"block_name": block_name, "x": x, "y": y, "scale": scale, "rotation_deg": rotation_deg, "layer": layer},
        )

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
        
        return await self._post(
            "/blocks/create",
            {
                "block_name": block_name,
                "base_x": base_x,
                "base_y": base_y,
                "entity_ids": list(entity_ids or []),
                "erase_source": bool(erase_source),
            },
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
        
        return await self._post(
            "/hatch",
            {"boundary_entity_id": boundary_entity_id, "pattern": pattern, "scale": scale, "angle_deg": angle_deg, "color_aci": color_aci, "layer": layer},
        )

    async def fillet_lines(self, *, line1_entity_id: str, line2_entity_id: str, radius: float, trim: bool = True) -> CadResponse:
        """执行fillet_lines相关逻辑。"""
        
        return await self._post("/edit/fillet", {"line1_entity_id": line1_entity_id, "line2_entity_id": line2_entity_id, "radius": radius, "trim": bool(trim)})

    async def chamfer_lines(self, *, line1_entity_id: str, line2_entity_id: str, d1: float, d2: float, trim: bool = True) -> CadResponse:
        """执行chamfer_lines相关逻辑。"""
        
        return await self._post("/edit/chamfer", {"line1_entity_id": line1_entity_id, "line2_entity_id": line2_entity_id, "d1": d1, "d2": d2, "trim": bool(trim)})

    async def list_linetypes(self) -> CadResponse:
        """列出list_linetypes相关逻辑。"""
        
        return await self._get("/resources/linetypes")

    async def list_text_styles(self) -> CadResponse:
        """列出文字相关逻辑。"""
        
        return await self._get("/resources/text_styles")

    async def list_dim_styles(self) -> CadResponse:
        """列出list_dim_styles相关逻辑。"""
        
        return await self._get("/resources/dim_styles")

    async def get_document_summary(self) -> CadResponse:
        """获取文档相关逻辑。"""
        
        return await self._get("/document/summary")

    async def get_document_tree(self, *, max_nodes: int | None = None) -> CadResponse:
        """获取文档相关逻辑。"""
        
        params: dict[str, Any] = {}
        if max_nodes is not None:
            params["max_nodes"] = int(max_nodes)
        return await self._get("/document/tree", params=params or None)

    async def get_layout_info(self, *, name: str | None = None) -> CadResponse:
        """获取get_layout_info相关逻辑。"""
        
        params = {"name": name} if name else None
        return await self._get("/layout/info", params=params)
