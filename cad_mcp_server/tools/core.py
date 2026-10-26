"""模块功能封装。"""

from __future__ import annotations

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.tool_registry import ToolRegistry
from cad_mcp_server.tools.cad import (
    annotation,
    batch,
    blocks,
    blocks_inspect,
    diagnostics,
    document_summary,
    document_tree,
    documents,
    edit,
    entities,
    geometry,
    layers,
    measure,
    query,
    resources,
    text_search,
    view_export,
)
# 计算类工具单独一个目录：不碰 CAD、不读图纸，只对给来的数字做确定性计算
from cad_mcp_server.tools.compute import calc, geo


def build_registry(bridge: CadBridge) -> ToolRegistry:
    """构建build_registry相关逻辑。"""
    
    reg = ToolRegistry()
    diagnostics.register(reg, bridge)
    query.register(reg, bridge)
    text_search.register(reg, bridge)
    document_summary.register(reg, bridge)
    document_tree.register(reg, bridge)
    resources.register(reg, bridge)
    geometry.register(reg, bridge)
    annotation.register(reg, bridge)
    measure.register(reg, bridge)
    view_export.register(reg, bridge)
    entities.register(reg, bridge)
    layers.register(reg, bridge)
    blocks.register(reg, bridge)
    blocks_inspect.register(reg, bridge)
    edit.register(reg, bridge)
    documents.register(reg, bridge)
    batch.register(reg, bridge)
    calc.register(reg, bridge)
    geo.register(reg, bridge)
    return reg
