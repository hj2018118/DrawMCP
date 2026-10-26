"""模块功能封装。"""

from __future__ import annotations

from typing import Any

from CadMcpWorkbench.server import log_buffer
from CadMcpWorkbench.server import runtime
from CadMcpWorkbench.server import freecad_ops

try:
    import FreeCADGui as Gui
except Exception:
    Gui = None


_dock = None
_qt_error = ""


def _qt():
    """返回 (QtCore, QtWidgets)，或 (None, None) 并把原因留在 _qt_error 里。

    FreeCAD 1.1 带的是 PySide6（实测 6.8.3）。
    """

    global _qt_error
    try:
        from PySide6 import QtCore, QtWidgets

        return QtCore, QtWidgets
    except Exception as e6:
        _qt_error = f"PySide6: {type(e6).__name__}: {e6}"
    try:
        from PySide2 import QtCore, QtWidgets

        return QtCore, QtWidgets
    except Exception as e2:
        _qt_error += f" | PySide2: {type(e2).__name__}: {e2}"
    try:
        # Qt4 时代 widgets 在 QtGui 里，别把 QtGui 当成 QtWidgets 用
        from PySide import QtCore, QtGui

        return QtCore, QtGui
    except Exception as ep:
        _qt_error += f" | PySide: {type(ep).__name__}: {ep}"
    return None, None


def _report(message: str) -> None:
    """面板这条路径上的失败必须看得见，不许再退回静默。"""

    log_buffer.append(message)
    try:
        import FreeCAD as App

        App.Console.PrintWarning("[CAD MCP] " + message + "\n")
    except Exception:
        pass


def ensure_dock() -> bool:
    """挂出面板；返回面板此刻是否真的存在。

    主窗口还没就绪时只回 False、不刷警告 —— 上层会重试，每次都报就成了噪音。
    """

    global _dock
    if Gui is None:
        _report("FreeCADGui 不可用（无界面模式？），面板不会创建")
        return False
    if _dock is not None:
        try:
            _dock.show()
        except Exception as e:
            _report(f"CAD MCP 面板重新显示失败：{type(e).__name__}: {e}")
        return True
    QtCore, QtWidgets = _qt()
    if QtCore is None or QtWidgets is None:
        _report(f"找不到可用的 Qt 绑定，面板无法创建（{_qt_error}）")
        return False
    mw = Gui.getMainWindow()
    if mw is None:
        return False
    try:
        _dock = CadMcpDock()
        mw.addDockWidget(QtCore.Qt.RightDockWidgetArea, _dock)
        _dock.show()
    except Exception as e:
        _report(f"CAD MCP 面板创建失败：{type(e).__name__}: {e}")
    return _dock is not None

