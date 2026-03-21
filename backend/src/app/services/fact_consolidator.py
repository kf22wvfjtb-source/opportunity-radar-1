"""
Periodically consolidates user facts: merges duplicates, resolves contradictions,
retires stale facts. Runs every 10 new feedbacks or before each pipeline run.
"""

import uuid
import logging

from app.llm.json_utils import extract_json
from app.repos.fact_repo import FactRepo

logger = logging.getLogger(__name__)

CONSOLIDATION_THRESHOLD = 10  # Consolidate after this many new feedbacks

_LANG_NAMES = {"zh": "Chinese", "en": "English", "ja": "Japanese"}


def _consolidate_system_prompt(language: str) -> str:
    base = (
        "You are consolidating a user's preference facts. Merge duplicates, resolve "
        "contradictions, and retire stale facts. Output a clean, deduplicated list."
    )
    if language == "zh":
        return base + " 用中文输出 fact 内容。"
    return base + f" Write fact content in {_LANG_NAMES.get(language, language)}."

CONSOLIDATE_PROMPT = """Review and consolidate these user preference facts.
Each fact has metadata: evidence_count (how many feedbacks support it),
contradict_count (how many feedbacks contradict it), and recency.

## Current Facts
{facts_text}

## User's Self-Description (HIGHEST PRIORITY — always preserved)
{stated_profile}

Rules:
1. Merge semantically duplicate facts into one (combine evidence counts)
2. If a fact has high contradict_count relative to evidence_count, retire it
3. If two facts contradict each other, keep the one with more recent evidence
4. User's self-description facts always take precedence over learned facts
5. Keep the list concise: max 20 facts
6. Preserve the factual content — only improve wording for clarity
7. Facts with category "exclusion" (negative preferences) should be preserved unless contradicted by strong positive evidence

Respond ONLY with valid JSON:
{{
  "consolidated_facts": [
    {{
      "fact": "the consolidated fact text",
      "source": "stated or learned or onboarding",
      "category": "interest or goal or background or exclusion",
      "evidence_count": 5,
      "merged_from": [0, 3]
    }}
  ]
}}

- "category" MUST be one of: "interest", "goal", "background", "exclusion". Preserve the original category — especially "exclusion" facts.
- "merged_from" is a list of original fact indices that were merged into this consolidated fact.
"""


class FactConsolidator:
    def __init__(self, llm, fact_repo: FactRepo):
        self.llm = llm
        self.fact_repo = fact_repo

    async def consolidate(
        self, user_id: uuid.UUID, stated_profile: str = "", language: str = "zh",
    ) -> list[dict]:
        """Consolidate all active facts for a user. Returns new fact list."""
        try:
            existing = await self.fact_repo.get_active_facts(user_id)
            if len(existing) <= 3:
                return [{"fact": f.fact, "source": f.source} for f in existing]

            facts_text = "\n".join(
                f"[{i}] (source={f.source}, category={f.category or 'interest'}, "
                f"evidence={f.evidence_count}, "
                f"contradictions={f.contradict_count}, "
                f"last_reinforced={f.last_reinforced_at.strftime('%Y-%m-%d')}): {f.fact}"
                for i, f in enumerate(existing)
            )

            prompt = CONSOLIDATE_PROMPT.format(
                facts_text=facts_text,
                stated_profile=stated_profile or "No self-description provided.",
            )

            response = await self.llm.analyze(
                prompt=prompt,
                model="standard",
                system_prompt=_consolidate_system_prompt(language),
            )

            data = extract_json(response)
            if not data or "consolidated_facts" not in data:
                logger.warning("Consolidation LLM returned invalid JSON, skipping")
                return []

            # Build index of original facts for merging evidence_refs
            existing_by_idx = {i: f for i, f in enumerate(existing)}

            new_facts = []
            for item in data["consolidated_facts"][:20]:
                # Merge evidence_refs from original facts
                merged_refs = []
                merged_evidence = 0
                for idx in item.get("merged_from", []):
                    orig = existing_by_idx.get(idx)
                    if orig:
                        merged_refs.extend(orig.evidence_refs or [])
                        merged_evidence += orig.evidence_count

                # Validate category
                category = item.get("category")
                if category not in ("interest", "goal", "background", "exclusion"):
                    category = "interest"

                new_facts.append({
                    "user_id": user_id,
                    "fact": item["fact"],
                    "source": item.get("source", "learned"),
                    "category": category,
                    "evidence_refs": merged_refs,
                    "evidence_count": merged_evidence or item.get("evidence_count", 1),
                })

            await self.fact_repo.replace_all_active(user_id, new_facts)
            return data["consolidated_facts"]

        except Exception as e:
            logger.warning(f"Fact consolidation failed (non-critical): {e}")
            return []
