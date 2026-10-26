"""模块功能封装。"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from cad_chat_desktop.config import AppConfig, resolve_endpoint
from cad_chat_desktop.mcp_client import McpHttpClient


class _ProbeWorker(QThread):
    """探测必须离 GUI 线程：模型服务挂住时，设置窗口不能跟着冻住。"""
    
    ok = Signal(str, object)
    err = Signal(str, str)

    def __init__(self, *, kind: str, cfg: AppConfig) -> None:
        """初始化对象。"""
        
        super().__init__()
        self.kind = kind
        self._cfg = cfg

    def run(self) -> None:
        """执行run相关逻辑。"""
        
        try:
            if self.kind == "models":
                import httpx

                headers: dict[str, str] = {}
                if self._cfg.llm_api_key:
                    headers["Authorization"] = f"Bearer {self._cfg.llm_api_key}"
                r = httpx.get(self._cfg.llm_base_url.rstrip("/") + "/models", headers=headers, timeout=8.0)
                r.raise_for_status()
                data = (r.json() or {}).get("data") or []
                ids = [str(d.get("id")) for d in data if isinstance(d, dict) and d.get("id")]
                self.ok.emit("models", ids)
            else:
                mcp = McpHttpClient(self._cfg.mcp_endpoint_url, timeout_seconds=8.0)
                mcp.initialize()
                tools = mcp.tools_list()
                self.ok.emit("mcp", len(tools))
        except Exception as e:
            self.err.emit(self.kind, f"{type(e).__name__}: {e}")


class SettingsDialog(QDialog):
    """类型封装。"""
    
    def __init__(self, cfg: AppConfig) -> None:
        """初始化对象。"""
        
        super().__init__()
        self.setWindowTitle("设置")
        self.resize(660, 620)
        self._cfg = cfg
        self._probe: _ProbeWorker | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 12)
        root.setSpacing(10)

        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)
        self.tabs.addTab(self._tab_model(), "模型与执行")
        self.tabs.addTab(self._tab_conn(), "CAD 连接")
        self.tabs.addTab(self._tab_store(), "会话存储")

        row = QHBoxLayout()
        self.lbl_msg = QLabel("")
        self.lbl_msg.setObjectName("SettingsMsg")
        self.lbl_msg.setWordWrap(True)
        self.btn_cancel = QPushButton("取消")
        self.btn_ok = QPushButton("保存")
        self.btn_ok.setObjectName("BtnSend")
        row.addWidget(self.lbl_msg, 1)
        row.addStretch(1)
        row.addWidget(self.btn_cancel)
        row.addWidget(self.btn_ok)
        root.addLayout(row)

        self.btn_cancel.clicked.connect(self.reject)
        self.btn_ok.clicked.connect(self._on_save)
        self._refresh_urls()

    def _section(self, title: str) -> tuple[QGroupBox, QFormLayout]:
        """一个分组框 + 框内的表单：设置项按用途分段，不再是一列到底的流水账。"""

        box = QGroupBox(title)
        box.setObjectName("SettingsSection")
        form = QFormLayout(box)
        form.setContentsMargins(12, 16, 12, 12)
        form.setSpacing(8)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        return box, form

    def _note(self, text: str) -> QLabel:
        """分组或字段下面那行灰字说明。"""

        lbl = QLabel(text)
        lbl.setObjectName("PanelMeta")
        lbl.setWordWrap(True)
        return lbl

    def _page(self, *sections: QWidget) -> QScrollArea:
        """分组框竖排进一个可滚动的页：段数多了不许把窗口撑到屏幕外。"""

        inner = QWidget()
        col = QVBoxLayout(inner)
        col.setContentsMargins(14, 12, 14, 12)
        col.setSpacing(12)
        for box in sections:
            col.addWidget(box)
        col.addStretch(1)
        page = QScrollArea()
        page.setObjectName("SettingsPage")
        page.setFrameShape(QFrame.Shape.NoFrame)
        page.setWidgetResizable(True)
        page.setWidget(inner)
        return page

    def _tab_model(self) -> QWidget:
        """模型与执行页：模型服务 → 上下文预算 → 执行规模 → 协同与时限。"""

        svc_box, svc = self._section("模型服务")
        self.ed_llm_base_url = QLineEdit(self._cfg.llm_base_url)
        self.ed_llm_api_key = QLineEdit(self._cfg.llm_api_key)
        self.ed_llm_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.btn_key_toggle = QPushButton("显示")
        self.btn_key_toggle.setCheckable(True)
        key_row = QHBoxLayout()
        key_row.setSpacing(8)
        key_row.addWidget(self.ed_llm_api_key, 1)
        key_row.addWidget(self.btn_key_toggle)
        key_wrap = QWidget()
        key_wrap.setLayout(key_row)
        self.cb_model = QComboBox()
        self.cb_model.setEditable(True)
        self.cb_model.addItem(self._cfg.llm_model)
        self.btn_probe_models = QPushButton("读取模型列表")
        self.lbl_models = QLabel("未读取；直接手输模型 id 也可以")
        self.lbl_models.setObjectName("PanelMeta")
        self.sp_temperature = QDoubleSpinBox()
        self.sp_temperature.setRange(0.0, 2.0)
        self.sp_temperature.setSingleStep(0.1)
        self.sp_temperature.setDecimals(2)
        self.sp_temperature.setValue(self._cfg.llm_temperature)

        model_row = QHBoxLayout()
        model_row.setSpacing(8)
        model_row.addWidget(self.cb_model, 1)
        model_row.addWidget(self.btn_probe_models)
        model_wrap = QWidget()
        model_wrap.setLayout(model_row)

        svc.addRow("服务地址 Base URL", self.ed_llm_base_url)
        svc.addRow("API Key", key_wrap)
        svc.addRow("模型", model_wrap)
        svc.addRow("", self.lbl_models)
        svc.addRow("Temperature", self.sp_temperature)

        # 上下文预算：0=不限（默认）。它只管"发给模型的这份消息列表少带一点"，
        # 服务端的真实窗口不在这里改，界面不许把它说成设置了窗口。
        ctx_box, ctx = self._section("上下文预算")
        self.sp_context_tokens = QSpinBox()
        self.sp_context_tokens.setRange(0, 2000000)
        self.sp_context_tokens.setSingleStep(1024)
        self.sp_context_tokens.setValue(int(getattr(self._cfg, "llm_context_tokens", 0)))
        ctx_hint = self._note(
            "0 = 不限，也是默认：客户端读不到服务端的真实窗口，不猜、不改。\n"
            "填一个明知小于服务端的值（例如服务端配 8192 就填 6000），每次请求超过它时"
            "整轮丢掉最旧的几轮再发，界面上会出现一条「上下文预算」说明。\n"
            "丢的只是模型看到的消息；会话记录、工具轨迹、图纸落图结果都不受影响。"
        )
        ctx.addRow("上下文预算（token）", self.sp_context_tokens)
        ctx.addRow("", ctx_hint)

        # 执行阶段的两个上限 + 单次取数上限：以前只能手改 config.toml，界面上没有控件
        caps_box, caps = self._section("执行规模上限")
        self.sp_builder_iters = QSpinBox()
        self.sp_builder_iters.setRange(1, 2000)
        self.sp_builder_iters.setValue(int(getattr(self._cfg, "builder_max_iters", 120)))
        self.sp_builder_calls = QSpinBox()
        self.sp_builder_calls.setRange(1, 4000)
        self.sp_builder_calls.setValue(int(getattr(self._cfg, "builder_max_tool_calls", 120)))
        self.sp_read_limit = QSpinBox()
        self.sp_read_limit.setRange(0, 10000)
        self.sp_read_limit.setSingleStep(100)
        self.sp_read_limit.setValue(int(getattr(self._cfg, "read_limit_default", 0)))
        caps_hint = self._note(
            "回合数≈一轮能画多少个东西（本地模型基本一轮只发一个工具调用）；一幅路基横断面实测 70 实体 / 81 次调用。\n"
            "技能包自己写了 agent.builder_max_* 时**以包里那份为准**（包作者知道自己要多少步），本轮生效值与来源会写在会话里。\n"
            "单次取数上限：后端已**取数不设限制**——0 = 不补，模型不写条数就一次取全量；"
            "设了正数就是给模型一个分页默认（它自己写了条数仍按它的）。\n"
            "一次取太多会撞两处天花板：CAD 侧的队列超时（实测 500 条 751ms，上万条会报 deadline_expired）"
            "与模型侧的上下文/输出长度；两者都会在会话里说破，不会静默少给。"
        )
        caps.addRow("执行回合上限", self.sp_builder_iters)
        caps.addRow("执行工具调用上限", self.sp_builder_calls)
        caps.addRow("单次取数上限（条）", self.sp_read_limit)
        caps.addRow("", caps_hint)

        # 协同与时限：命中技能要不要拆三阶段、每阶段最多允许跑多久
        sync_box, sync = self._section("协同模式与超时")
        self.cb_agent_mode = QComboBox()
        self.cb_agent_mode.addItem("随技能自动三阶段（规划/执行/复核）", "phases")
        self.cb_agent_mode.addItem("单回路（一次对话内直接调工具，今天的老行为）", "off")
        want_mode = str(self._cfg.agent_mode or "phases")
        idx = self.cb_agent_mode.findData(want_mode)
        self.cb_agent_mode.setCurrentIndex(idx if idx >= 0 else 0)

        def _spin(value: float, *, maximum: float, step: float = 30.0) -> QDoubleSpinBox:
            sp = QDoubleSpinBox()
            sp.setDecimals(0)
            sp.setRange(1.0, maximum)
            sp.setSingleStep(step)
            sp.setSuffix(" 秒")
            sp.setValue(float(value))
            return sp

        self.sp_llm_timeout = _spin(getattr(self._cfg, "llm_timeout_seconds", 300.0), maximum=300.0)
        self.sp_planner_deadline = _spin(getattr(self._cfg, "planner_deadline_seconds", 60.0), maximum=900.0)
        self.sp_builder_deadline = _spin(getattr(self._cfg, "builder_deadline_seconds", 1200.0), maximum=7200.0)
        self.sp_reviewer_deadline = _spin(getattr(self._cfg, "reviewer_deadline_seconds", 60.0), maximum=900.0)
        self.sp_turn_deadline = _spin(getattr(self._cfg, "turn_deadline_seconds", 2400.0), maximum=14400.0)
        time_hint = self._note(
            "读空闲超时问的是「多久没吐出新字」，上限 300 秒（再高就等于没有超时，界面会一直转圈）。\n"
            "阶段墙钟与整轮上限管的是另一种挂：模型每秒挤一个字、永远挤不完，这种读空闲超时抓不到。\n"
            "三阶段最坏是三次模型往返，本机首步实测 3.9–22.5 秒，把整轮上限调小可以先止损。"
        )
        sync.addRow("复杂图协同", self.cb_agent_mode)
        sync.addRow("请求读空闲超时", self.sp_llm_timeout)
        sync.addRow("规划阶段上限", self.sp_planner_deadline)
        sync.addRow("执行阶段上限", self.sp_builder_deadline)
        sync.addRow("复核阶段上限", self.sp_reviewer_deadline)
        sync.addRow("整轮上限", self.sp_turn_deadline)
        sync.addRow("", time_hint)

        self.btn_probe_models.clicked.connect(lambda: self._probe_start("models"))
        self.btn_key_toggle.toggled.connect(self._on_toggle_key)
        self.ed_llm_base_url.editingFinished.connect(self._refresh_urls)
        self.ed_llm_api_key.editingFinished.connect(self._refresh_urls)
        return self._page(svc_box, ctx_box, caps_box, sync_box)

    def _on_toggle_key(self, shown: bool) -> None:
        """执行_on_toggle_key相关逻辑。"""
        
        self.ed_llm_api_key.setEchoMode(QLineEdit.EchoMode.Normal if shown else QLineEdit.EchoMode.Password)
        self.btn_key_toggle.setText("隐藏" if shown else "显示")

    def _tab_conn(self) -> QWidget:
        """CAD 连接页：后端档位与三个 MCP 端点。"""

        box, form = self._section("MCP 端点")
        self.cb_mcp_profile = QComboBox()
        self.cb_mcp_profile.addItem("AutoCAD", "autocad")
        self.cb_mcp_profile.addItem("中望CAD", "zwcad")
        self.cb_mcp_profile.addItem("FreeCAD", "freecad")
        cur = str(self._cfg.mcp_endpoint_profile or "autocad").strip().lower()
        idx = self.cb_mcp_profile.findData(cur)
        self.cb_mcp_profile.setCurrentIndex(max(idx, 0))
        self.ed_mcp_autocad = QLineEdit(self._cfg.mcp_endpoint_autocad_url)
        self.ed_mcp_zwcad = QLineEdit(self._cfg.mcp_endpoint_zwcad_url)
        self.ed_mcp_freecad = QLineEdit(self._cfg.mcp_endpoint_freecad_url)
        self.btn_probe_mcp = QPushButton("测试连接")
        self.lbl_mcp = QLabel("未测试")
        self.lbl_mcp.setObjectName("PanelMeta")

        mcp_row = QHBoxLayout()
        mcp_row.setSpacing(8)
        mcp_row.addWidget(self.btn_probe_mcp)
        mcp_row.addWidget(self.lbl_mcp, 1)
        probe_wrap = QWidget()
        probe_wrap.setLayout(mcp_row)

        form.addRow("当前后端", self.cb_mcp_profile)
        form.addRow("MCP（AutoCAD）", self.ed_mcp_autocad)
        form.addRow("MCP（中望CAD）", self.ed_mcp_zwcad)
        form.addRow("MCP（FreeCAD）", self.ed_mcp_freecad)
        form.addRow("探测", probe_wrap)
        form.addRow("", self._note("三行端点各存各的，切换「当前后端」只改变哪一行生效，不会把另外两行清空。"))

        self.btn_probe_mcp.clicked.connect(lambda: self._probe_start("mcp"))
        self.cb_mcp_profile.currentIndexChanged.connect(self._refresh_urls)
        self.ed_mcp_autocad.editingFinished.connect(self._refresh_urls)
        self.ed_mcp_zwcad.editingFinished.connect(self._refresh_urls)
        self.ed_mcp_freecad.editingFinished.connect(self._refresh_urls)
        return self._page(box)

    def _tab_store(self) -> QWidget:
        """会话存储页：只管会话文件放在哪、往回带多少条，模型与执行参数一律不在这页。"""

        box, form = self._section("会话文件")
        path_row = QHBoxLayout()
        path_row.setSpacing(8)
        self.ed_history_path = QLineEdit(self._cfg.chat_history_path)
        self.btn_browse = QPushButton("选择…")
        path_row.addWidget(self.ed_history_path, 1)
        path_row.addWidget(self.btn_browse)
        path_wrap = QWidget()
        path_wrap.setLayout(path_row)

        self.sp_history_max = QSpinBox()
        self.sp_history_max.setRange(0, 10000)
        self.sp_history_max.setValue(int(self._cfg.chat_history_max_messages))

        form.addRow("会话历史文件", path_wrap)
        form.addRow("上下文保留条数", self.sp_history_max)
        form.addRow("", self._note(
            "会话文件放在该历史文件同级的 sessions 目录里，一个会话一份。\n"
            "上下文保留条数管的是「打开这个会话时往回带多少条旧消息」，0 表示不限制条数；"
            "它只影响这里读出来的历史，不动磁盘上已有的记录。"
        ))

        self.btn_browse.clicked.connect(self._browse)
        return self._page(box)

    def _browse(self) -> None:
        """执行_browse相关逻辑。"""
        
        p, _ = QFileDialog.getSaveFileName(self, "选择会话历史文件", self.ed_history_path.text(), "JSONL (*.jsonl)")
        if p:
            self.ed_history_path.setText(p)

    def _refresh_urls(self) -> None:
        """让探测结果始终对着用户当前选中的那个端点说。"""
        
        profile = str(self.cb_mcp_profile.currentData() or "autocad")
        url = resolve_endpoint(
            profile,
            self.ed_mcp_autocad.text().strip(),
            self.ed_mcp_zwcad.text().strip(),
            self.ed_mcp_freecad.text().strip(),
        )
        self.lbl_mcp.setText(f"将探测：{url or '（端点为空）'}")

    def _draft(self) -> AppConfig:
        """执行_draft相关逻辑。"""
        
        profile = str(self.cb_mcp_profile.currentData() or "autocad").strip().lower()
        autocad_url = self.ed_mcp_autocad.text().strip()
        zwcad_url = self.ed_mcp_zwcad.text().strip()
        freecad_url = self.ed_mcp_freecad.text().strip()
        active = resolve_endpoint(profile, autocad_url, zwcad_url, freecad_url)
        return AppConfig(
            llm_provider=self._cfg.llm_provider,
            llm_base_url=self.ed_llm_base_url.text().strip(),
            llm_api_key=self.ed_llm_api_key.text().strip(),
            llm_model=self.cb_model.currentText().strip(),
            llm_temperature=float(self.sp_temperature.value()),
            mcp_endpoint_url=active,
            mcp_endpoint_autocad_url=autocad_url,
            mcp_endpoint_zwcad_url=zwcad_url,
            mcp_endpoint_freecad_url=freecad_url,
            mcp_endpoint_profile=profile,
            chat_history_path=self.ed_history_path.text().strip(),
            chat_history_max_messages=int(self.sp_history_max.value()),
            # 这六项必须一起带上：漏任何一项，用户点「保存」就会把协同与时限悄悄打回默认值
            agent_mode=str(self.cb_agent_mode.currentData() or "phases"),
            llm_timeout_seconds=float(self.sp_llm_timeout.value()),
            planner_deadline_seconds=float(self.sp_planner_deadline.value()),
            builder_deadline_seconds=float(self.sp_builder_deadline.value()),
            reviewer_deadline_seconds=float(self.sp_reviewer_deadline.value()),
            turn_deadline_seconds=float(self.sp_turn_deadline.value()),
            llm_context_tokens=int(self.sp_context_tokens.value()),
            # 这两个以前是 getattr(self._cfg, ...)：界面上没控件、点保存就把用户手改的值原样带过去还算好，
            # 现在有了控件，必须读控件，否则改了界面等于没改
            builder_max_iters=int(self.sp_builder_iters.value()),
            builder_max_tool_calls=int(self.sp_builder_calls.value()),
            read_limit_default=int(self.sp_read_limit.value()),
        )

    def _on_save(self) -> None:
        """执行_on_save相关逻辑。"""
        
        cfg = self._draft()
        bad = []
        for label, value in (("服务地址", cfg.llm_base_url), ("MCP 端点", cfg.mcp_endpoint_url)):
            if not value:
                bad.append(f"{label} 不能为空")
            elif not value.startswith(("http://", "https://")):
                bad.append(f"{label} 必须以 http:// 或 https:// 开头")
        if not cfg.llm_model:
            bad.append("模型 id 不能为空")
        if not cfg.chat_history_path:
            bad.append("会话历史文件路径不能为空")
        if bad:
            self.lbl_msg.setText("；".join(bad))
            self.lbl_msg.setStyleSheet("color:#b42318;")
            return
        self._cfg = cfg
        self.accept()

    def get_config(self) -> AppConfig:
        """获取get_config相关逻辑。"""
        
        return self._draft()

    def _probe_start(self, kind: str) -> None:
        """执行_probe_start相关逻辑。"""
        
        if self._probe and self._probe.isRunning():
            return
        cfg = self._draft()
        if kind == "models" and not cfg.llm_base_url.startswith(("http://", "https://")):
            self.lbl_models.setText("服务地址不合法，先填 http:// 开头的地址")
            return
        if kind == "mcp" and not cfg.mcp_endpoint_url.startswith(("http://", "https://")):
            self.lbl_mcp.setText("MCP 端点不合法")
            return
        self.btn_probe_models.setEnabled(kind != "models")
        self.btn_probe_mcp.setEnabled(kind != "mcp")
        if kind == "models":
            self.lbl_models.setText("正在读取…")
        else:
            self.lbl_mcp.setText("正在探测…")
        self._probe = _ProbeWorker(kind=kind, cfg=cfg)
        self._probe.ok.connect(self._on_probe_ok)
        self._probe.err.connect(self._on_probe_err)
        self._probe.start()

    def _on_probe_ok(self, kind: str, payload: Any) -> None:
        """执行_on_probe_ok相关逻辑。"""
        
        self.btn_probe_models.setEnabled(True)
        self.btn_probe_mcp.setEnabled(True)
        if kind == "models":
            ids = list(payload or [])
            current = self.cb_model.currentText()
            self.cb_model.blockSignals(True)
            self.cb_model.clear()
            self.cb_model.addItems(ids if ids else [current])
            self.cb_model.setCurrentText(current)
            self.cb_model.blockSignals(False)
            self.lbl_models.setText(f"服务上有 {len(ids)} 个模型，可直接在下拉里选")
        else:
            self.lbl_mcp.setText(f"MCP 正常，可见工具 {payload} 个")

    def _on_probe_err(self, kind: str, err: str) -> None:
        """执行_on_probe_err相关逻辑。"""
        
        self.btn_probe_models.setEnabled(True)
        self.btn_probe_mcp.setEnabled(True)
        if kind == "models":
            self.lbl_models.setText(f"读取失败：{err}")
        else:
            self.lbl_mcp.setText(f"连接失败：{err}")