class CadMcpDock:
    """CAD、MCP 相关类型封装。"""
    
    def __new__(cls):
        """执行__new__相关逻辑。"""
        
        QtCore, QtWidgets = _qt()
        if QtWidgets is None:
            raise RuntimeError(f"没有可用的 Qt 绑定：{_qt_error}")

        class _Dock(QtWidgets.QDockWidget):
            """类型封装。"""
            
            def __init__(self) -> None:
                """初始化对象。"""
                
                super(_Dock, self).__init__("CAD MCP")
                self.setObjectName("CadMcpDock")
                w = QtWidgets.QWidget()
                self.setWidget(w)
                root = QtWidgets.QVBoxLayout(w)
                root.setContentsMargins(8, 8, 8, 8)
                root.setSpacing(8)

                self.tabs = QtWidgets.QTabWidget()
                root.addWidget(self.tabs, 1)

                self.status_view = QtWidgets.QTextEdit()
                self.status_view.setReadOnly(True)
                self.tabs.addTab(self.status_view, "状态")

                self.log_view = QtWidgets.QPlainTextEdit()
                self.log_view.setReadOnly(True)
                self.tabs.addTab(self.log_view, "日志")

                out_panel = QtWidgets.QWidget()
                out_layout = QtWidgets.QVBoxLayout(out_panel)
                out_layout.setContentsMargins(0, 0, 0, 0)
                out_layout.setSpacing(8)
                btn_row = QtWidgets.QHBoxLayout()
                self.btn_summary = QtWidgets.QPushButton("输出文档摘要")
                self.btn_selection = QtWidgets.QPushButton("输出选择对象")
                self.btn_clear = QtWidgets.QPushButton("清空输出")
                btn_row.addWidget(self.btn_summary)
                btn_row.addWidget(self.btn_selection)
                btn_row.addWidget(self.btn_clear)
                btn_row.addStretch(1)
                out_layout.addLayout(btn_row)
                self.out_view = QtWidgets.QPlainTextEdit()
                self.out_view.setReadOnly(True)
                out_layout.addWidget(self.out_view, 1)
                self.tabs.addTab(out_panel, "输出")

                self.btn_summary.clicked.connect(self.on_summary)
                self.btn_selection.clicked.connect(self.on_selection)
                self.btn_clear.clicked.connect(self.out_view.clear)
                self._timer = QtCore.QTimer(self)
                self._timer.setInterval(500)
                self._timer.timeout.connect(self.on_tick)
                self._timer.start()
                self.on_tick()

            def _drain_state(self) -> str:
                """把"请求有没有交给主线程"摊开显示：关掉意味着写操作还在 socket 线程上跑，
                实测会把 FreeCAD 卡成 0% CPU 假死，不该由用户去猜。"""

                try:
                    from CadMcpWorkbench.server import routes

                    if routes._drain_enabled():
                        copies = routes.loaded_copies()
                        tail = f"（routes 被加载成 {len(copies)} 份）" if len(copies) > 1 else ""
                        return f"开（排队 {routes.queue_depth()} 条）{tail}"
                    from CadMcpWorkbench import startup

                    d = startup.diag()
                    return ("关：写操作在请求线程上执行，可能卡死界面"
                            f" [install={d.get('install_ran')} "
                            f"timer={d.get('timer_started')} 原因={d.get('last_error') or '无'}]")
                except Exception as e:
                    return f"读不到：{type(e).__name__}: {e}"

            def on_tick(self) -> None:
                """执行on_tick相关逻辑。"""
                
                cfg = runtime.get_config()
                running = runtime.is_running()
                # 兜底：面板这个定时器是实测会跑的（状态卡一直在更新），
                # 所以顺手补装一次主线程队列 —— 万一 InitGui 的 install() 没排上队，
                # 也不至于让每次写都退回会死锁的 socket 线程。start_view_pump 自带幂等守卫。
                try:
                    from CadMcpWorkbench import startup
                    from CadMcpWorkbench.server import routes as _rt

                    if not _rt._drain_enabled():
                        startup.start_view_pump()
                except Exception as e:
                    # 不许静默：这条兜底要是坏了，下一次写又会退回会死锁的路径
                    try:
                        from CadMcpWorkbench import startup as _su

                        _su.diag()["last_error"] = f"面板兜底补装失败：{type(e).__name__}: {e}"
                    except Exception:
                        pass
                active = None
                try:
                    import FreeCAD as App

                    doc = getattr(App, "ActiveDocument", None)
                    active = getattr(doc, "Name", None) if doc is not None else None
                except Exception:
                    active = None
                self.status_view.setPlainText(
                    "\n".join(
                        [
                            f"Running: {running}",
                            f"Base URL: http://{cfg.host}:{cfg.port}",
                            f"ActiveDocument: {active}",
                            f"主线程队列: {self._drain_state()}",
                        ]
                    )
                )
                lines = log_buffer.drain(200)
                if lines:
                    self.log_view.appendPlainText("\n".join(lines))

            def on_summary(self) -> None:
                """执行on_summary相关逻辑。"""
                
                try:
                    r = freecad_ops.get_document_summary()
                except Exception as e:
                    r = {"ok": False, "error": f"{type(e).__name__}: {e}"}
                self.out_view.appendPlainText(str(r))

            def on_selection(self) -> None:
                """执行on_selection相关逻辑。"""
                
                if Gui is None:
                    self.out_view.appendPlainText("Gui not available")
                    return
                try:
                    sel = Gui.Selection.getSelection()
                    if not sel:
                        self.out_view.appendPlainText("no selection")
                        return
                    obj = sel[0]
                    self.out_view.appendPlainText(str(freecad_ops.get_entities({"entity_ids": [getattr(obj, 'Name', '')], "include_geometry": True})))
                except Exception as e:
                    self.out_view.appendPlainText(f"{type(e).__name__}: {e}")

        return _Dock()

