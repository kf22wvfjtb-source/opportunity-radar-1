import logging

from app.config import settings
from app.llm.base import LLMProvider
from app.llm.openai_provider import OpenAICompatibleProvider
from app.llm.fallback_provider import FallbackProvider

logger = logging.getLogger(__name__)

PROVIDER_CONFIGS: dict[str, dict] = {
    "deepseek": {
        "api_key_field": "deepseek_api_key",
        "base_url": "https://api.deepseek.com",
        "model_map": {"fast": "deepseek-chat", "standard": "deepseek-chat", "premium": "deepseek-reasoner"},
    },
    "qwen": {
        "api_key_field": "qwen_api_key",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model_map": {"fast": "qwen3.5-flash", "standard": "qwen-plus", "premium": "qwen-max"},
    },
    "gpt": {
        "api_key_field": "openai_api_key",
        "base_url": None,
        "model_map": {"fast": "gpt-4o-mini", "standard": "gpt-4o", "premium": "o1"},
    },
    "gemini": {
        "api_key_field": "gemini_api_key",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "model_map": {"fast": "gemini-2.0-flash", "standard": "gemini-2.5-pro", "premium": "gemini-2.5-pro"},
    },
}


def _create_provider(provider_name: str) -> OpenAICompatibleProvider:
    """Create a single OpenAICompatibleProvider from config."""
    if provider_name == "openai":
        provider_name = "gpt"
    if provider_name not in PROVIDER_CONFIGS:
        raise ValueError(
            f"Unknown LLM provider: {provider_name}. "
            f"Available: {', '.join(PROVIDER_CONFIGS)}"
        )
    config = PROVIDER_CONFIGS[provider_name]
    api_key = getattr(settings, config["api_key_field"])
    return OpenAICompatibleProvider(
        api_key=api_key,
        base_url=config["base_url"],
        model_map=config["model_map"],
    )


def get_llm_provider() -> LLMProvider:
    primary_name = "gpt" if settings.default_llm_provider == "openai" else settings.default_llm_provider
    primary = _create_provider(primary_name)

    fallback_name = settings.fallback_llm_provider
    if fallback_name and fallback_name != primary_name and fallback_name in PROVIDER_CONFIGS:
        fallback_key = getattr(settings, PROVIDER_CONFIGS[fallback_name]["api_key_field"], "")
        if fallback_key:
            fallback = _create_provider(fallback_name)
            logger.info(
                f"LLM provider: {primary_name} "
                f"(fallback: {fallback_name})"
            )
            return FallbackProvider(primary=primary, fallback=fallback)

    logger.info(f"LLM provider: {primary_name} (no fallback)")
    return primary
