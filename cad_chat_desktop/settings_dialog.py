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
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from cad_chat_desktop.config import (
    AppConfig,
    THINKING_MODES,
    normalize_model_entry,
    resolve_endpoint,
)
from cad_chat_desktop.mcp_client import McpHttpClient


class _ModelProbeWorker(QThread):
    """在子线程里试连一条模型配置：先列模型再试一次最小对话补全。

    安装包换环境后最常见的问题是模型配了却连不通（地址/Key/模型 id 错），
    状态胶囊只在「检查状态」时才刷新，用户在编辑窗口里必须能当场试出来。
    """

    ok = Signal(int)
    err = Signal(str)

    def __init__(self, *, base_url: str, api_key: str, model: str) -> None:
        """初始化对象。"""

        super().__init__()
        self.url = base_url
        self.api_key = api_key
        self.model = model

    def run(self) -> None:
        """执行run相关逻辑。"""

        try:
            import httpx
        except Exception:
            self.err.emit("httpx 不可用")
            return
        try:
            url = self.url.rstrip("/")
            headers: dict[str, str] = {}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            r = httpx.get(f"{url}/models", headers=headers, timeout=5.0)
            r.raise_for_status()
            obj = r.json()
            data = obj.get("data") if isinstance(obj, dict) else None
            ids = [str(m.get("id") or "") for m in data if isinstance(m, dict)] if isinstance(data, list) else []
        except Exception as e:
            self.err.emit(f"无法列出模型：{type(e).__name__}: {e}")
            return
        if self.model and self.model not in ids:
            # 服务活着但这份配置里的模型 id 不存在，同样是连不通，得在这里说破
            self.err.emit(f"服务可连，但没有模型「{self.model}」（可见：{', '.join(i for i in ids if i) or '无'}）")
            return
        self.ok.emit(len(ids))


class _ChatProbeWorker(QThread):
    """对 /models 通过后，再真发一条最小补全：有些网关列得出模型却生成不了。"""

    ok = Signal()
    err = Signal(str)

    def __init__(self, *, base_url: str, api_key: str, model: str) -> None:
        """初始化对象。"""

        super().__init__()
        self.url = base_url
        self.api_key = api_key
        self.model = model

    def run(self) -> None:
        """执行run相关逻辑。"""

        import httpx

        try:
            url = self.url.rstrip("/")
            headers: dict[str, str] = {"Content-Type": "application/json"}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            payload = {"model": self.model, "messages": [{"role": "user", "content": "hi"}], "max_tokens": 1}
            r = httpx.post(f"{url}/chat/completions", headers=headers, json=payload, timeout=15.0)
            r.raise_for_status()
            self.ok.emit()
        except Exception as e:
            self.err.emit(f"模型对话测试失败：{type(e).__name__}: {e}")


