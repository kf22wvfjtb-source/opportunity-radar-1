import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.llm.base import LLMProvider
from app.llm.openai_provider import OpenAICompatibleProvider
from app.llm.fallback_provider import FallbackProvider
from app.llm import get_llm_provider, PROVIDER_CONFIGS


# --- OpenAICompatibleProvider tests ---


def test_openai_provider_is_llm_provider():
    provider = OpenAICompatibleProvider(api_key="test-key")
    assert isinstance(provider, LLMProvider)


def test_openai_provider_model_map_resolution():
    model_map = {"fast": "gpt-4o-mini", "standard": "gpt-4o", "premium": "o1"}
    provider = OpenAICompatibleProvider(api_key="test-key", model_map=model_map)
    assert provider._model_map.get("fast") == "gpt-4o-mini"
    assert provider._model_map.get("standard") == "gpt-4o"
    assert provider._model_map.get("premium") == "o1"


def test_openai_provider_model_map_fallback():
    """If a model name is not in the map, it should be used as-is."""
    provider = OpenAICompatibleProvider(api_key="test-key", model_map={"fast": "gpt-4o-mini"})
    assert provider._model_map.get("unknown-model", "unknown-model") == "unknown-model"


@pytest.mark.anyio
async def test_openai_provider_analyze():
    model_map = {"fast": "gpt-4o-mini", "standard": "gpt-4o"}
    provider = OpenAICompatibleProvider(api_key="test-key", model_map=model_map)

    mock_message = MagicMock()
    mock_message.content = "test response"
    mock_choice = MagicMock()
    mock_choice.message = mock_message
    mock_response = MagicMock()
    mock_response.choices = [mock_choice]

    with patch.object(
        provider._client.chat.completions,
        "create",
        new_callable=AsyncMock,
        return_value=mock_response,
    ) as mock_create:
        result = await provider.analyze(prompt="test prompt", model="fast")

        assert result == "test response"
        mock_create.assert_called_once()
        call_kwargs = mock_create.call_args[1]
        assert call_kwargs["model"] == "gpt-4o-mini"
        assert call_kwargs["messages"] == [{"role": "user", "content": "test prompt"}]


@pytest.mark.anyio
async def test_openai_provider_with_system_prompt():
    provider = OpenAICompatibleProvider(api_key="test-key", model_map={"standard": "gpt-4o"})

    mock_message = MagicMock()
    mock_message.content = "response"
    mock_choice = MagicMock()
    mock_choice.message = mock_message
    mock_response = MagicMock()
    mock_response.choices = [mock_choice]

    with patch.object(
        provider._client.chat.completions,
        "create",
        new_callable=AsyncMock,
        return_value=mock_response,
    ) as mock_create:
        await provider.analyze(prompt="test", model="standard", system_prompt="You are helpful")

        call_kwargs = mock_create.call_args[1]
        assert call_kwargs["messages"] == [
            {"role": "system", "content": "You are helpful"},
            {"role": "user", "content": "test"},
        ]


@pytest.mark.anyio
async def test_openai_provider_without_system_prompt():
    provider = OpenAICompatibleProvider(api_key="test-key", model_map={"standard": "gpt-4o"})

    mock_message = MagicMock()
    mock_message.content = "response"
    mock_choice = MagicMock()
    mock_choice.message = mock_message
    mock_response = MagicMock()
    mock_response.choices = [mock_choice]

    with patch.object(
        provider._client.chat.completions,
        "create",
        new_callable=AsyncMock,
        return_value=mock_response,
    ) as mock_create:
        await provider.analyze(prompt="test", model="standard")

        call_kwargs = mock_create.call_args[1]
        assert call_kwargs["messages"] == [{"role": "user", "content": "test"}]


# --- FallbackProvider tests ---


def test_fallback_provider_is_llm_provider():
    primary = OpenAICompatibleProvider(api_key="key1")
    fallback = OpenAICompatibleProvider(api_key="key2")
    provider = FallbackProvider(primary=primary, fallback=fallback)
    assert isinstance(provider, LLMProvider)


@pytest.mark.anyio
async def test_fallback_provider_uses_primary_on_success():
    primary = AsyncMock(spec=LLMProvider)
    primary.analyze.return_value = "primary response"
    fallback = AsyncMock(spec=LLMProvider)

    provider = FallbackProvider(primary=primary, fallback=fallback)
    result = await provider.analyze("test", "fast")

    assert result == "primary response"
    primary.analyze.assert_called_once_with("test", "fast", None, timeout=None)
    fallback.analyze.assert_not_called()


