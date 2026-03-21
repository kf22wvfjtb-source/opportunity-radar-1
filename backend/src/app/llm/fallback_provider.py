import logging
from collections.abc import AsyncIterator

from app.llm.base import LLMProvider

logger = logging.getLogger(__name__)


class FallbackProvider(LLMProvider):
    """Wraps a primary and fallback LLMProvider.

    Tries the primary provider first (which has its own retry logic).
    If the primary raises any exception, logs a warning and retries
    the same request against the fallback provider.
    """

    def __init__(self, primary: LLMProvider, fallback: LLMProvider):
        self.primary = primary
        self.fallback = fallback

    async def analyze(
        self,
        prompt: str,
        model: str = "standard",
        system_prompt: str | None = None,
        timeout: float | None = None,
        **kwargs,
    ) -> str:
        try:
            return await self.primary.analyze(prompt, model, system_prompt, timeout=timeout, **kwargs)
        except Exception as exc:
            logger.warning(
                f"Primary LLM provider failed after retries: {exc!r}, "
                f"switching to fallback provider"
            )
            return await self.fallback.analyze(prompt, model, system_prompt, timeout=timeout, **kwargs)

    async def analyze_stream(
        self,
        prompt: str,
        model: str = "standard",
        system_prompt: str | None = None,
        timeout: float | None = None,
        **kwargs,
    ) -> AsyncIterator[str]:
        yielded_any = False
        try:
            async for chunk in self.primary.analyze_stream(prompt, model, system_prompt, timeout=timeout, **kwargs):
                yielded_any = True
                yield chunk
        except Exception as exc:
            if yielded_any:
                raise  # can't recover mid-stream
            logger.warning(
                f"Primary LLM stream failed before tokens: {exc!r}, "
                f"switching to fallback provider"
            )
            async for chunk in self.fallback.analyze_stream(prompt, model, system_prompt, timeout=timeout, **kwargs):
                yield chunk
