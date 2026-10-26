"""模块功能封装。"""

from __future__ import annotations

try:
    import FreeCAD as App
except Exception:
    App = None

from CadMcpWorkbench.server.runtime import ensure_started


ensure_started()
