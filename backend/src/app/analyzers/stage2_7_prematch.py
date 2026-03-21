import logging
from dataclasses import dataclass

from langfuse import observe

from app.analyzers.stage2_cluster import OpportunityCluster
from app.llm.base import LLMProvider
from app.llm.json_utils import extract_json

logger = logging.getLogger(__name__)

CHUNK_SIZE = 20
MIN_SCORE = 2.0
MAX_SCORE = 8.5


@dataclass
class PreMatchResult:
    """Pre-matching result for a single cluster."""
    relevance_type: str  # core_match, adjacent, discovery
    match_score: float   # 2.0 - 8.5
    matched_fact_ids: list[str]
    connection: str
    analysis_angle: str


def _default_result() -> PreMatchResult:
    return PreMatchResult(
        relevance_type="discovery",
        match_score=5.0,
        matched_fact_ids=[],
        connection="",
        analysis_angle="Analyze from a general perspective, considering real-world viability and user needs",
    )


PREMATCH_SYSTEM_PROMPT = """You are a profile matching engine for an opportunity radar tool.
Given a list of opportunity clusters and a user's profile (interests, business goals, background),
determine how each opportunity relates to what the user cares about.

IMPORTANT: Do NOT filter opportunities. Every opportunity is valid. Your job is to classify
the relationship and suggest a personalized analysis angle. Focus primarily on interest and
goal alignment — technical background is secondary."""

PREMATCH_PROMPT = """## User Profile
{profile}

## Opportunity Clusters
{clusters_text}

For each cluster, classify its relationship to this user's profile.

Respond ONLY with valid JSON:
{{
  "matches": {{
    "1": {{
      "relevance_type": "core_match | adjacent | discovery",
      "match_score": 2.0 to 8.5,
      "matched_fact_ids": ["short_id_1", "short_id_2"],
      "connection": "One sentence: how this relates to the user's profile",
      "analysis_angle": "One sentence: what perspective Stage 3 should analyze from"
    }},
    ...
  }}
}}

RULES:
- core_match: directly hits user's interests or business goals. Score 6.0-8.5
- adjacent: related domain, bridgeable from user's interests/goals. Score 3.5-6.0
- discovery: new territory, no direct connection. Score 2.0-4.0
- matched_fact_ids: the [ID] prefixes from the profile that influenced this match. Empty list if none.
- Technical background is useful context but should NOT be the primary matching criterion
- NEVER score above 8.5 or below 2.0
- Include an entry for EVERY cluster number

CONNECTION writing rules:
- For core_match/adjacent: explain the bridge between the user and this opportunity
- For discovery: frame it as "why this is worth exploring" — highlight the market potential, unique angle, or transferable insight. NEVER say "mismatch" or "doesn't fit". An opportunity radar expands horizons.

ANALYSIS_ANGLE writing rules:
- Each opportunity MUST get a DIFFERENT analytical lens. Vary across these perspectives:
  * Pain depth: how severe and frequent is the user pain?
  * Competitive gap: what are existing solutions missing?
  * Market timing: why is now the right moment?
  * Monetization: what's the revenue model and willingness to pay?
  * MVP path: what's the fastest way to validate?
  * Emerging trend: what macro trend does this ride?
- Do NOT default everything to "evaluate monetization" or "assess market size"
- Tailor the angle to what's most interesting about THIS specific opportunity"""


class ProfilePreMatcher:
    def __init__(self, llm: LLMProvider):
        self.llm = llm

    @observe(name="stage2.7-prematch")
    async def prematch(
        self,
        clusters: list[OpportunityCluster],
        profile: str,
    ) -> list[PreMatchResult]:
        """Pre-match clusters against user profile.

        Returns one PreMatchResult per cluster (same order as input).
        Gracefully degrades to defaults on any failure.
        """
        if not clusters:
            return []

        # Skip LLM if profile is empty or too short
        if not profile or len(profile.strip()) < 10:
            return [_default_result() for _ in clusters]

        # Process in chunks
        if len(clusters) <= CHUNK_SIZE:
            return await self._prematch_chunk(clusters, profile, offset=0)

        all_results: list[PreMatchResult] = []
        for start in range(0, len(clusters), CHUNK_SIZE):
            chunk = clusters[start:start + CHUNK_SIZE]
            chunk_results = await self._prematch_chunk(chunk, profile, offset=start)
            all_results.extend(chunk_results)
        return all_results

    async def _prematch_chunk(
        self,
        clusters: list[OpportunityCluster],
        profile: str,
        offset: int = 0,
    ) -> list[PreMatchResult]:
        clusters_text = "\n".join(
            f'{i+1}. "{c.title}" -- {c.summary}'
            for i, c in enumerate(clusters)
        )

        prompt = PREMATCH_PROMPT.format(
            profile=profile,
            clusters_text=clusters_text,
        )

        try:
            response = await self.llm.analyze(
                prompt=prompt,
                model="standard",
                system_prompt=PREMATCH_SYSTEM_PROMPT,
                response_format={"type": "json_object"},
                extra_body={"enable_thinking": False},
            )
            data = extract_json(response)
        except Exception as e:
            logger.warning(f"Pre-matching LLM failed (offset={offset}): {e}")
            return [_default_result() for _ in clusters]

        if not data or "matches" not in data:
            logger.warning("Pre-matching returned invalid structure")
            return [_default_result() for _ in clusters]

        results: list[PreMatchResult] = []
        for i in range(len(clusters)):
            key = str(i + 1)
            match = data["matches"].get(key)
            if not match or not isinstance(match, dict):
                results.append(_default_result())
                continue

            score = float(match.get("match_score", 5.0))
            score = max(MIN_SCORE, min(MAX_SCORE, score))

            results.append(PreMatchResult(
                relevance_type=match.get("relevance_type", "discovery"),
                match_score=score,
                matched_fact_ids=match.get("matched_fact_ids", []),
                connection=match.get("connection", ""),
                analysis_angle=match.get("analysis_angle", "Analyze from a general perspective"),
            ))

        return results
