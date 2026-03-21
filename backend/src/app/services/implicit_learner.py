"""
Dual-track implicit behavior learning system.

Real-time path: rule-based reinforcement of existing facts on high-signal actions
(click_source, star) — no LLM call.

Batch path: pre-aggregates accumulated browsing behavior, sends compressed summary
to LLM for new fact extraction. Triggered when unprocessed interaction count >= threshold.
"""

import uuid
import logging
from collections import defaultdict

import numpy as np

from app.llm.json_utils import extract_json
from app.repos.fact_repo import FactRepo
from app.repos.interaction_repo import InteractionRepo

logger = logging.getLogger(__name__)

BATCH_THRESHOLD = 10

_LANG_NAMES = {"zh": "Chinese", "en": "English", "ja": "Japanese"}


def _batch_system_prompt(language: str) -> str:
    base = (
        "You analyze user browsing behavior patterns to extract preference facts. "
        "Be specific and evidence-based. Each fact should be a single, clear statement."
    )
    if language == "zh":
        return base + " 用中文输出 fact 内容。"
    return base + f" Write fact content in {_LANG_NAMES.get(language, language)}."

BATCH_PROMPT = """Based on this user's recent browsing behavior, extract preference facts.

## Behavior Summary ({interaction_count} interactions)
{behavior_summary}

## Existing user facts
{existing_facts}

Extract 0-3 NEW facts about this user's preferences. Rules:
- High positive score categories suggest interests
- Dismissed categories (especially with reasons) suggest exclusions
- Dwell + click_source on same opportunity = strong engagement signal
- Do NOT repeat or rephrase existing facts
- Categorize each fact as one of: "interest", "goal", "background", "exclusion"

Also identify which existing facts are supported or contradicted by the behavior.

Respond ONLY with valid JSON:
{{
  "new_facts": [
    {{"fact": "fact text here", "category": "interest"}}
  ],
  "reinforce_indices": [0],
  "contradict_indices": []
}}
"""

SEMANTIC_MATCH_THRESHOLD = 0.40  # cosine similarity threshold for fact-category matching