class ModelEditDialog(QDialog):
    """子窗口：新增 / 编辑一条模型预设。

    字段与一条模型预设一致再加名称；新增时用当前激活模型的参数做默认，编辑时回填预设值。
    确定只把干净的一条交回父对话框写模型库，不直接碰运行配置。
    """

    def __init__(self, parent, entry: dict | None, seed: dict) -> None:
        """初始化对象。entry=被编辑的预设（新增为 None），seed=新增时的默认参数。"""

        super().__init__(parent)
        self.setWindowTitle("编辑模型" if entry else "新增模型")
        self.resize(560, 330)
        src = dict(entry or seed or {})

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 12)
        root.setSpacing(10)
        form = QFormLayout()
        form.setSpacing(8)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        root.addLayout(form)

        self.ed_name = QLineEdit(str(src.get("name") or src.get("model") or ""))
        self.ed_name.setPlaceholderText("给这套模型参数起的名字（对话右下就按它切换）")
        self.ed_base_url = QLineEdit(str(src.get("base_url") or ""))
        self.ed_api_key = QLineEdit(str(src.get("api_key") or ""))
        self.ed_api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.btn_key_toggle = QPushButton("显示")
        self.btn_key_toggle.setCheckable(True)
        key_row = QHBoxLayout()
        key_row.setSpacing(8)
        key_row.addWidget(self.ed_api_key, 1)
        key_row.addWidget(self.btn_key_toggle)
        key_wrap = QWidget()
        key_wrap.setLayout(key_row)
        self.ed_model = QLineEdit(str(src.get("model") or ""))
        self.sp_temperature = QDoubleSpinBox()
        self.sp_temperature.setRange(0.0, 2.0)
        self.sp_temperature.setSingleStep(0.1)
        self.sp_temperature.setDecimals(2)
        try:
            self.sp_temperature.setValue(float(src.get("temperature", 0.2)))
        except (TypeError, ValueError):
            pass
        self.cb_thinking_mode = QComboBox()
        self.cb_thinking_mode.addItem("Auto（跟随模型默认）", "auto")
        self.cb_thinking_mode.addItem("思考（显式开启）", "on")
        self.cb_thinking_mode.addItem("不思考（关闭，最快）", "off")
        want_mode = str(src.get("thinking_mode") or "auto")
        idx = self.cb_thinking_mode.findData(want_mode if want_mode in THINKING_MODES else "auto")
        self.cb_thinking_mode.setCurrentIndex(max(idx, 0))
        # 强度框回填整份选项（逗号分隔）：首个是默认生效值，其余在对话右下可切
        opts = [str(o) for o in (src.get("thinking_effort_options") or []) if str(o).strip()]
        eff = str(src.get("thinking_effort") or "").strip()
        if eff and eff not in opts:
            opts = [eff] + opts
        self.ed_effort = QLineEdit(",".join(opts))
        self.ed_effort.setPlaceholderText("留空 = 不发；多个用逗号分隔（如 low,high），首个为默认")

        form.addRow("名称", self.ed_name)
        form.addRow("服务地址 Base URL", self.ed_base_url)
        form.addRow("API Key", key_wrap)
        form.addRow("模型 id", self.ed_model)
        form.addRow("Temperature", self.sp_temperature)
        form.addRow("Thinking Mode", self.cb_thinking_mode)
        form.addRow("思考强度（可多个）", self.ed_effort)

        self.lbl_err = QLabel("")
        self.lbl_err.setObjectName("SettingsMsg")
        self.lbl_err.setWordWrap(True)
        self.lbl_err.setStyleSheet("color:#b42318;")
        root.addWidget(self.lbl_err)

        # 连接测试：填完当场试，别等保存后看状态胶囊猜。安装包换环境后
        # 模型配了连不通是最常见的问题，必须有入口当场验证。
        test_row = QHBoxLayout()
        test_row.setSpacing(8)
        self.btn_test = QPushButton("测试连接")
        self.lbl_test = QLabel("")
        self.lbl_test.setObjectName("PanelMeta")
        self.lbl_test.setWordWrap(True)
        test_row.addWidget(self.btn_test)
        test_row.addWidget(self.lbl_test, 1)
        test_wrap = QWidget()
        test_wrap.setLayout(test_row)
        root.addWidget(test_wrap)

        btns = QHBoxLayout()
        btns.addStretch(1)
        self.btn_cancel = QPushButton("取消")
        self.btn_ok = QPushButton("保存")
        self.btn_ok.setObjectName("BtnSend")
        btns.addWidget(self.btn_cancel)
        btns.addWidget(self.btn_ok)
        root.addLayout(btns)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_ok.clicked.connect(self._on_ok)
        self.btn_key_toggle.toggled.connect(self._on_toggle_key)
        self.btn_test.clicked.connect(self._on_test)
        self._probe_models: _ModelProbeWorker | None = None
        self._probe_chat: _ChatProbeWorker | None = None
        self.cb_thinking_mode.currentIndexChanged.connect(
            lambda: self.ed_effort.setEnabled(self.cb_thinking_mode.currentData() != "off")
        )
        self.ed_effort.setEnabled(self.cb_thinking_mode.currentData() != "off")

    def _on_toggle_key(self, shown: bool) -> None:
        """执行_on_toggle_key相关逻辑。"""

        self.ed_api_key.setEchoMode(QLineEdit.EchoMode.Normal if shown else QLineEdit.EchoMode.Password)
        self.btn_key_toggle.setText("隐藏" if shown else "显示")

    def _on_test(self) -> None:
        """按表单当前值测连接：先列模型验地址与 Key，再发一条最小补全验模型 id。"""

        if self._probe_models and self._probe_models.isRunning():
            return
        base_url = self.ed_base_url.text().strip()
        if not base_url.startswith(("http://", "https://")):
            self.lbl_err.setText("服务地址必须以 http:// 或 https:// 开头，无法测试")
            return
        if not self.ed_model.text().strip():
            self.lbl_err.setText("模型 id 不能为空，无法测试")
            return
        self.lbl_err.setText("")
        self.lbl_test.setStyleSheet("color:#6b7280;")
        self.lbl_test.setText("正在测试连接…")
        self.btn_test.setEnabled(False)
        self._probe_models = _ModelProbeWorker(
            base_url=base_url,
            api_key=self.ed_api_key.text(),
            model=self.ed_model.text().strip(),
        )
        self._probe_models.ok.connect(self._on_models_ok)
        self._probe_models.err.connect(self._on_probe_fail)
        self._probe_models.start()

    def _on_models_ok(self, count: int) -> None:
        """模型列出来了：服务与 Key 是通的，继续验模型 id 能不能真对话。"""

        self.lbl_test.setText(f"服务可连（可见模型 {count} 个），正在测试对话…")
        self._probe_chat = _ChatProbeWorker(
            base_url=self.ed_base_url.text().strip(),
            api_key=self.ed_api_key.text(),
            model=self.ed_model.text().strip(),
        )
        self._probe_chat.ok.connect(self._on_chat_ok)
        self._probe_chat.err.connect(self._on_probe_fail)
        self._probe_chat.start()

    def _on_chat_ok(self) -> None:
        """执行_on_chat_ok相关逻辑。"""

        self.btn_test.setEnabled(True)
        self.lbl_test.setStyleSheet("color:#15803d;")
        self.lbl_test.setText("连接正常，模型可对话")

    def _on_probe_fail(self, err: str) -> None:
        """执行_on_probe_fail相关逻辑。"""

        self.btn_test.setEnabled(True)
        self.lbl_test.setStyleSheet("color:#b42318;")
        self.lbl_test.setText(f"连接失败：{err}")

    def closeEvent(self, event) -> None:
        """关窗时在跑的探测线程必须收掉：窗口先没了、信号后到，会打在已销毁的控件上。"""

        for w in (self._probe_models, self._probe_chat):
            if w is not None and w.isRunning():
                w.quit()
                w.wait(3000)
        super().closeEvent(event)

    def values(self) -> dict | None:
        """把表单洗成一条干净预设（含思考强度选项列表）；由 normalize_model_entry 统一规则。"""

        return normalize_model_entry({
            "name": self.ed_name.text(),
            "base_url": self.ed_base_url.text(),
            "api_key": self.ed_api_key.text(),
            "model": self.ed_model.text(),
            "temperature": self.sp_temperature.value(),
            "thinking_mode": self.cb_thinking_mode.currentData(),
            "thinking_effort": self.ed_effort.text(),
        })

    def _on_ok(self) -> None:
        """必填与格式先在这里挡住，别让脏预设进模型库。"""

        if not self.ed_name.text().strip():
            self.lbl_err.setText("名称不能为空")
            return
        base_url = self.ed_base_url.text().strip()
        if not base_url.startswith(("http://", "https://")):
            self.lbl_err.setText("服务地址必须以 http:// 或 https:// 开头")
            return
        if not self.ed_model.text().strip():
            self.lbl_err.setText("模型 id 不能为空")
            return
        self.accept()


