"""LLM 工厂 — 按场景创建 ChatOpenAI，统一走模型管理配置（PRD v2.0 八.1）。

优先级：模型管理（data/llm_models.json）场景路由/默认模型
      → .env 单模型配置（zhipu 优先 → OLLAMA）。

各调用点通过 scenario 指定业务场景：
  chat（智能对话）/ root_cause（根因诊断）/ wiki（知识库生成）/ analysis（分析问答）
"""

import logging

logger = logging.getLogger(__name__)


def create_chat_model(scenario: str = "chat", timeout: int = 120, max_retries: int = 1):
    """按场景创建 LLM 实例。

    模型管理条目未配置时回退 .env 配置，保证零配置向后兼容。
    """
    from src.services import llm_model_service

    config = llm_model_service.get_chat_config(scenario)
    if config is None:
        # 回退：.env 单模型配置
        from src.config import get_settings
        from langchain_openai import ChatOpenAI
        settings = get_settings()
        return ChatOpenAI(
            base_url=settings.active_llm_base_url,
            api_key=settings.active_llm_api_key,
            model=settings.active_llm_model_name,
            temperature=settings.llm_temperature,
            timeout=timeout,
            max_retries=max_retries,
        )

    from langchain_openai import ChatOpenAI
    kwargs = {
        "base_url": config["base_url"],
        "api_key": config["api_key"],
        "model": config["model"],
        "temperature": config.get("temperature", 0.3),
        "timeout": config.get("timeout") or timeout,
        "max_retries": max_retries,
    }
    extra_body = config.get("extra_body")
    if extra_body:
        # 推理型模型思考模式开关等，透传给 OpenAI 兼容端点
        kwargs["extra_body"] = extra_body
    return ChatOpenAI(**kwargs)
