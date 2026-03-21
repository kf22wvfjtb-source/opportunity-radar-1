import pytest
from unittest.mock import AsyncMock, patch, MagicMock


@pytest.mark.asyncio
async def test_enable_search_routed_to_extra_body():
    """Verify enable_search kwarg is passed through as extra_body."""
    from app.llm.openai_provider import OpenAICompatibleProvider

    provider = OpenAICompatibleProvider(
        api_key="test-key",
        base_url="https://test.com/v1",
        model_map={"standard": "test-model"},
    )

    mock_choice = MagicMock()
    mock_choice.message.content = '{"test": true}'
    mock_response = MagicMock()
    mock_response.choices = [mock_choice]
    mock_response.usage = None

    with patch.object(
        provider._client.chat.completions,
        "create",
        new_callable=AsyncMock,
        return_value=mock_response,
    ) as mock_create:
        await provider.analyze("test prompt", model="standard", enable_search=True)
        call_kwargs = mock_create.call_args[1]
        assert call_kwargs.get("extra_body", {}).get("enable_search") is True
        # enable_search should NOT be a top-level kwarg
        assert "enable_search" not in call_kwargs


@pytest.mark.asyncio
async def test_without_enable_search_no_extra_body():
    """Verify no extra_body when enable_search not passed."""
    from app.llm.openai_provider import OpenAICompatibleProvider

    provider = OpenAICompatibleProvider(
        api_key="test-key",
        base_url="https://test.com/v1",
        model_map={"standard": "test-model"},
    )

    mock_choice = MagicMock()
    mock_choice.message.content = '{"test": true}'
    mock_response = MagicMock()
    mock_response.choices = [mock_choice]
    mock_response.usage = None

    with patch.object(
        provider._client.chat.completions,
        "create",
        new_callable=AsyncMock,
        return_value=mock_response,
    ) as mock_create:
        await provider.analyze("test prompt", model="standard")
        call_kwargs = mock_create.call_args[1]
        assert "extra_body" not in call_kwargs


@pytest.mark.asyncio
async def test_explicit_extra_body_preserved():
    """Verify explicit extra_body is preserved and merged with enable_search."""
    from app.llm.openai_provider import OpenAICompatibleProvider

    provider = OpenAICompatibleProvider(
        api_key="test-key",
        base_url="https://test.com/v1",
        model_map={"standard": "test-model"},
    )

    mock_choice = MagicMock()
    mock_choice.message.content = '{"test": true}'
    mock_response = MagicMock()
    mock_response.choices = [mock_choice]
    mock_response.usage = None

    with patch.object(
        provider._client.chat.completions,
        "create",
        new_callable=AsyncMock,
        return_value=mock_response,
    ) as mock_create:
        await provider.analyze(
            "test prompt",
            model="standard",
            enable_search=True,
            extra_body={"custom_param": "value"},
        )
        call_kwargs = mock_create.call_args[1]
        assert call_kwargs["extra_body"]["enable_search"] is True
        assert call_kwargs["extra_body"]["custom_param"] == "value"
