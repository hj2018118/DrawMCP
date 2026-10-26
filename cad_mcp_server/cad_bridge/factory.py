"""模块功能封装。"""

from __future__ import annotations

from cad_mcp_server.cad_bridge.base import CadBridge
from cad_mcp_server.cad_bridge.http_bridge import HttpCadBridge
from cad_mcp_server.cad_bridge.mock_bridge import MockCadBridge
from cad_mcp_server.settings import settings


def create_bridge() -> CadBridge:
    """创建CAD Bridge相关逻辑。"""
    
    if settings.bridge_mode.lower() == "mock":
        return MockCadBridge()
    return HttpCadBridge(base_url=settings.plugin_base_url, token=settings.plugin_token)