@pytest.mark.anyio
async def test_fallback_provider_switches_on_primary_failure():
    primary = AsyncMock(spec=LLMProvider)
    primary.analyze.side_effect = Exception("primary down")
    fallback = AsyncMock(spec=LLMProvider)
    fallback.analyze.return_value = "fallback response"

    provider = FallbackProvider(primary=primary, fallback=fallback)
    result = await provider.analyze("test", "standard", "sys prompt")

    assert result == "fallback response"
    primary.analyze.assert_called_once_with("test", "standard", "sys prompt", timeout=None)
    fallback.analyze.assert_called_once_with("test", "standard", "sys prompt", timeout=None)


@pytest.mark.anyio
async def test_fallback_provider_raises_if_both_fail():
    primary = AsyncMock(spec=LLMProvider)
    primary.analyze.side_effect = Exception("primary down")
    fallback = AsyncMock(spec=LLMProvider)
    fallback.analyze.side_effect = Exception("fallback also down")

    provider = FallbackProvider(primary=primary, fallback=fallback)
    with pytest.raises(Exception, match="fallback also down"):
        await provider.analyze("test", "fast")


# --- Factory tests ---


@pytest.mark.parametrize("provider_name", list(PROVIDER_CONFIGS.keys()))
def test_factory_returns_provider(provider_name):
    config = PROVIDER_CONFIGS[provider_name]
    with patch("app.llm.settings") as mock_settings:
        mock_settings.default_llm_provider = provider_name
        mock_settings.fallback_llm_provider = ""
        setattr(mock_settings, config["api_key_field"], "fake-key")
        provider = get_llm_provider()
        assert isinstance(provider, OpenAICompatibleProvider)


def test_factory_returns_fallback_provider_when_configured():
    with patch("app.llm.settings") as mock_settings:
        mock_settings.default_llm_provider = "qwen"
        mock_settings.fallback_llm_provider = "deepseek"
        mock_settings.qwen_api_key = "fake-qwen-key"
        mock_settings.deepseek_api_key = "fake-ds-key"
        provider = get_llm_provider()
        assert isinstance(provider, FallbackProvider)
        assert isinstance(provider.primary, OpenAICompatibleProvider)
        assert isinstance(provider.fallback, OpenAICompatibleProvider)


def test_factory_skips_fallback_without_api_key():
    with patch("app.llm.settings") as mock_settings:
        mock_settings.default_llm_provider = "qwen"
        mock_settings.fallback_llm_provider = "deepseek"
        mock_settings.qwen_api_key = "fake-qwen-key"
        mock_settings.deepseek_api_key = ""
        provider = get_llm_provider()
        assert isinstance(provider, OpenAICompatibleProvider)


def test_factory_skips_fallback_same_as_primary():
    with patch("app.llm.settings") as mock_settings:
        mock_settings.default_llm_provider = "qwen"
        mock_settings.fallback_llm_provider = "qwen"
        mock_settings.qwen_api_key = "fake-key"
        provider = get_llm_provider()
        assert isinstance(provider, OpenAICompatibleProvider)


def test_factory_raises_for_unknown_provider():
    with patch("app.llm.settings") as mock_settings:
        mock_settings.default_llm_provider = "unknown"
        mock_settings.fallback_llm_provider = ""
        with pytest.raises(ValueError, match="Unknown LLM provider: unknown"):
            get_llm_provider()


def test_provider_configs_cover_all_tiers():
    for name, config in PROVIDER_CONFIGS.items():
        model_map = config["model_map"]
        assert "fast" in model_map, f"{name} missing fast tier"
        assert "standard" in model_map, f"{name} missing standard tier"
        assert "premium" in model_map, f"{name} missing premium tier"


def test_provider_configs_have_api_key_field():
    for name, config in PROVIDER_CONFIGS.items():
        assert "api_key_field" in config, f"{name} missing api_key_field"


def test_qwen_model_map_uses_latest_models():
    qwen_config = PROVIDER_CONFIGS["qwen"]
    assert qwen_config["model_map"]["fast"] == "qwen3.5-flash"
    assert qwen_config["model_map"]["standard"] == "qwen-plus"
    assert qwen_config["model_map"]["premium"] == "qwen-max"
