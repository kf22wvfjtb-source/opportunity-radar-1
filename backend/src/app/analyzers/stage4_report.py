import json
import logging
import math
from langfuse import observe
from app.config import beijing_today
from app.llm.base import LLMProvider
from app.llm.json_utils import extract_json

logger = logging.getLogger(__name__)

LANGUAGE_NAMES = {"zh": "Chinese (简体中文)", "en": "English", "ja": "Japanese (日本語)"}

BRIEFING_SYSTEM_PROMPT = """You write a short morning briefing for someone exploring product opportunities, like a smart analyst friend texting them. Opportunities span all domains — everyday life, local business, consumer needs, AND technology.

Voice:
- Conversational, warm but concise. Like a colleague sharing what they noticed over coffee.
- Lead with an OBSERVATION or PATTERN you noticed — not numbers or lists.
- You CAN make reasonable inferences from patterns (e.g. "multiple teams building similar tools suggests an infrastructure gap").
- You CANNOT fabricate data, invent comparisons to other days, or add information not in the input.
- Do NOT mention specific product names — the cards below will show those.
- Do NOT repeat the user's profile back to them.

Important:
- The counts (how many high/notable/early) are ALREADY shown in the stats line above the briefing. Do NOT repeat them.
- Do NOT start with numbers like "13条高优..." — start with what you noticed, a theme, or a pattern.
- Naturally reference the tiers using plain language the reader understands. Do NOT use internal jargon like "高优卡", "Notable", "early signals tier". Instead say things like "最值得关注的几个方向是...", "也可以看看...", "还有一些早期苗头..." etc.
- Write like a human — the reader has no idea about our internal tier system.

Structure:
- Exactly 3 paragraphs, separated by \\n\\n.
- Paragraph 1: What theme or pattern you noticed today.
- Paragraph 2: What's most worth paying attention to, and why.
- Paragraph 3: What else is interesting in the other sections, guide the reader to explore.
- Total length: 120-180 words (or equivalent in Chinese). Do NOT be overly terse."""

BRIEFING_PROMPT = """Write in {language}. Technical terms can stay in English.

## High Priority Opportunities
{high_list}

## Notable Opportunities
{notable_list}

## Early Signals
{low_count} items in early signals tier.

Based on today's opportunities, write a 2-3 paragraph briefing. Start with what patterns or themes you notice, then naturally guide the reader toward each section. Be conversational — like texting a friend about what caught your eye.
Respond ONLY with valid JSON: {{"briefing": "your briefing in {language}"}}"""

NO_OPPS_TEMPLATES = {
    "zh": "今天未发现符合条件的机会。",
    "en": "No opportunities identified today.",
}


class ReportGenerator:
    def __init__(self, llm: LLMProvider):
        self.llm = llm

    def _format_tier_list(self, opportunities: list[dict]) -> str:
        """Format a tier's opportunities as a concise list for the LLM."""
        if not opportunities:
            return "(none)"
        lines = []
        for opp in opportunities:
            title = opp.get("title", "Untitled")
            category = opp.get("category", "")
            one_liner = opp.get("one_liner", "")
            cross = opp.get("cross_platform_count", 1)
            suffix = f" [cross-platform: {cross}]" if cross >= 2 else ""
            lines.append(f"- {title} ({category}): {one_liner}{suffix}")
        return "\n".join(lines)

    @observe(name="stage4-report")
    async def generate(
        self,
        opportunities: list[dict],
        pipeline_stats: dict | None = None,
        user_narrative: str | None = None,
        language: str = "en",
    ) -> dict:
        ps = pipeline_stats or {}

        # Relative ranking: sort by score, #1 = high, next ~50% = notable, rest = low
        sorted_opps = sorted(opportunities, key=lambda o: o.get("overall_score", 0), reverse=True)
        if len(sorted_opps) == 0:
            high, notable, low = [], [], []
        elif len(sorted_opps) == 1:
            high, notable, low = sorted_opps[:1], [], []
        else:
            high = sorted_opps[:1]
            remaining = sorted_opps[1:]
            split = math.ceil(len(remaining) / 2)
            notable = remaining[:split]
            low = remaining[split:]

        stats = {
            "posts_scanned": ps.get("posts_collected", 0),
            "opportunities_found": len(opportunities),
            "high_priority_count": len(high),
            "notable_count": len(notable),
            "low_priority_count": len(low),
            "categories": {},
        }
        for opp in opportunities:
            cat = opp.get("category", "other")
            stats["categories"][cat] = stats["categories"].get(cat, 0) + 1

        funnel_stats = {
            "total_posts": ps.get("posts_collected", 0),
            "stage1_passed": ps.get("stage1_passed", 0),
            "clusters_formed": ps.get("clusters_formed", 0),
            "opportunities": len(opportunities),
            "high_priority_count": len(high),
            "platform_count": ps.get("platform_count", 0),
        }

        if not opportunities:
            briefing = NO_OPPS_TEMPLATES.get(language, NO_OPPS_TEMPLATES["en"])
        else:
            lang_label = LANGUAGE_NAMES.get(language, language)

            prompt = BRIEFING_PROMPT.format(
                language=lang_label,
                low_count=len(low),
                high_list=self._format_tier_list(high),
                notable_list=self._format_tier_list(notable),
            )

            system_prompt = BRIEFING_SYSTEM_PROMPT
            if user_narrative:
                system_prompt += f"\n\n## User Profile\n{user_narrative}"

            try:
                response = await self.llm.analyze(
                    prompt=prompt,
                    model="standard",
                    system_prompt=system_prompt,
                    max_tokens=16384,
                )
                data = extract_json(response)
                briefing = data.get("briefing", "")
            except Exception:
                logger.error(
                    "Briefing generation failed, using fallback", exc_info=True,
                )
                # Fallback: simple category-based summary
                cats = {}
                for opp in high:
                    cat = opp.get("category", "other")
                    cats[cat] = cats.get(cat, 0) + 1
                top_cats = sorted(cats, key=cats.get, reverse=True)[:3]
                cat_str = ", ".join(top_cats) if top_cats else "various areas"
                briefing = (
                    f"{len(high)} high priority ({cat_str}), "
                    f"{len(notable)} notable, {len(low)} early signals."
                )

        return {
            "report_date": beijing_today(),
            "briefing": briefing,
            "high_priority_ids": [str(o.get("id", "")) for o in high],
            "notable_ids": [str(o.get("id", "")) for o in notable],
            "low_priority_ids": [str(o.get("id", "")) for o in low],
            "stats": stats,
            "source_breakdown": ps.get("source_breakdown"),
            "funnel_stats": funnel_stats,
        }
