from abc import ABC, abstractmethod
from collections.abc import AsyncIterator


class LLMProvider(ABC):
    @abstractmethod
    async def analyze(self, prompt: str, model: str = "standard", system_prompt: str | None = None, timeout: float | None = None, **kwargs) -> str:
        """Send a prompt to the LLM and return the response text.

        Args:
            timeout: Per-call timeout in seconds. Overrides the client default if set.
            **kwargs: Extra parameters forwarded to the API call
                (e.g. response_format, temperature, max_tokens).
        """
        ...

    async def analyze_stream(
        self, prompt: str, model: str = "standard", system_prompt: str | None = None, timeout: float | None = None, **kwargs
    ) -> AsyncIterator[str]:
        """Stream LLM response token-by-token. Default: falls back to non-streaming."""
        result = await self.analyze(prompt, model, system_prompt, timeout=timeout, **kwargs)
        yield result
