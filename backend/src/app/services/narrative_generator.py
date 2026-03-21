"""Generate a user-facing narrative summary from active facts."""

import time
import uuid
import logging
from collections.abc import AsyncIterator

from app.llm.base import LLMProvider
from app.repos.fact_repo import FactRepo
from app.repos.preference_repo import PreferenceRepo

logger = logging.getLogger(__name__)

NARRATIVE_TIMEOUT = 30.0  # seconds — short task, no need for 120s default


class NarrativeGenerator:
    def __init__(self, llm: LLMProvider, fact_repo: FactRepo, preference_repo: PreferenceRepo):
        self.llm = llm
        self.fact_repo = fact_repo
        self.preference_repo = preference_repo

    async def _build_prompt(self, user_id: uuid.UUID, language: str = "zh") -> str | None:
        """Build the LLM prompt from active facts. Returns None if no facts."""
        facts = await self.fact_repo.get_active_facts(user_id)
        if not facts:
            return None

        sorted_facts = sorted(
            facts,
            key=lambda f: FactRepo.compute_confidence(f),
            reverse=True,
        )

        facts_text = "\n".join(
            f"- {f.fact} (source: {f.source}, evidence: {f.evidence_count}, category: {f.category or 'unknown'})"
            for f in sorted_facts
        )

        lang_instruction = "用中文回答。" if language == "zh" else f"Respond in {language}."

        return f"""Based on the following known facts about a user, write a concise narrative summary (2-4 sentences) from the system's perspective describing what we understand about this user's preferences and background.

Use **bold** for key interests and preferences. Use ~~strikethrough~~ for things they explicitly don't want.

Facts:
{facts_text}

{lang_instruction}

Write ONLY the narrative paragraph, nothing else. Do not start with "Based on..." or "According to...". Start directly with describing the user (e.g., "你是一位..." or "You are a...")."""

    async def generate(self, user_id: uuid.UUID, language: str = "zh") -> str:
        """Generate a narrative summary from all active facts."""
        prompt = await self._build_prompt(user_id, language)
        if not prompt:
            return ""

        try:
            t0 = time.monotonic()
            response = await self.llm.analyze(
                prompt=prompt,
                model="fast",
                timeout=NARRATIVE_TIMEOUT,
                extra_body={"enable_thinking": False},
            )
            elapsed = time.monotonic() - t0
            logger.info(f"Narrative generated in {elapsed:.1f}s")
            return response.strip()
        except Exception as e:
            logger.warning(f"Narrative generation failed: {e}")
            raise

    async def generate_stream(self, user_id: uuid.UUID, language: str = "zh") -> AsyncIterator[str]:
        """Stream narrative summary token-by-token."""
        prompt = await self._build_prompt(user_id, language)
        if not prompt:
            return

        t0 = time.monotonic()
        async for chunk in self.llm.analyze_stream(
            prompt=prompt,
            model="fast",
            timeout=NARRATIVE_TIMEOUT,
            extra_body={"enable_thinking": False},
        ):
            yield chunk
        elapsed = time.monotonic() - t0
        logger.info(f"Narrative streamed in {elapsed:.1f}s")
