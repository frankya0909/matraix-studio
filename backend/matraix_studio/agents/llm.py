"""LLM 提供商解析：OpenAI 兼容接口（langchain-openai）或 Mock。"""

from __future__ import annotations

from langchain_core.language_models.chat_models import BaseChatModel

from matraix_studio.agents.mock_model import MockHandler, MockModel
from matraix_studio.config import Settings, get_settings


def build_chat_model(
    *,
    settings: Settings | None = None,
    model: str | None = None,
    temperature: float | None = None,
    mock_handler: MockHandler | None = None,
) -> BaseChatModel:
    """构建对话模型。provider=mock 或未配置 key 时返回 MockModel。"""
    s = settings or get_settings()
    provider = s.effective_provider()
    if provider == "mock":
        if mock_handler is None:
            from matraix_studio.agents.mock_handlers import default_handler

            mock_handler = default_handler
        return MockModel(handler=mock_handler)

    from langchain_openai import ChatOpenAI

    return ChatOpenAI(
        model=model or s.llm_model,
        api_key=s.openai_api_key or None,
        base_url=s.openai_base_url,
        temperature=s.judge_temperature if temperature is None else temperature,
        timeout=180,
        max_retries=2,
    )


def build_judge_model(settings: Settings | None = None, mock_handler: MockHandler | None = None) -> BaseChatModel:
    """裁判模型：默认与推理同源，温度更低。"""
    s = settings or get_settings()
    return build_chat_model(settings=s, model=s.judge_model, temperature=s.judge_temperature, mock_handler=mock_handler)
