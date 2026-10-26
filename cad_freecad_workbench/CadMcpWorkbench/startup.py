from __future__ import annotations

from functools import partial

_view_timer = None
_panel_timer_installed = False


_DIAG_KEY = "_cadmcp_startup_diag"


def diag() -> dict:
    import sys

    d = getattr(sys, _DIAG_KEY, None)
    if d is None:
        d = {"install_ran": False, "timer_started": False, "last_error": ""}
        setattr(sys, _DIAG_KEY, d)
    return d


def warn(message: str) -> None:
    """面板/定时器这条路径上的失败必须看得见，不许退回静默。"""

    diag()["last_error"] = message
    try:
        import FreeCAD as App

        App.Console.PrintWarning("[CAD MCP] " + message + "\n")
    except Exception:
        pass


def start_view_pump() -> None:
    """在**主线程**上挂一个定时器：先取走请求队列，再把脏标记兑现成一次真实重画。

    两件事必须在同一个主线程回调里做，顺序也不能反：请求本身要在主线程执行
    （socket 线程握着 GIL 做 recompute 会和主线程的 Qt 定时器互锁，py-spy 抓到过现场），
    而重画要等这一轮的写做完之后才有意义。
    """

    global _view_timer
    if _view_timer is not None:
        return
    try:
        _install_timer()
    except Exception as e:
        # 回调里的异常会被 Qt 吞进 Report View，外面完全看不出来 —— 必须留痕
        warn(f"主线程定时器装配失败：{type(e).__name__}: {e}")
        raise


def _install_timer() -> None:
    global _view_timer
    from CadMcpWorkbench import panel
    from CadMcpWorkbench.server import routes, view

    QtCore, _ = panel._qt()
    if QtCore is None:
        warn("找不到 Qt 绑定，主线程定时器没起来：请求只能退回各自的线程执行，"
             "画面也可能要手动刷新才看得到新图")
        return

    def _tick() -> None:
        try:
            routes.drain()
        except Exception as e:
            warn(f"主线程取队列失败：{type(e).__name__}: {e}")
        try:
            view.pump()
        except Exception as e:
            warn(f"视图刷新兑现失败：{type(e).__name__}: {e}")

    _view_timer = QtCore.QTimer()
    _view_timer.setInterval(150)
    _view_timer.timeout.connect(_tick)
    _view_timer.start()
    # 定时器真的在转了才允许路由把请求丢进队列，否则没人取
    routes.enable_main_thread_drain()
    diag()["timer_started"] = True


def show_panel(tries_left: int = 6) -> None:
    """挂出 CAD MCP 面板；主窗口没就绪就隔 500ms 再试几次。

    早先这里是 `except Exception: pass`，面板建不起来时没有任何痕迹，
    而 HTTP 服务是纯标准库、照常应答，于是界面显示"连接成功"、面板却永远不出现。
    """

    from CadMcpWorkbench import panel

    try:
        mounted = panel.ensure_dock()
    except Exception as e:
        warn(f"面板创建失败：{type(e).__name__}: {e}")
        return
    if mounted:
        return
    if tries_left > 0:
        try:
            QtCore, _ = panel._qt()
            QtCore.QTimer.singleShot(500, partial(show_panel, tries_left - 1))
        except Exception as e:
            warn(f"面板重试排不上：{type(e).__name__}: {e}")
    else:
        warn("主窗口迟迟没就绪，面板没挂上；切到 CadMcpWorkbench 工作台即可打开")


def install() -> None:
    """事件循环转起来之后再装定时器 / 挂面板。可以重复调用。

    主线程取队列的定时器**不能**排在"面板挂上了"后面：面板会重试、会失败，
    而队列没启用就等于每一次写都可能撞 GIL 死锁。两件事各排一次队。
    """

    global _panel_timer_installed
    diag()["install_ran"] = True
    if _panel_timer_installed:
        return
    try:
        from CadMcpWorkbench import panel

        QtCore, _ = panel._qt()
        if QtCore is None:
            raise RuntimeError("找不到 Qt 绑定")
    except Exception as e:
        warn(f"启动时没能安排主线程定时器与面板：{type(e).__name__}: {e}；"
             "写操作会退回请求线程执行，可能卡死 FreeCAD 界面")
        return
    QtCore.QTimer.singleShot(0, start_view_pump)
    QtCore.QTimer.singleShot(200, partial(show_panel, 6))
    _panel_timer_installed = True