class _ProbeWorker(QThread):
    """探测必须离 GUI 线程：服务挂住时，设置窗口不能跟着冻住。"""

    ok = Signal(int)
    err = Signal(str)

    def __init__(self, *, cfg: AppConfig) -> None:
        """初始化对象。"""

        super().__init__()
        self._cfg = cfg

    def run(self) -> None:
        """执行run相关逻辑。"""

        try:
            mcp = McpHttpClient(self._cfg.mcp_endpoint_url, timeout_seconds=8.0)
            mcp.initialize()
            tools = mcp.tools_list()
            self.ok.emit(len(tools))
        except Exception as e:
            self.err.emit(f"{type(e).__name__}: {e}")


class SettingsDialog(QDialog):
    """类型封装。"""
    
    def __init__(self, cfg: AppConfig) -> None:
        """初始化对象。"""
        
        super().__init__()
        self.setWindowTitle("设置")
        self.resize(660, 620)
        self._cfg = cfg
        self._probe: _ProbeWorker | None = None
        # 开发者模式：默认 False=客户界面，执行规模/协同超时这些带内部术语的段不显示，
        # 端点与探测控件也不摆出来。控件照旧建出来（_draft 还要读它们），只是不进布局/不显示。
        self._dev = bool(getattr(cfg, "developer_mode", False))
        # 客户界面里不进表单的控件（三行端点、探测按钮）要留着引用：宿主被 Python 回收时
        # 它们也一起没了，而 _draft / _refresh_urls / _probe_* 照旧要读写这些控件
        self._dev_only_widgets: list[QWidget] = []
        # 模型库的编辑副本：列表里增删改都动这份，点「保存」才写回配置
        self._model_entries: list[dict[str, Any]] = [dict(e) for e in (getattr(cfg, "llm_models", None) or [])]
        self._active_model_name = str(getattr(cfg, "llm_active_model", "") or "")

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
        """模型与执行页：已存模型 → 上下文预算 → 执行规模 → 协同与时限。"""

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
        # 这一段整页都是内部口径（回合数、CAD 队列超时、deadline_expired）：客户界面整段不显示。
        # 控件仍然建出来并由 _draft 原样带回去，保存不会把已配好的值打回默认
        caps_box.setVisible(self._dev)

        # 协同与时限：命中技能要不要拆三阶段、每阶段最多允许跑多久
        sync_box, sync = self._section("协同模式与超时")
        self.cb_agent_mode = QComboBox()
        self.cb_agent_mode.addItem("随技能自动三阶段（规划/执行/复核）", "phases")
        # 「今天的老行为」是开发侧的对照说法，客户界面上只留功能描述
        self.cb_agent_mode.addItem("单回路（一次对话内直接调工具）" if not self._dev
                                   else "单回路（一次对话内直接调工具，今天的老行为）", "off")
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
        # 三阶段/墙钟/读空闲超时同属调参与排障口径：客户界面整段不显示，值仍由 _draft 原样带回
        sync_box.setVisible(self._dev)

        # 已存模型：多条模型预设存在这里，对话输入区右下的下拉切换的就是这份列表。
        # 增删改都在子窗口（ModelEditDialog）里做，模型参数的唯一编辑入口就是这里。
        lib_box, lib = self._section("已存模型（对话右下可切换）")
        self.lst_models = QListWidget()
        self.lst_models.setMaximumHeight(140)
        self.btn_model_add = QPushButton("新增模型…")
        self.btn_model_edit = QPushButton("编辑所选…")
        self.btn_model_delete = QPushButton("删除")
        self.btn_model_use = QPushButton("使用此模型")
        lib_btns = QHBoxLayout()
        lib_btns.setSpacing(8)
        lib_btns.addWidget(self.btn_model_add)
        lib_btns.addWidget(self.btn_model_edit)
        lib_btns.addWidget(self.btn_model_delete)
        lib_btns.addStretch(1)
        lib_btns.addWidget(self.btn_model_use)
        lib_btns_wrap = QWidget()
        lib_btns_wrap.setLayout(lib_btns)
        lib.addRow("模型列表", self.lst_models)
        lib.addRow("", lib_btns_wrap)
        lib.addRow("", self._note(
            "每条都是一套完整预设（服务地址 / Key / 模型 id / 温度 / thinking 档位与强度），新增和编辑都在子窗口里做。\n"
            "「使用此模型」把它设为当前模型，点「保存」后生效；对话右下也能随时切换。\n"
            "thinking 档位与强度选项在「新增模型 / 编辑所选」子窗口里按模型配置。"
        ))
        self._refresh_model_list()
        self.btn_model_add.clicked.connect(self._add_model)
        self.btn_model_edit.clicked.connect(self._edit_selected_model)
        self.btn_model_delete.clicked.connect(self._delete_selected_model)
        self.btn_model_use.clicked.connect(self._use_selected_model)

        return self._page(lib_box, ctx_box, caps_box, sync_box)

    # ---------- 已存模型列表 ----------
    def _refresh_model_list(self, select_name: str = "") -> None:
        """按 self._model_entries 重建列表；激活那条打 ✓。"""

        self.lst_models.blockSignals(True)
        self.lst_models.clear()
        for entry in self._model_entries:
            name = str(entry.get("name") or "")
            mark = "✓ " if name == self._active_model_name else ""
            item = QListWidgetItem(f"{mark}{name}  ·  {entry.get('model') or '（无模型 id）'}")
            item.setData(Qt.ItemDataRole.UserRole, name)
            self.lst_models.addItem(item)
            if name == select_name:
                self.lst_models.setCurrentRow(self.lst_models.count() - 1)
        self.lst_models.blockSignals(False)

    def _selected_model_name(self) -> str:
        """执行_model相关逻辑。"""

        item = self.lst_models.currentItem()
        return str(item.data(Qt.ItemDataRole.UserRole) or "") if item else ""

    def _seed_values(self) -> dict[str, Any]:
        """「新增模型」子窗口的默认参数：优先取当前激活那条预设，没有就取运行中的顶层标量。"""

        entry = next((e for e in self._model_entries if str(e.get("name") or "") == self._active_model_name), None)
        if entry is not None:
            return dict(entry)
        return {
            "base_url": self._cfg.llm_base_url,
            "api_key": self._cfg.llm_api_key,
            "model": self._cfg.llm_model,
            "temperature": self._cfg.llm_temperature,
            "thinking_mode": getattr(self._cfg, "llm_thinking_mode", "auto"),
            "thinking_effort": getattr(self._cfg, "llm_thinking_effort", ""),
            "thinking_effort_options": getattr(self._cfg, "llm_thinking_effort_options", None),
        }

    def _add_model(self) -> None:
        """新增预设：字段在子窗口里填，默认值取当前激活模型或运行配置。"""

        dlg = ModelEditDialog(self, None, self._seed_values())
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        entry = dlg.values()
        if entry is None:
            return
        name = entry["name"]
        if any(str(e.get("name") or "") == name for e in self._model_entries):
            self.lbl_msg.setText(f"已有一条叫「{name}」的模型，换个名字，或选中它点「编辑所选」")
            self.lbl_msg.setStyleSheet("color:#b42318;")
            return
        self._model_entries.append(entry)
        self._refresh_model_list(select_name=name)
        self.lbl_msg.setText(f"已新增模型「{name}」，点「保存」写入配置")
        self.lbl_msg.setStyleSheet("color:#15803d;")

    def _edit_selected_model(self) -> None:
        """编辑所选：整条参数在子窗口里改；改名会跟着换激活名。"""

        name = self._selected_model_name()
        idx = next((i for i, e in enumerate(self._model_entries) if str(e.get("name") or "") == name), -1)
        if idx < 0:
            self.lbl_msg.setText("先在列表里选中要编辑的模型")
            self.lbl_msg.setStyleSheet("color:#b42318;")
            return
        dlg = ModelEditDialog(self, self._model_entries[idx], {})
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        new = dlg.values()
        if new is None:
            return
        new_name = new["name"]
        if new_name != name and any(str(e.get("name") or "") == new_name for e in self._model_entries):
            self.lbl_msg.setText(f"已有一条叫「{new_name}」的模型，换个名字")
            self.lbl_msg.setStyleSheet("color:#b42318;")
            return
        self._model_entries[idx] = new
        if self._active_model_name == name:
            self._active_model_name = new_name
        self._refresh_model_list(select_name=new_name)
        self.lbl_msg.setText(f"已修改模型「{new_name}」，点「保存」写入配置")
        self.lbl_msg.setStyleSheet("color:#15803d;")

    def _delete_selected_model(self) -> None:
        """删预设；删的正是当前激活那条时把激活名清掉（顶层标量仍保留，不会把运行配置掏空）。"""

        name = self._selected_model_name()
        if not name:
            self.lbl_msg.setText("先在列表里选中要删除的模型")
            self.lbl_msg.setStyleSheet("color:#b42318;")
            return
        self._model_entries = [e for e in self._model_entries if str(e.get("name") or "") != name]
        if name == self._active_model_name:
            self._active_model_name = ""
        self._refresh_model_list()
        self.lbl_msg.setText(f"已删除模型「{name}」（当前使用的参数不受影响）")
        self.lbl_msg.setStyleSheet("color:#15803d;")

    def _use_selected_model(self) -> None:
        """把所选预设标为当前模型；保存后它的参数就复制进运行配置。"""

        name = self._selected_model_name()
        entry = next((e for e in self._model_entries if str(e.get("name") or "") == name), None)
        if entry is None:
            self.lbl_msg.setText("先在列表里选中要使用的模型")
            self.lbl_msg.setStyleSheet("color:#b42318;")
            return
        self._active_model_name = name
        self._refresh_model_list(select_name=name)
        self.lbl_msg.setText(f"当前模型已选「{name}」，点「保存」后生效")
        self.lbl_msg.setStyleSheet("color:#15803d;")

    def _tab_conn(self) -> QWidget:
        """CAD 连接页：后端档位与三个 MCP 端点。"""

        box, form = self._section("MCP 端点" if self._dev else "CAD 连接")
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
        if not self._dev:
            self._dev_only_widgets.append(probe_wrap)

        form.addRow("当前后端", self.cb_mcp_profile)
        if self._dev:
            # 原始端点与「测试连接 / 将探测：…」是开发/自检入口；客户只选后端档位。
            # 端点控件照样创建（_draft 与 _refresh_urls 还要读写），只是不进这个表单
            form.addRow("MCP（AutoCAD）", self.ed_mcp_autocad)
            form.addRow("MCP（中望CAD）", self.ed_mcp_zwcad)
            form.addRow("MCP（FreeCAD）", self.ed_mcp_freecad)
            form.addRow("探测", probe_wrap)
            form.addRow("", self._note("三行端点各存各的，切换「当前后端」只改变哪一行生效，不会把另外两行清空。"))
        else:
            form.addRow("", self._note("选「当前后端」就会连到对应的 CAD；连接地址由程序自动配好，不需要手填。"))

        self.btn_probe_mcp.clicked.connect(self._probe_start)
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
        # 顶层 llm_* 标量就是运行参数：有激活预设就以它为准（与对话右下切模型同一套复制规则）；
        # 没有激活预设就保留当前配置原样，保存不会把运行参数打回默认。
        # 思考强度优先保住当前正在用的那个（右下下拉切出来的），它已被删出选项时才回退到首个
        entry = next((e for e in self._model_entries if str(e.get("name") or "") == self._active_model_name), None)
        if entry is not None:
            llm_base_url = str(entry.get("base_url") or "").strip() or self._cfg.llm_base_url
            llm_api_key = str(entry.get("api_key") or "")
            llm_model = str(entry.get("model") or "").strip() or self._cfg.llm_model
            try:
                llm_temperature = float(entry.get("temperature", self._cfg.llm_temperature))
            except (TypeError, ValueError):
                llm_temperature = self._cfg.llm_temperature
            llm_thinking_mode = str(entry.get("thinking_mode") or "auto")
            effort_opts = [str(o) for o in (entry.get("thinking_effort_options") or []) if str(o).strip()]
        else:
            llm_base_url = self._cfg.llm_base_url
            llm_api_key = self._cfg.llm_api_key
            llm_model = self._cfg.llm_model
            llm_temperature = self._cfg.llm_temperature
            llm_thinking_mode = str(getattr(self._cfg, "llm_thinking_mode", "auto") or "auto")
            effort_opts = [str(o) for o in (getattr(self._cfg, "llm_thinking_effort_options", None) or []) if str(o).strip()]
        cur_effort = str(self._cfg.llm_thinking_effort or "").strip()
        effort = cur_effort if cur_effort in effort_opts else (effort_opts[0] if effort_opts else "")
        return AppConfig(
            llm_provider=self._cfg.llm_provider,
            llm_base_url=llm_base_url,
            llm_api_key=llm_api_key,
            llm_model=llm_model,
            llm_temperature=llm_temperature,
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
            llm_thinking_mode=llm_thinking_mode,
            # 顶层生效值是单值；整份选项另存 llm_thinking_effort_options，右下下拉与发参各取所需
            llm_thinking_effort=effort,
            llm_thinking_effort_options=effort_opts,
            # 模型库与激活名必须一起带上：漏了任何一次保存都会把用户存的模型清掉
            llm_models=[dict(e) for e in self._model_entries],
            llm_active_model=self._active_model_name,
            # 开发模式界面上没有控件，但保存时必须原样带回去，否则一点保存就把它关掉了
            developer_mode=bool(getattr(self._cfg, "developer_mode", False)),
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

    def _probe_start(self) -> None:
        """执行_probe_start相关逻辑。"""
        
        if self._probe and self._probe.isRunning():
            return
        cfg = self._draft()
        if not cfg.mcp_endpoint_url.startswith(("http://", "https://")):
            self.lbl_mcp.setText("MCP 端点不合法")
            return
        self.btn_probe_mcp.setEnabled(False)
        self.lbl_mcp.setText("正在探测…")
        self._probe = _ProbeWorker(cfg=cfg)
        self._probe.ok.connect(self._on_probe_ok)
        self._probe.err.connect(self._on_probe_err)
        self._probe.start()

    def _on_probe_ok(self, count: int) -> None:
        """执行_on_probe_ok相关逻辑。"""
        
        self.btn_probe_mcp.setEnabled(True)
        self.lbl_mcp.setText(f"MCP 正常，可见工具 {count} 个")

    def _on_probe_err(self, err: str) -> None:
        """执行_on_probe_err相关逻辑。"""
        
        self.btn_probe_mcp.setEnabled(True)
        self.lbl_mcp.setText(f"连接失败：{err}")
