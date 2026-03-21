"""
Extracts preference facts from user feedback events using LLM.
Real-time: called on each interested/dismissed/building action.
"""

import uuid
import logging
from datetime import datetime, timezone

from app.llm.json_utils import extract_json
from app.repos.fact_repo import FactRepo

logger = logging.getLogger(__name__)

_LANG_NAMES = {"zh": "Chinese", "en": "English", "ja": "Japanese"}


def _system_prompt(language: str) -> str:
    base = (
        "You extract user preference facts from their feedback on product opportunities. "
        "Be specific and evidence-based. Each fact should be a single, clear statement."
    )
    if language == "zh":
        return base + " 用中文输出 fact 内容。"
    return base + f" Write fact content in {_LANG_NAMES.get(language, language)}."

EXTRACT_PROMPT = """A user just marked an opportunity as "{action}".

## Opportunity
Title: {title}
Category: {category}
One-liner: {one_liner}
Pain type: {pain_type}
Target user: {target_user}
Technical complexity: {technical_complexity}

## User's reason (if provided)
{reason}

## Existing user facts
{existing_facts}

Based on this action, extract 0-2 NEW preference facts about this user.
- If the action is "interested", "starred", or "building", extract what the user LIKES
- If the action is "dismissed" or "skipped", extract what the user AVOIDS
- Do NOT repeat or rephrase existing facts
- If this action doesn't reveal anything new, return an empty list
- Each fact should be a standalone sentence about the user's preferences
- Categorize each fact as one of: "interest", "goal", "background", "exclusion"
  - interest: domains, industries, or areas the user is drawn to (e.g. AI, education, developer tools)
  - goal: business objectives and preferred models (e.g. SaaS side project, subscription revenue)
  - background: personal skills, experience, and situation (e.g. full-stack developer, based in SEA)
  - exclusion: things the user explicitly avoids or dislikes

Respond ONLY with valid JSON:
{{
  "new_facts": [
    {{"fact": "fact text here", "category": "interest"}},
    {{"fact": "fact text here", "category": "exclusion"}}
  ],
  "reinforce_indices": [0],
  "contradict_indices": []
}}

- new_facts: list of 0-2 objects with "fact" (string) and "category" (one of: interest, goal, background, exclusion)
- reinforce_indices: indices (0-based) of existing facts that this action supports
- contradict_indices: indices (0-based) of existing facts that this action contradicts
"""


class FactExtractor:
    def __init__(self, llm, fact_repo: FactRepo):
        self.llm = llm
        self.fact_repo = fact_repo

    async def extract_from_feedback(
        self,
        user_id: uuid.UUID,
        opportunity: dict,
        action: str,
        reason: str | None = None,
        language: str = "zh",
    ) -> list[dict]:
        """Extract and persist new facts from a feedback event. Returns list of new fact dicts."""
        try:
            existing = await self.fact_repo.get_active_facts(user_id)
            existing_text = "\n".join(
                f"[{i}] {f.fact}" for i, f in enumerate(existing)
            ) or "No existing facts yet."

            prompt = EXTRACT_PROMPT.format(
                action=action,
                title=opportunity.get("title", ""),
                category=opportunity.get("category", ""),
                one_liner=opportunity.get("one_liner", ""),
                pain_type=opportunity.get("pain_type", ""),
                target_user=opportunity.get("target_user", ""),
                technical_complexity=opportunity.get("technical_complexity", ""),
                reason=reason or "No reason provided.",
                existing_facts=existing_text,
            )

            response = await self.llm.analyze(
                prompt=prompt,
                model="fast",
                system_prompt=_system_prompt(language),
            )

            data = extract_json(response)
            if not data:
                return []

            # Reinforce existing facts
            for idx in data.get("reinforce_indices", []):
                if 0 <= idx < len(existing):
                    ref = {
                        "action": action,
                        "opportunity_title": opportunity.get("title", ""),
                    }
                    await self.fact_repo.reinforce(existing[idx].id, new_ref=ref)

            # Add contradictions
            for idx in data.get("contradict_indices", []):
                if 0 <= idx < len(existing):
                    await self.fact_repo.add_contradiction(existing[idx].id)

            # Create new facts
            new_facts = data.get("new_facts", [])
            created = []
            for item in new_facts[:2]:  # Cap at 2
                # Support both old format (string) and new format (dict with fact + category)
                if isinstance(item, str):
                    fact_text = item
                    category = None
                elif isinstance(item, dict):
                    fact_text = item.get("fact", "")
                    category = item.get("category")
                    if category not in ("interest", "goal", "background", "exclusion"):
                        category = None
                else:
                    continue
                if not fact_text:
                    continue
                ref = {
                    "action": action,
                    "opportunity_title": opportunity.get("title", ""),
                }
                fact = await self.fact_repo.create(
                    user_id=user_id,
                    fact=fact_text.strip(),
                    source="learned",
                    evidence_refs=[ref],
                    category=category,
                )
                created.append({"id": str(fact.id), "fact": fact.fact})

            return created

        except Exception as e:
            logger.warning(f"Fact extraction failed (non-critical): {e}")
            return []
