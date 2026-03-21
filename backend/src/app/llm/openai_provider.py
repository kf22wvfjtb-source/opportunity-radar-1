import asyncio
import logging
from collections.abc import AsyncIterator

import httpx
import openai

from app.config import settings
from app.llm.base import LLMProvider

logger = logging.getLogger(__name__)

_RETRYABLE = (
    openai.APITimeoutError,
    openai.APIConnectionError,
    openai.RateLimitError,
    openai.InternalServerError,
    httpx.ReadTimeout,
    httpx.ConnectTimeout,
)

MAX_RETRIES = 3
BACKOFF_BASE = 2  # seconds


def _create_async_client(**kwargs):
    """Create AsyncOpenAI client, using Langfuse drop-in if configured."""
    if settings.langfuse_public_key:
        from langfuse.openai import AsyncOpenAI
    else:
        from openai import AsyncOpenAI
    return AsyncOpenAI(**kwargs)


class OpenAICompatibleProvider(LLMProvider):
    def __init__(self, api_key: str, base_url: str | None = None, model_map: dict[str, str] | None = None):
        kwargs: dict = {"api_key": api_key, "timeout": 120.0}
        if base_url:
            kwargs["base_url"] = base_url
        self._client = _create_async_client(**kwargs)
        self._model_map = model_map or {}

    async def analyze(self, prompt: str, model: str = "standard", system_prompt: str | None = None, timeout: float | None = None, **extra) -> str:
        model_id = self._model_map.get(model, model)
        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        logger.info(f"LLM call: model={model_id}, prompt_len={len(prompt)}")
        last_error: Exception | None = None
        kwargs: dict = {"model": model_id, "messages": messages}
        # Only set max_tokens when the caller explicitly requests it.
        # DashScope docs recommend omitting it with structured output to
        # avoid truncating long JSON responses.
        max_tokens = extra.pop("max_tokens", None)
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        if timeout is not None:
            kwargs["timeout"] = timeout
        # Route DashScope-specific params to extra_body
        extra_body = extra.pop("extra_body", {})
        if extra.pop("enable_search", None):
            extra_body["enable_search"] = True
        # Disable thinking mode by default for the fast tier (qwen3.5-flash).
        # Thinking generates thousands of extra tokens with no benefit for
        # classification / extraction tasks, causing 30-90s latency per call.
        if model == "fast" and "enable_thinking" not in extra_body:
            extra_body["enable_thinking"] = False
        if extra_body:
            kwargs["extra_body"] = extra_body
        # Forward remaining extra API params (response_format, temperature, etc.)
        kwargs.update(extra)
        for attempt in range(MAX_RETRIES):
            try:
                response = await self._client.chat.completions.create(**kwargs)
                usage = response.usage
                if usage:
                    logger.info(f"LLM done: model={model_id}, tokens={usage.prompt_tokens}+{usage.completion_tokens}")
                return response.choices[0].message.content
            except _RETRYABLE as e:
                last_error = e
                wait = BACKOFF_BASE ** attempt
                logger.warning(
                    f"LLM API error (attempt {attempt + 1}/{MAX_RETRIES}): {e!r}, retrying in {wait}s"
                )
                await asyncio.sleep(wait)
        raise last_error  # type: ignore[misc]

    async def analyze_stream(
        self, prompt: str, model: str = "standard", system_prompt: str | None = None, timeout: float | None = None, **extra
    ) -> AsyncIterator[str]:
        model_id = self._model_map.get(model, model)
        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        logger.info(f"LLM stream: model={model_id}, prompt_len={len(prompt)}")
        kwargs: dict = {
            "model": model_id,
            "messages": messages,
            "stream": True,
        }
        max_tokens = extra.pop("max_tokens", None)
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        if timeout is not None:
            kwargs["timeout"] = timeout
        extra_body = extra.pop("extra_body", {})
        if extra.pop("enable_search", None):
            extra_body["enable_search"] = True
        # Mirror analyze(): disable thinking for fast tier by default
        if model == "fast" and "enable_thinking" not in extra_body:
            extra_body["enable_thinking"] = False
        if extra_body:
            kwargs["extra_body"] = extra_body
        kwargs.update(extra)

        response = await self._client.chat.completions.create(**kwargs)
        async for chunk in response:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content
