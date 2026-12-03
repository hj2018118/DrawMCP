"""模块功能封装。"""

from __future__ import annotations

from cad_chat_desktop.config import AppConfig, split_effort_options

# 模型服务挂住（实测 LM Studio 会吊着不返回）时，一轮对话不能无限期转圈：
# 流式下这是逐段的读空闲超时，卡住即报错，界面才能给出可见交代。
# 300 是自检门 B8 允许的上沿；比这更长的任务要靠 agent_runtime 的阶段墙钟收口，
# 因为读空闲超时只问「多久没吐新块」，一个每秒挤一个字的模型永远触发不了它。
LLM_REQUEST_TIMEOUT_SECONDS = 300.0
LLM_MAX_RETRIES = 1


def _install_tolerant_sse_decoder() -> None:
    """让 openai 的 SSE 解码器丢掉空事件：网关的排队帧不该掐断整条流。

    实测网关排队时在首个 data 帧前先吐 `retry: 3000` 和 `: queue position 1 / waiting 0s`，
    再接一个空行。openai 的 SSEDecoder 见 `_retry` 非空就在空行上派发事件，派出一个
    data="" 的假事件，下游 `Stream.__stream__` 对它 `json.loads("")`，抛
    `Expecting value: line 1 column 1 (char 0)`——流 0.1s 即断，agent_runtime 只能退回
    非流式重发一次。而网关按 key 限「并行请求数=1」，被掐断的那条流在服务端仍占着生成槽，
    补发的那条要排在其后，于是每次 LLM 往返付了两次排队生成（画图一轮 165s 的主因）。

    WHATWG 规范里 data 缓冲区为空就不派发事件，这里只是把厂商解码器拉回规范：
    空事件就地丢掉，流继续读到真正的 data 帧，不重发、不重复占用生成槽。
    """

    from openai import _streaming

    decoder_cls = getattr(_streaming, "SSEDecoder", None)
    if decoder_cls is None or getattr(decoder_cls.decode, "_cad_tolerant", False):
        return

    base_decode = decoder_cls.decode

    def decode(self, line: str):
        sse = base_decode(self, line)
        # data 只有空白也照样会炸 json.loads，一并丢掉
        if sse is not None and not sse.data.strip():
            return None
        return sse

    decode._cad_tolerant = True
    decoder_cls.decode = decode


def _thinking_kwargs(cfg: AppConfig) -> dict:
    """把界面上的 thinking 档位翻成请求参数（网关实测结论，别再试别的写法）。

    实测（qwen3.8-flash-next-iq3_s @ 192.168.1.40:18880）：
    - 只有 extra_body 里的 `thinking: {"type": "disabled"}` 能彻底关掉 thinking：
      builder 单步 65–90s → 0.6–13s，completion 5.4k → 15 tokens；`enable_thinking:false` 完全无效。
    - `reasoning_effort` 只降约三成 thinking；各模型认的强度值各不相同，
      所以强度不预设枚举，由用户人工填写（空=不发），见设置里的「思考强度」。

    组合规则：off 一票否决（不思考就不该再发强度）；on/auto 下强度非空就发 reasoning_effort。
    """

    mode = str(getattr(cfg, "llm_thinking_mode", "auto") or "auto")
    effort = str(getattr(cfg, "llm_thinking_effort", "") or "").strip()
    # 顶层生效值只该是单值；老配置里若手填过 "low,high" 这种多值，取首个发参
    opts = split_effort_options(effort)
    effort = opts[0] if opts else ""
    if mode not in {"auto", "on", "off"}:
        mode = "auto"

    kwargs: dict = {}
    extra_body: dict = {}
    if mode == "off":
        return {"extra_body": {"thinking": {"type": "disabled"}}}
    if mode == "on":
        extra_body["thinking"] = {"type": "enabled"}
    if effort:
        kwargs["reasoning_effort"] = effort
    if extra_body:
        kwargs["extra_body"] = extra_body
    return kwargs


def create_llm(cfg: AppConfig):
    """创建create_llm相关逻辑。"""
    
    if cfg.llm_provider not in {"openai_compat", "openai"}:
        raise ValueError(f"Unsupported llm_provider: {cfg.llm_provider}")
    from langchain_openai import ChatOpenAI

    _install_tolerant_sse_decoder()

    # 超时以配置为准：界面上调它的人不该只能改源码常量
    timeout = getattr(cfg, "llm_timeout_seconds", None)
    try:
        timeout = float(timeout) if timeout else LLM_REQUEST_TIMEOUT_SECONDS
    except Exception:
        timeout = LLM_REQUEST_TIMEOUT_SECONDS

    return ChatOpenAI(
        base_url=cfg.llm_base_url,
        api_key=cfg.llm_api_key,
        model=cfg.llm_model,
        temperature=cfg.llm_temperature,
        timeout=timeout,
        max_retries=LLM_MAX_RETRIES,
        **_thinking_kwargs(cfg),
    )

