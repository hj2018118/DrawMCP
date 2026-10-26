r"""工作台注册。

FreeCAD 是用 `exec(code)`（不给独立 globals）执行 InitGui.py 的，
所以本文件里的顶层名字全部落进那个 exec 帧的 **locals**，而不是模块 globals。
两条铁律由此而来，违反任何一条都会让 InitGui 在 FreeCAD 里静默中止：

1. **类体里不许引用本文件的顶层名字** —— 类体按 globals 解析，会 `NameError`
   （实测 `name 'ensure_started' is not defined`，接着 addWorkbench 就没执行了）。
2. **本文件里定义的函数不会被可靠地回调** —— 它的 `__globals__` 是 FreeCAD 的 exec
   globals，延迟回调（QTimer）里查本文件名字会 `NameError`
   （实测 `name '_start_view_pump' is not defined`、`name '_warn' is not defined`）。

所以真正的装配逻辑放在 `startup.py`（正常 import 的包模块，globals 完好），
本文件只做两件事：注册工作台、把装配委托出去。
"""

from __future__ import annotations

try:
    import os as _os
    import tempfile as _tempfile
    import time as _time

    with open(_os.path.join(_tempfile.gettempdir(), "cad_mcp_initgui.txt"), "w", encoding="utf-8") as _fp:
        _fp.write(_time.strftime("%Y-%m-%d %H:%M:%S ") + str(__file__) + "\n")
except Exception:
    pass

try:
    import FreeCADGui as Gui
except Exception:
    Gui = None


if Gui:
    class CadMcpWorkbench(Gui.Workbench):
        """CAD、MCP 相关类型封装。"""

        MenuText = "CadMcpWorkbench"
        ToolTip = "CAD MCP (HTTP API + Panel)"
        Icon = ""

        def Initialize(self) -> None:
            """执行Initialize相关逻辑。"""

            # 只能在方法内部 import：类体与延迟回调都拿不到本文件的顶层名字
            from CadMcpWorkbench.server.runtime import ensure_started

            ensure_started()

        def Activated(self) -> None:
            """执行Activated相关逻辑。"""

            from CadMcpWorkbench import startup
            from CadMcpWorkbench.server.runtime import ensure_started

            ensure_started()
            startup.start_view_pump()
            startup.show_panel()

        def GetClassName(self) -> str:
            """执行GetClassName相关逻辑。"""

            return "Gui::PythonWorkbench"


    # 同帧内可以直接用本文件的顶层名字（它们就在 exec 帧的 locals 里）
    Gui.addWorkbench(CadMcpWorkbench())

    from CadMcpWorkbench import startup

    # 服务端在 Init.py 就起来了，所以不切到本工作台的人本来永远看不到面板；
    # 主线程取队列的定时器更不能等"用户切了工作台"才装。
    startup.install()
