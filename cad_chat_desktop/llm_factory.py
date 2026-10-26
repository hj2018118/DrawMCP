"""模块功能封装。"""

from __future__ import annotations

from cad_chat_desktop.config import AppConfig

# 模型服务挂住（实测 LM Studio 会吊着不返回）时，一轮对话不能无限期转圈：
# 流式下这是逐段的读空闲超时，卡住即报错，界面才能给出可见交代。
# 300 是自检门 B8 允许的上沿；比这更长的任务要靠 agent_runtime 的阶段墙钟收口，
# 因为读空闲超时只问「多久没吐新块」，一个每秒挤一个字的模型永远触发不了它。
LLM_REQUEST_TIMEOUT_SECONDS = 300.0
LLM_MAX_RETRIES = 1


def create_llm(cfg: AppConfig):
    """创建create_llm相关逻辑。"""
    
    if cfg.llm_provider not in {"openai_compat", "openai"}:
        raise ValueError(f"Unsupported llm_provider: {cfg.llm_provider}")
    from langchain_openai import ChatOpenAI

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
    )

