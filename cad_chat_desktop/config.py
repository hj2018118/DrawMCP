"""模块功能封装。"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import os

logger = logging.getLogger("cad_desktop.config")


def _load_toml(path: Path) -> dict[str, Any]:
    """执行_load_toml相关逻辑。"""
    
    if not path.exists():
        return {}
    # utf-8-sig：带 BOM 的配置以前会整份解析失败并被下面吞掉，设置看起来"没保存"
    text = path.read_bytes().decode("utf-8-sig")
    try:
        import tomllib

        obj = tomllib.loads(text)
        return obj if isinstance(obj, dict) else {}
    except Exception as e:
        logger.warning("配置文件解析失败: %s (%s: %s)", path, type(e).__name__, e)
        try:
            import tomli

            obj = tomli.loads(text)
            return obj if isinstance(obj, dict) else {}
        except Exception:
            return {}


def _dump_simple_toml(d: dict[str, Any]) -> str:
    """执行_dump_simple_toml相关逻辑。"""
    
    lines: list[str] = []
    for k, v in d.items():
        if isinstance(v, str):
            # TOML 基础字符串与 JSON 共用 \" \\ \n 转义；ensure_ascii=False 才不会把中文写成代理对
            lines.append(f"{k} = {json.dumps(v, ensure_ascii=False)}")
        elif isinstance(v, bool):
            lines.append(f"{k} = {'true' if v else 'false'}")
        elif isinstance(v, (int, float)):
            lines.append(f"{k} = {v}")
        else:
            raise ValueError(f"不支持的配置字段类型: {k} -> {type(v).__name__}")
    return "\n".join(lines) + "\n"


def _value(obj: dict[str, Any], key: str, fallback: Any, cast: type) -> Any:
    """取配置字段：只有缺键(None)才回退，0 / 0.0 / 空串都按用户写的保存。"""
    
    v = obj.get(key)
    if v is None:
        return fallback
    try:
        return cast(v)
    except (TypeError, ValueError):
        logger.warning("配置字段 %s 的值 %r 类型不对，回退默认值", key, v)
        return fallback


# 任何按档位取端点的代码都得同时认这三个，不许再各写一份三元表达式。
PROFILES = ("autocad", "zwcad", "freecad")

# thinking 档位：界面上的下拉与 llm_factory 的发参共用这套取值，不许两边各写一份字面量。
# 强度值不预设枚举——各模型认的档位各不相同，由用户人工填写（空=不发）。
THINKING_MODES = ("auto", "on", "off")

# 开发者模式的临时开关环境变量：不改 config.toml 也能把开发界面打开（值写 1/true/yes/on）
DEVELOPER_MODE_ENV = "CADMCP_DEVELOPER_MODE"


def _bool_value(obj: dict[str, Any], key: str, fallback: bool, env: str = "") -> bool:
    """布尔配置字段：TOML 里写 true/false；env 那一项填 1/true/yes/on 时强制打开。

    字符串当布尔用会出错（bool("false") 是 True），所以非 bool 的值一律回退并说一声。
    """

    v = obj.get(key)
    if v is None:
        parsed = fallback
    elif isinstance(v, bool):
        parsed = v
    else:
        logger.warning("配置字段 %s 的值 %r 不是 true/false，回退 %s", key, v, fallback)
        parsed = fallback
    if env:
        flag = str(os.getenv(env) or "").strip().lower()
        if flag in ("1", "true", "yes", "on"):
            return True
    return parsed


def _enum_value(obj: dict[str, Any], key: str, fallback: str, allowed: tuple[str, ...]) -> str:
    """枚举型配置字段：认不出的值回退默认并说一声，别让脏值一路传到发参处。"""

    v = str(_value(obj, key, fallback, str) or "").strip().lower()
    if v not in allowed:
        logger.warning("配置字段 %s 的值 %r 不在 %s 里，回退 %s", key, v, "/".join(allowed), fallback)
        return fallback
    return v


# 模型库：一条 = 一套完整的模型参数（名称/服务地址/Key/模型 id/温度/thinking 档位与强度）。
# 顶层 llm_* 标量永远是「当前激活模型」的参数，切模型就是把这条复制进标量——
# llm_factory / agent_runtime 因此完全不用认识这个列表。
# 落盘写成 JSON 字符串（_dump_simple_toml 只认标量），读的时候也接受手写的 TOML 数组。
def split_effort_options(raw: Any) -> list[str]:
    """把「思考强度」输入拆成可选项列表：逗号/顿号分隔，去空去重，保持顺序。

    单值就是单选项（老配置原样兼容）；多值时首个是默认生效值，
    其余作为对话右下「思考」下拉里的可切换选项（见 set_intensity_options）。
    """

    if isinstance(raw, (list, tuple)):
        # 模型库预设里的选项本来就是列表，别把 str(['low','high']) 拆成垃圾碎片
        raw = ",".join(str(o) for o in raw)
    text = str(raw or "").replace("，", ",").replace("、", ",")
    options: list[str] = []
    for part in text.split(","):
        p = part.strip()
        if p and p not in options:
            options.append(p)
    return options


def _resolve_effort(obj: dict[str, Any], base_effort: str, base_opts: list[str]) -> tuple[str, list[str]]:
    """把「思考强度」的两个字段（生效值 + 选项列表）一起读干净。

    老配置只有 llm_thinking_effort 一个字段，手填过 "low,high" 这种多值时就地拆成选项、
    生效值取首个；新配置选项在 llm_thinking_effort_options 里独立存。
    """

    eff_raw = str(_value(obj, "llm_thinking_effort", base_effort, str) or "").strip()
    opts = split_effort_options(obj.get("llm_thinking_effort_options"))
    if not opts:
        opts = split_effort_options(eff_raw)
    if eff_raw not in opts:
        eff_raw = opts[0] if opts else eff_raw
    return eff_raw, opts


def normalize_model_entry(obj: Any) -> dict[str, Any] | None:
    """把一条模型配置洗成干净 dict：脏字段回退默认，缺 name 的整条丢掉。"""

    if not isinstance(obj, dict):
        return None
    name = str(obj.get("name") or "").strip()
    if not name:
        return None
    try:
        temp = float(obj.get("temperature", 0.2))
    except (TypeError, ValueError):
        temp = 0.2
    mode = str(obj.get("thinking_mode") or "auto").strip().lower()
    if mode not in THINKING_MODES:
        mode = "auto"
    options = split_effort_options(obj.get("thinking_effort_options") or obj.get("thinking_effort"))
    return {
        "name": name,
        "base_url": str(obj.get("base_url") or "").strip(),
        "api_key": str(obj.get("api_key") or "").strip(),
        "model": str(obj.get("model") or "").strip(),
        "temperature": temp,
        "thinking_mode": mode,
        # 生效值是选项列表的第一个；整份列表留给对话右下的强度下拉
        "thinking_effort": options[0] if options else "",
        "thinking_effort_options": options,
    }


def parse_model_entries(raw: Any) -> list[dict[str, Any]]:
    """读 llm_models：JSON 字符串或 TOML 数组都认；坏 JSON 说一声按空表处理，同名后写的覆盖先写的。"""

    if isinstance(raw, str):
        if not raw.strip():
            return []
        try:
            raw = json.loads(raw)
        except Exception as e:
            logger.warning("llm_models 不是合法 JSON（%s），按空模型库处理", e)
            return []
    if not isinstance(raw, list):
        return []
    entries: list[dict[str, Any]] = []
    by_name: dict[str, int] = {}
    for item in raw:
        entry = normalize_model_entry(item)
        if entry is None:
            continue
        idx = by_name.get(entry["name"])
        if idx is None:
            by_name[entry["name"]] = len(entries)
            entries.append(entry)
        else:
            entries[idx] = entry
    return entries


def apply_model_entry(cfg: AppConfig, entry: dict[str, Any]) -> None:
    """把一条模型库配置复制进顶层标量：运行侧只读标量，切模型只需要这一次复制。"""

    cfg.llm_base_url = entry.get("base_url") or cfg.llm_base_url
    cfg.llm_api_key = entry.get("api_key") or ""
    cfg.llm_model = entry.get("model") or cfg.llm_model
    cfg.llm_temperature = float(entry.get("temperature", cfg.llm_temperature))
    cfg.llm_thinking_mode = str(entry.get("thinking_mode") or "auto")
    cfg.llm_thinking_effort = str(entry.get("thinking_effort") or "")
    # 切模型时把它的强度选项一起带过来，对话右下的「思考」下拉跟着换
    cfg.llm_thinking_effort_options = [str(o) for o in (entry.get("thinking_effort_options") or []) if str(o).strip()]
    cfg.llm_active_model = str(entry.get("name") or "")


def find_model_entry(cfg: AppConfig, name: str) -> dict[str, Any] | None:
    """按名字在模型库里找一条。"""

    want = str(name or "").strip()
    for entry in cfg.llm_models or []:
        if str(entry.get("name") or "").strip() == want:
            return entry
    return None


def activate_model(cfg: AppConfig, name: str) -> bool:
    """切换当前模型：库里认这个名字才切，切完顶层标量就是它的参数。找不到返回 False。"""

    entry = find_model_entry(cfg, name)
    if entry is None:
        return False
    apply_model_entry(cfg, entry)
    return True


def normalize_profile(profile: Any) -> str:
    """归一档位：认不出的值一律回 autocad（与旧行为一致）。"""

    p = str(profile or "").strip().lower()
    return p if p in PROFILES else "autocad"


def resolve_endpoint(profile: str, autocad_url: str, zwcad_url: str, freecad_url: str) -> str:
    """按档位取当前生效的 MCP 端点。"""

    p = normalize_profile(profile)
    if p == "freecad":
        return freecad_url
    if p == "zwcad":
        return zwcad_url
    return autocad_url


PROFILE_LABELS = {"autocad": "AutoCAD", "zwcad": "中望CAD", "freecad": "FreeCAD"}


def profile_label(profile: str) -> str:
    """界面上点名后端时用这个，别在文案里写死 "AutoCAD"：切到中望还说 AutoCAD 就是误导。"""

    return PROFILE_LABELS.get(normalize_profile(profile), PROFILE_LABELS["autocad"])


def _resolve_mcp(obj: dict[str, Any], *, d_autocad: str, d_zwcad: str, d_freecad: str,
                 d_profile: str, d_url: str) -> tuple[str, str, str, str, str, str]:
    """返回 (profile, 生效端点, autocad 端点, zwcad 端点, freecad 端点, 端点来源说明)。

    MCP_ENDPOINT_URL 只决定「连哪个端点」，不再顺手把档位打回 autocad：
    档位是界面上给用户看的实时状态，端点变了标签不变会直接误导三平台测试。
    """

    mcp_env = os.getenv("MCP_ENDPOINT_URL") or os.getenv("CAD_MCP_ENDPOINT_URL")
    profile_env = os.getenv("MCP_ENDPOINT_PROFILE") or os.getenv("CAD_PLATFORM_PROFILE")
    default_mcp = str(mcp_env or obj.get("mcp_endpoint_url") or d_url)
    autocad_url = str(obj.get("mcp_endpoint_autocad_url") or d_autocad or default_mcp)
    zwcad_url = str(obj.get("mcp_endpoint_zwcad_url") or d_zwcad or default_mcp)
    freecad_url = str(obj.get("mcp_endpoint_freecad_url") or d_freecad or default_mcp)
    profile = normalize_profile(profile_env or obj.get("mcp_endpoint_profile") or d_profile)
    note = ""
    if mcp_env:
        # 只覆盖当前档那一条。三条一起塌成同一个地址会有两个后果：
        # 切档变成纯装饰（连的还是原来那个实例），而且这个塌缩会被 save_config
        # 写回 config.toml —— 环境变量没了之后，配置文件里三档已经永久长成同一个端口了。
        before = {"autocad": autocad_url, "zwcad": zwcad_url, "freecad": freecad_url}[profile]
        if profile == "freecad":
            freecad_url = default_mcp
        elif profile == "zwcad":
            zwcad_url = default_mcp
        else:
            autocad_url = default_mcp
        if before != default_mcp:
            # 环境变量顶掉了这一档自己配好的端点，必须说出来：
            # 启动脚本写死 9100 时，用户把界面切到中望会被静默劫持回 AutoCAD 实例。
            note = (f"端点被环境变量 MCP_ENDPOINT_URL 指定为 {default_mcp}，"
                    f"已覆盖「{profile_label(profile)}」档配置的 {before}")
    active = resolve_endpoint(profile, autocad_url, zwcad_url, freecad_url)
    return profile, active, autocad_url, zwcad_url, freecad_url, note


@dataclass(slots=True)
class AppConfig:
    """类型封装。"""
    
    llm_provider: str
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    llm_temperature: float
    mcp_endpoint_url: str
    mcp_endpoint_autocad_url: str
    mcp_endpoint_freecad_url: str
    mcp_endpoint_profile: str
    chat_history_path: str
    chat_history_max_messages: int
    # 带默认值的字段一律放在无默认值字段之后：新增配置字段不该把既有调用点（按 11 个字段构造 AppConfig 的地方）全打断
    # 中望端点默认 9102（9100=AutoCAD 插件、9101=FreeCAD 工作台）
    mcp_endpoint_zwcad_url: str = "http://127.0.0.1:9102/mcp"
    # 只用于界面如实说明「生效端点是不是被环境变量顶过」；每次 load 现算，故意不写进 config.toml
    # （写盘就会留下一条与环境无关的过期说明，正是"静态文案被当成实时状态"那一类坑）
    mcp_endpoint_note: str = ""
    # off=今天这条单阶段回路；phases=命中技能即走规划/执行/复核三阶段
    agent_mode: str = "phases"
    # 单次请求的读空闲超时（秒）；只问「多久没吐新块」
    llm_timeout_seconds: float = 300.0
    # 三个阶段各自的墙钟（秒）：治「每秒挤一个字、永不结束」这种读空闲超时抓不到的挂
    # 执行阶段要装得下一整幅骨架：道路横断面一次 compute 出 70 个落图步骤，真机实测约 9 分钟
    # 上限放到这里，
    # 挂不挂的判据仍然是「有没有新记录产生」，不是这条墙钟。
    planner_deadline_seconds: float = 60.0
    builder_deadline_seconds: float = 1200.0
    reviewer_deadline_seconds: float = 60.0
    # 执行阶段的回合数与工具调用次数上限。这两个原来是模块里的硬编码常量（18 / 45），
    # 技能包自带的 `agent.builder_max_*` 优先级高于这里，见 agent_orchestrator。
    builder_max_iters: int = 120
    builder_max_tool_calls: int = 120
    # 整轮上限（秒）：跨阶段累加，超了就收口并说清是哪一阶段被掐
    turn_deadline_seconds: float = 2400.0
    # 上下文预算（token）：0 = 不限，也就是今天的行为。
    # 客户端读不到服务端的真实窗口，所以这个值只在用户明知自己那台配了多少时才设；
    # 设了之后它决定「这一次请求少带几轮」，不会把窗口写给模型（见 context_budget）。
    llm_context_tokens: int = 0
    # 单次取数上限（条）：0 = 不补。后端已「取数不设限制」，
    # 不传条数参数就是一次取全量；设了正数只是给模型一个分页默认，模型自己写了仍按它的。
    read_limit_default: int = 0
    # thinking 开关：auto=不带任何参数（服务端默认）；on/off=显式开关（网关实测只认
    # extra_body 里的 thinking.type）。强度值按模型人工填写（如 low/high），
    # 非空时作为 reasoning_effort 发出（实测只降 ~30%，介于开关之间）；空=不发。
    llm_thinking_mode: str = "auto"
    llm_thinking_effort: str = ""
    # 当前配置的思考强度可选项（设置里手填，逗号分隔）：生效值只是其中一个，
    # 对话右下「思考」下拉列的就是这份——不存顶层的话，不走模型库的手改配置会丢选项
    llm_thinking_effort_options: list[str] = field(default_factory=list)
    # 模型库（见 normalize_model_entry）：设置里维护，对话右下角下拉切换的就是它
    llm_models: list[dict[str, Any]] = field(default_factory=list)
    # 当前用的那条模型库条目的名字；空 = 顶层标量不是从库里来的（老配置就是这个状态）
    llm_active_model: str = ""
    # 开发者模式：默认 False=客户界面，工具页/日志页、原始端点与探测、开发计数、
    # 提示词里的排障规则都不出现；True 时与以前完全一致。它只 gate 显示与提示词，不动执行行为。
    developer_mode: bool = False

    @classmethod
    def default(cls) -> "AppConfig":
        """执行default相关逻辑。"""
        
        base = Path(__file__).resolve().parent
        obj = _load_toml(base / "config.default.toml")
        history_default = base / "chat_history.jsonl"
        profile, active_url, autocad_url, zwcad_url, freecad_url, note = _resolve_mcp(
            obj,
            d_autocad="http://127.0.0.1:9100/mcp",
            d_zwcad="http://127.0.0.1:9102/mcp",
            d_freecad="http://127.0.0.1:9101/mcp",
            d_profile="autocad",
            d_url="http://127.0.0.1:9100/mcp",
        )
        _effort, _effort_opts = _resolve_effort(obj, "", [])
        return cls(
            llm_provider=_value(obj, "llm_provider", "openai_compat", str),
            llm_base_url=_value(obj, "llm_base_url", "http://127.0.0.1:1234/v1", str),
            llm_api_key=_value(obj, "llm_api_key", "lm-studio", str),
            llm_model=_value(obj, "llm_model", "google/gemma-4-e4b", str),
            llm_temperature=_value(obj, "llm_temperature", 0.2, float),
            mcp_endpoint_url=active_url,
            mcp_endpoint_autocad_url=autocad_url,
            mcp_endpoint_freecad_url=freecad_url,
            mcp_endpoint_profile=profile,
            chat_history_path=_value(obj, "chat_history_path", str(history_default), str),
            chat_history_max_messages=_value(obj, "chat_history_max_messages", 40, int),
            mcp_endpoint_zwcad_url=zwcad_url,
            mcp_endpoint_note=note,
            agent_mode=_value(obj, "agent_mode", "phases", str),
            llm_timeout_seconds=_value(obj, "llm_timeout_seconds", 300.0, float),
            planner_deadline_seconds=_value(obj, "planner_deadline_seconds", cls.planner_deadline_seconds, float),
            builder_deadline_seconds=_value(obj, "builder_deadline_seconds", cls.builder_deadline_seconds, float),
            reviewer_deadline_seconds=_value(obj, "reviewer_deadline_seconds", cls.reviewer_deadline_seconds, float),
            builder_max_iters=_value(obj, "builder_max_iters", cls.builder_max_iters, int),
            builder_max_tool_calls=_value(obj, "builder_max_tool_calls", cls.builder_max_tool_calls, int),
            turn_deadline_seconds=_value(obj, "turn_deadline_seconds", cls.turn_deadline_seconds, float),
            llm_context_tokens=_value(obj, "llm_context_tokens", cls.llm_context_tokens, int),
            read_limit_default=_value(obj, "read_limit_default", cls.read_limit_default, int),
            llm_thinking_mode=_enum_value(obj, "llm_thinking_mode", "auto", THINKING_MODES),
            llm_thinking_effort=_effort,
            llm_thinking_effort_options=_effort_opts,
            llm_models=parse_model_entries(obj.get("llm_models")),
            llm_active_model=_value(obj, "llm_active_model", "", str).strip(),
            developer_mode=_bool_value(obj, "developer_mode", cls.developer_mode, DEVELOPER_MODE_ENV),
        )


_MCP_ENV_KEYS = ("MCP_ENDPOINT_URL", "CAD_MCP_ENDPOINT_URL",
                 "MCP_ENDPOINT_PROFILE", "CAD_PLATFORM_PROFILE")


def _pristine_defaults() -> "AppConfig":
    """config.default.toml 那份默认值，但**不掺环境变量**。

    load_config 要拿它给三档端点兜底；兜底里若已经混进了 env 覆盖，
    """

    saved = {k: os.environ.pop(k, None) for k in _MCP_ENV_KEYS}
    try:
        return AppConfig.default()
    finally:
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v


def load_config(config_path: Path) -> AppConfig:
    """加载load_config相关逻辑。"""
    
    base = _pristine_defaults()
    obj = _load_toml(config_path)
    profile, active_url, autocad_url, zwcad_url, freecad_url, note = _resolve_mcp(
        obj,
        d_autocad=base.mcp_endpoint_autocad_url,
        d_zwcad=base.mcp_endpoint_zwcad_url,
        d_freecad=base.mcp_endpoint_freecad_url,
        d_profile=base.mcp_endpoint_profile,
        d_url=base.mcp_endpoint_url,
    )
    effort, effort_opts = _resolve_effort(obj, base.llm_thinking_effort, base.llm_thinking_effort_options)
    return AppConfig(
        llm_provider=_value(obj, "llm_provider", base.llm_provider, str),
        llm_base_url=_value(obj, "llm_base_url", base.llm_base_url, str),
        llm_api_key=_value(obj, "llm_api_key", base.llm_api_key, str),
        llm_model=_value(obj, "llm_model", base.llm_model, str),
        llm_temperature=_value(obj, "llm_temperature", base.llm_temperature, float),
        mcp_endpoint_url=active_url,
        mcp_endpoint_autocad_url=autocad_url,
        mcp_endpoint_freecad_url=freecad_url,
        mcp_endpoint_profile=profile,
        chat_history_path=_value(obj, "chat_history_path", base.chat_history_path, str),
        chat_history_max_messages=_value(obj, "chat_history_max_messages", base.chat_history_max_messages, int),
        mcp_endpoint_zwcad_url=zwcad_url,
        mcp_endpoint_note=note,
        agent_mode=_value(obj, "agent_mode", base.agent_mode, str),
        llm_timeout_seconds=_value(obj, "llm_timeout_seconds", base.llm_timeout_seconds, float),
        planner_deadline_seconds=_value(obj, "planner_deadline_seconds", base.planner_deadline_seconds, float),
        builder_deadline_seconds=_value(obj, "builder_deadline_seconds", base.builder_deadline_seconds, float),
        reviewer_deadline_seconds=_value(obj, "reviewer_deadline_seconds", base.reviewer_deadline_seconds, float),
        builder_max_iters=_value(obj, "builder_max_iters", base.builder_max_iters, int),
        builder_max_tool_calls=_value(obj, "builder_max_tool_calls", base.builder_max_tool_calls, int),
        turn_deadline_seconds=_value(obj, "turn_deadline_seconds", base.turn_deadline_seconds, float),
        llm_context_tokens=_value(obj, "llm_context_tokens", base.llm_context_tokens, int),
        read_limit_default=_value(obj, "read_limit_default", base.read_limit_default, int),
        llm_thinking_mode=_enum_value(obj, "llm_thinking_mode", base.llm_thinking_mode, THINKING_MODES),
        llm_thinking_effort=effort,
        llm_thinking_effort_options=effort_opts,
        llm_models=parse_model_entries(obj.get("llm_models")),
        llm_active_model=_value(obj, "llm_active_model", base.llm_active_model, str).strip(),
        developer_mode=_bool_value(obj, "developer_mode", base.developer_mode, DEVELOPER_MODE_ENV),
    )


def save_config(config_path: Path, cfg: AppConfig) -> None:
    """保存save_config相关逻辑。"""
    
    config_path.parent.mkdir(parents=True, exist_ok=True)
    s = _dump_simple_toml(
        {
            "llm_provider": cfg.llm_provider,
            "llm_base_url": cfg.llm_base_url,
            "llm_api_key": cfg.llm_api_key,
            "llm_model": cfg.llm_model,
            "llm_temperature": cfg.llm_temperature,
            "mcp_endpoint_url": cfg.mcp_endpoint_url,
            "mcp_endpoint_autocad_url": cfg.mcp_endpoint_autocad_url,
            "mcp_endpoint_freecad_url": cfg.mcp_endpoint_freecad_url,
            "mcp_endpoint_zwcad_url": cfg.mcp_endpoint_zwcad_url,
            "mcp_endpoint_profile": cfg.mcp_endpoint_profile,
            "chat_history_path": cfg.chat_history_path,
            "chat_history_max_messages": cfg.chat_history_max_messages,
            "agent_mode": cfg.agent_mode,
            "llm_timeout_seconds": cfg.llm_timeout_seconds,
            "planner_deadline_seconds": cfg.planner_deadline_seconds,
            "builder_deadline_seconds": cfg.builder_deadline_seconds,
            "reviewer_deadline_seconds": cfg.reviewer_deadline_seconds,
            "builder_max_iters": cfg.builder_max_iters,
            "builder_max_tool_calls": cfg.builder_max_tool_calls,
            "turn_deadline_seconds": cfg.turn_deadline_seconds,
            "llm_context_tokens": cfg.llm_context_tokens,
            "read_limit_default": cfg.read_limit_default,
            "llm_thinking_mode": cfg.llm_thinking_mode,
            "llm_thinking_effort": cfg.llm_thinking_effort,
            "llm_thinking_effort_options": ",".join(cfg.llm_thinking_effort_options or []),
            # 模型库写成一行 JSON 字符串：_dump_simple_toml 只认标量，别给它加嵌套表的新分支
            "llm_models": json.dumps(cfg.llm_models or [], ensure_ascii=False),
            "llm_active_model": cfg.llm_active_model,
            # 保存设置时要把开发模式带回去：丢了它，界面上开着的开发模式会被这次写盘关掉
            "developer_mode": cfg.developer_mode,
        }
    )
    config_path.write_text(s, encoding="utf-8")
