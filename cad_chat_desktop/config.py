"""模块功能封装。"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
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
        }
    )
    config_path.write_text(s, encoding="utf-8")