class ImplicitLearner:
    def __init__(
        self,
        llm,
        fact_repo: FactRepo,
        interaction_repo: InteractionRepo,
        consolidator=None,
        embedding_provider=None,
    ):
        self.llm = llm
        self.fact_repo = fact_repo
        self.interaction_repo = interaction_repo
        self.consolidator = consolidator
        self.embedding_provider = embedding_provider

    # ─── Real-time path ───────────────────────────

    async def reinforce_from_action(
        self,
        user_id: uuid.UUID,
        opportunity_category: str,
        opportunity_title: str,
        action: str,
    ) -> None:
        """Reinforce existing facts matching the opportunity via semantic similarity."""
        try:
            if not opportunity_category:
                return

            facts = await self.fact_repo.get_active_facts(user_id)
            candidate_facts = [f for f in facts if f.category not in ("exclusion",)]
            if not candidate_facts:
                return

            matched = await self._find_matching_facts(
                opportunity_category, opportunity_title, candidate_facts
            )

            for fact in matched:
                ref = {
                    "action": action,
                    "opportunity_title": opportunity_title,
                }
                await self.fact_repo.reinforce(fact.id, new_ref=ref)
        except Exception as e:
            logger.warning(f"Real-time reinforcement failed (non-critical): {e}")

    async def _find_matching_facts(
        self,
        category: str,
        title: str,
        facts: list,
    ) -> list:
        """Find facts that semantically match the opportunity. Uses embedding if available, falls back to substring."""
        if self.embedding_provider:
            try:
                return await self._semantic_match(category, title, facts)
            except Exception as e:
                logger.warning(f"Semantic matching failed, falling back to substring: {e}")

        # Fallback: substring matching
        category_lower = category.lower()
        return [f for f in facts if category_lower in f.fact.lower()]

    async def _semantic_match(
        self,
        category: str,
        title: str,
        facts: list,
    ) -> list:
        """Use embedding cosine similarity to match facts against opportunity."""
        # Build query text combining category and title for richer context
        query_text = f"{category}: {title}"
        fact_texts = [f.fact for f in facts]

        all_texts = [query_text] + fact_texts
        embeddings = await self.embedding_provider.embed(all_texts)

        query_vec = embeddings[0]
        fact_vecs = embeddings[1:]

        # Cosine similarity
        query_norm = query_vec / (np.linalg.norm(query_vec) + 1e-10)
        fact_norms = fact_vecs / (np.linalg.norm(fact_vecs, axis=1, keepdims=True) + 1e-10)
        similarities = fact_norms @ query_norm

        matched = []
        for i, sim in enumerate(similarities):
            if sim >= SEMANTIC_MATCH_THRESHOLD:
                matched.append(facts[i])
                logger.debug(f"Semantic match: '{facts[i].fact[:30]}...' ↔ '{query_text}' = {sim:.3f}")

        return matched

    # ─── Batch path ───────────────────────────────

    async def batch_analyze(self, user_id: uuid.UUID, language: str = "zh") -> list[dict]:
        """Pre-aggregate interactions and send to LLM for fact extraction."""
        try:
            rows = await self.interaction_repo.get_unprocessed_with_opportunity_context(user_id)
            if not rows:
                return []

            summary, interaction_ids = self.aggregate_interactions(rows)
            if not summary:
                return []

            existing = await self.fact_repo.get_active_facts(user_id)
            existing_text = "\n".join(
                f"[{i}] {f.fact}" for i, f in enumerate(existing)
            ) or "No existing facts yet."

            prompt = BATCH_PROMPT.format(
                interaction_count=len(interaction_ids),
                behavior_summary=summary,
                existing_facts=existing_text,
            )

            response = await self.llm.analyze(
                prompt=prompt,
                model="fast",
                system_prompt=_batch_system_prompt(language),
            )

            data = extract_json(response)
            if not data:
                await self.interaction_repo.mark_processed_for_learning(interaction_ids)
                return []

            for idx in data.get("reinforce_indices", []):
                if 0 <= idx < len(existing):
                    ref = {"action": "batch_behavior", "opportunity_title": "behavior_pattern"}
                    await self.fact_repo.reinforce(existing[idx].id, new_ref=ref)

            for idx in data.get("contradict_indices", []):
                if 0 <= idx < len(existing):
                    await self.fact_repo.add_contradiction(existing[idx].id)

            new_facts = data.get("new_facts", [])
            created = []
            for item in new_facts[:3]:
                if isinstance(item, dict):
                    fact_text = item.get("fact", "")
                    category = item.get("category")
                    if category not in ("interest", "goal", "background", "exclusion"):
                        category = None
                elif isinstance(item, str):
                    fact_text = item
                    category = None
                else:
                    continue
                if not fact_text:
                    continue
                fact = await self.fact_repo.create(
                    user_id=user_id,
                    fact=fact_text.strip(),
                    source="learned",
                    evidence_refs=[{"action": "batch_behavior"}],
                    category=category,
                )
                created.append({"id": str(fact.id), "fact": fact.fact})

            await self.interaction_repo.mark_processed_for_learning(interaction_ids)

            if self.consolidator:
                count = await self.fact_repo.count_active(user_id)
                if count > 10:
                    await self.consolidator.consolidate(user_id, language=language)

            return created

        except Exception as e:
            logger.warning(f"Batch behavior analysis failed (non-critical): {e}")
            return []

    # ─── Pre-aggregation ──────────────────────────

    @staticmethod
    def aggregate_interactions(rows: list[tuple]) -> tuple[str, list]:
        """Pre-aggregate raw interaction rows into a compressed behavior summary."""
        if not rows:
            return "", []

        interaction_ids = []
        cat_stats: dict[str, dict] = defaultdict(
            lambda: {"views": 0, "dwells": 0, "clicks": 0, "dismisses": 0, "total": 0}
        )
        opp_actions: dict[str, dict] = defaultdict(
            lambda: {"actions": [], "category": ""}
        )
        dismiss_reasons: dict[str, list[str]] = defaultdict(list)

        for interaction, category, title in rows:
            interaction_ids.append(interaction.id)
            cat = category or "Unknown"
            cat_stats[cat]["total"] += 1

            if interaction.action == "view":
                cat_stats[cat]["views"] += 1
            elif interaction.action == "dwell":
                cat_stats[cat]["dwells"] += 1
            elif interaction.action == "click_source":
                cat_stats[cat]["clicks"] += 1
            elif interaction.action == "dismiss":
                cat_stats[cat]["dismisses"] += 1
                meta = getattr(interaction, "metadata_", None) or {}
                reason = meta.get("dismiss_reason")
                if reason:
                    dismiss_reasons[cat].append(reason)

            if title:
                opp_actions[title]["actions"].append(interaction.action)
                opp_actions[title]["category"] = cat

        sorted_cats = sorted(cat_stats.items(), key=lambda x: x[1]["total"], reverse=True)[:8]

        weights = InteractionRepo.ACTION_WEIGHTS
        lines = ["Category engagement:"]
        for cat, stats in sorted_cats:
            net = (
                stats["views"] * weights["view"]
                + stats["dwells"] * weights["dwell"]
                + stats["clicks"] * weights["click_source"]
                - stats["dismisses"] * abs(weights["dismiss"])
            )
            parts = []
            if stats["views"]:
                parts.append(f"{stats['views']}v")
            if stats["dwells"]:
                parts.append(f"{stats['dwells']}d")
            if stats["clicks"]:
                parts.append(f"{stats['clicks']}c")
            if stats["dismisses"]:
                parts.append(f"{stats['dismisses']}x")
            reasons = dismiss_reasons.get(cat, [])
            reason_str = f" (reasons: {', '.join(set(reasons))})" if reasons else ""
            lines.append(
                f"- {cat}: {', '.join(parts)} → score {net:+.1f}{reason_str}"
            )

        sorted_opps = sorted(
            opp_actions.items(), key=lambda x: len(x[1]["actions"]), reverse=True
        )[:5]

        if sorted_opps:
            lines.append("")
            lines.append("Notable opportunities:")
            for title, info in sorted_opps:
                unique_actions = ", ".join(sorted(set(info["actions"])))
                lines.append(f'- "{title}" ({info["category"]}) — {unique_actions}')

        return "\n".join(lines), interaction_ids
