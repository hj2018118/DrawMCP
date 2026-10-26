"""模块功能封装。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(slots=True)
class CadResponse:
    """CAD 相关类型封装。"""
    
    ok: bool
    data: dict[str, Any]
    request_id: str | None = None

class CadBridge(Protocol):
    """执行health相关逻辑。"""
    
    """CAD、CAD Bridge 相关类型封装。"""
    
    async def health(self) -> CadResponse: ...

    """获取后端上报的可用工具集合；None 表示后端未上报，不做能力过滤。"""
    
    async def capabilities(self) -> set[str] | None: ...

    """列出list_documents相关逻辑。"""
    
    async def list_documents(self) -> CadResponse: ...

    """获取get_drawing_info相关逻辑。"""
    
    async def get_drawing_info(self) -> CadResponse: ...

    """列出实体相关逻辑。"""
    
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
    ) -> CadResponse: ...

    """获取实体相关逻辑。"""
    
    async def get_entity(self, *, entity_id: str, include_geometry: bool = True) -> CadResponse: ...

    """执行select_by_window相关逻辑。"""
    
    async def select_by_window(self, *, x1: float, y1: float, x2: float, y2: float, mode: str | None = None) -> CadResponse: ...

    """搜索文字相关逻辑。"""
    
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
    ) -> CadResponse: ...

    """执行测量相关逻辑。"""
    
    async def measure_distance(self, *, x1: float, y1: float, x2: float, y2: float) -> CadResponse: ...

    """执行测量、实体相关逻辑。"""
    
    async def measure_entity(self, *, entity_id: str, kind: str) -> CadResponse: ...

    """获取文档相关逻辑。"""
    
    async def get_active_document(self) -> CadResponse: ...

    """执行文档相关逻辑。"""
    
    async def activate_document(self, *, name: str | None = None, path: str | None = None) -> CadResponse: ...

    """执行文档相关逻辑。"""
    
    async def new_document(self, *, template: str | None = None) -> CadResponse: ...
    """保存文档相关逻辑。"""
    
    async def save_document(self) -> CadResponse: ...

    """保存文档相关逻辑。"""
    
    async def save_document_as(self, *, output_path: str) -> CadResponse: ...

    """执行文档相关逻辑。"""
    
    async def close_document(self, *, save_changes: bool | None = None) -> CadResponse: ...

    """列出list_layouts相关逻辑。"""
    
    async def list_layouts(self) -> CadResponse: ...

    """设置set_current_layout相关逻辑。"""
    
    async def set_current_layout(self, *, name: str) -> CadResponse: ...
    """执行batch相关逻辑。"""
    
    async def batch(self, *, atomic: bool, ops: list[dict[str, Any]]) -> CadResponse: ...

    """执行undo相关逻辑。"""
    
    async def undo(self, *, steps: int | None = None) -> CadResponse: ...

    """执行redo相关逻辑。"""
    
    async def redo(self, *, steps: int | None = None) -> CadResponse: ...

    """绘制draw_line相关逻辑。"""
    
    async def draw_line(self, *, x1: float, y1: float, x2: float, y2: float, layer: str | None = None) -> CadResponse: ...

    """绘制draw_polyline相关逻辑。"""
    
    async def draw_polyline(
        self,
        *,
        points: list[tuple[float, float, float]],
        closed: bool = False,
        layer: str | None = None,
    ) -> CadResponse: ...

    """绘制draw_circle相关逻辑。"""
    
    async def draw_circle(self, *, center_x: float, center_y: float, radius: float, layer: str | None = None) -> CadResponse: ...

    """绘制draw_rectangle相关逻辑。"""
    
    async def draw_rectangle(
        self,
        *,
        x: float,
        y: float,
        width: float,
        height: float,
        rotation_deg: float = 0.0,
        layer: str | None = None,
    ) -> CadResponse: ...

    """绘制draw_arc相关逻辑。"""
    
    async def draw_arc(
        self,
        *,
        center_x: float,
        center_y: float,
        radius: float,
        start_angle_deg: float,
        end_angle_deg: float,
        layer: str | None = None,
    ) -> CadResponse: ...

    """添加文字相关逻辑。"""
    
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
    ) -> CadResponse: ...

    """添加标注相关逻辑。"""
    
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
    ) -> CadResponse: ...

    """缩放zoom_extents相关逻辑。"""
    
    async def zoom_extents(self) -> CadResponse: ...

    """导出导出相关逻辑。"""
    
    async def export_pdf(self, *, output_path: str, layout: str | None = None) -> CadResponse: ...

    """删除实体相关逻辑。"""
    
    async def delete_entity(self, *, entity_id: str) -> CadResponse: ...

    """执行实体相关逻辑。"""
    
    async def move_entity(self, *, entity_id: str, dx: float, dy: float) -> CadResponse: ...

    """执行实体相关逻辑。"""
    
    async def rotate_entity(self, *, entity_id: str, base_x: float, base_y: float, angle_deg: float) -> CadResponse: ...

    """执行实体相关逻辑。"""
    
    async def copy_entity(self, *, entity_id: str, dx: float, dy: float) -> CadResponse: ...

    """列出图层相关逻辑。"""
    
    async def list_layers(self) -> CadResponse: ...

    """创建图层相关逻辑。"""
    
    async def create_layer(self, *, name: str, color_aci: int | None = None, linetype: str | None = None) -> CadResponse: ...

    """设置图层相关逻辑。"""
    
    async def set_current_layer(self, *, name: str) -> CadResponse: ...

    """设置图层相关逻辑。"""
    
    async def set_layer_props(self, *, name: str, color_aci: int | None = None, linetype: str | None = None) -> CadResponse: ...

    """设置实体、图层相关逻辑。"""
    
    async def set_entity_layer(self, *, entity_id: str, layer: str) -> CadResponse: ...

    """列出块相关逻辑。"""
    
    async def list_blocks(self) -> CadResponse: ...

    """获取块相关逻辑。"""
    
    async def get_block_definition(
        self,
        *,
        block_name: str,
        depth: int | None = None,
        include_geometry: bool | None = None,
        max_entities: int | None = None,
    ) -> CadResponse: ...

    """展开块相关逻辑。"""
    
    async def expand_block_reference(
        self,
        *,
        entity_id: str,
        depth: int | None = None,
        include_geometry: bool | None = None,
        max_entities: int | None = None,
        include_local: bool | None = None,
        include_wcs: bool | None = None,
    ) -> CadResponse: ...

    """执行块相关逻辑。"""
    
    async def insert_block(
        self,
        *,
        block_name: str,
        x: float,
        y: float,
        scale: float = 1.0,
        rotation_deg: float = 0.0,
        layer: str | None = None,
    ) -> CadResponse: ...

    """执行块相关逻辑。"""
    
    async def create_block(
        self,
        *,
        block_name: str,
        base_x: float,
        base_y: float,
        entity_ids: list[str],
        erase_source: bool = False,
    ) -> CadResponse: ...

    """执行hatch相关逻辑。"""
    
    async def hatch(
        self,
        *,
        boundary_entity_id: str,
        pattern: str,
        scale: float = 1.0,
        angle_deg: float = 0.0,
        color_aci: int | None = None,
        layer: str | None = None,
    ) -> CadResponse: ...

    """执行fillet_lines相关逻辑。"""
    
    async def fillet_lines(self, *, line1_entity_id: str, line2_entity_id: str, radius: float, trim: bool = True) -> CadResponse: ...

    """执行chamfer_lines相关逻辑。"""
    
    async def chamfer_lines(self, *, line1_entity_id: str, line2_entity_id: str, d1: float, d2: float, trim: bool = True) -> CadResponse: ...

    """列出list_linetypes相关逻辑。"""
    
    async def list_linetypes(self) -> CadResponse: ...

    """列出文字相关逻辑。"""
    
    async def list_text_styles(self) -> CadResponse: ...

    """列出list_dim_styles相关逻辑。"""
    
    async def list_dim_styles(self) -> CadResponse: ...

    """获取文档相关逻辑。"""
    
    async def get_document_summary(self) -> CadResponse: ...

    """获取文档相关逻辑。"""
    
    async def get_document_tree(self, *, max_nodes: int | None = None) -> CadResponse: ...

    """获取get_layout_info相关逻辑。"""
    
    async def get_layout_info(self, *, name: str | None = None) -> CadResponse: ...
