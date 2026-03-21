import json
import asyncio
import logging
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any
from langfuse import observe
from app.llm.base import LLMProvider
from app.llm.json_utils import extract_json

logger = logging.getLogger(__name__)
from app.analyzers.stage2_cluster import OpportunityCluster

LANGUAGE_NAMES = {"zh": "Chinese (简体中文)", "en": "English", "ja": "Japanese (日本語)"}

_PREFERENCE_MATCH_TEMPLATE = {
    "zh": (
        "Must directly quote matched user facts using 「」brackets. "
        "Format: '因为你「<fact text>」，...' "
        "Example: '因为你「对开发者工具链感兴趣」且「有 SaaS 创业经验」，这个机会直接契合你的核心方向'. "
        "If no facts matched, write '这是一个值得关注的新领域探索'"
    ),
    "en": (
        "Must directly quote matched user facts using 「」brackets. "
        "Format: 'Because you「<fact text>」...' "
        "Example: 'Because you「are interested in developer toolchains」and「have SaaS startup experience」, "
        "this opportunity directly aligns with your core direction'. "
        "If no facts matched, write 'This is a new area worth exploring'"
    ),
}

_PAIN_STYLE_GUIDE = {
    "zh": (
        "\n\nPAIN DESCRIPTION STYLE GUIDE (pain_description 写作指南):\n\n"
        "BAD — 太笼统，像咨询报告:\n"
        '"开发者在多项目间的依赖管理上面临重大挑战。版本冲突导致大量时间损耗和挫败感。'
        '用户反映经常花费数小时调试兼容性问题，严重影响生产力。"\n\n'
        "GOOD — 有画面感，像在讲一个真实的故事:\n"
        '"一个开发者周五下午更新了 monorepo 里的一个包——他确信这只是个小补丁。'
        '十五分钟后，三个服务的 CI 全红了。接下来两个小时，他都在拆解那些昨天还好好的包之间突然冒出来的版本冲突。'
        'HN 上有人说自己直接回滚了一整周的代码，因为根本找不到是哪个间接依赖炸的。'
        '这不是偶发的极端案例——多个帖子都描述了同样的「周五依赖地狱」模式。"'
    ),
    "en": (
        "\n\nPAIN DESCRIPTION STYLE GUIDE:\n\n"
        "BAD (too generic, report-like):\n"
        '"Many developers struggle with dependency management across multiple projects. '
        "This causes significant time loss and frustration when versions conflict. "
        'Users report spending hours debugging compatibility issues, leading to reduced productivity."\n\n'
        "GOOD (vivid, scenario-based, feels real):\n"
        '"A developer updates one package in their monorepo on a Friday afternoon — confident '
        "it's a minor patch. Fifteen minutes later, CI is red across three services. They spend "
        "the next two hours untangling version conflicts between packages that worked fine yesterday. "
        "One user on HN described reverting the entire week's work because they couldn't figure out "
        "which transitive dependency broke. This isn't a rare edge case: multiple posts describe the "
        "same 'dependency hell Friday' pattern.\""
    ),
}

_PAIN_DESCRIPTION_INSTRUCTION = {
    "zh": (
        '"pain_description": "3-5 句话（不超过 150 字），描绘一个让读者感同身受的真实场景。'
        '从帖子中选一个具体的人、一个具体的时刻：他遇到了什么、试了什么、为什么失败了、心里什么感受。'
        '像跟朋友聊天一样写，不要写成分析报告。不要用项目符号。'
        'BANNED words: 闭环, 断裂, 维度, 赋能, 协同, 链路, 矩阵, 割裂, 生态, 抓手, 壁垒, 颗粒度.",'
    ),
    "en": (
        '"pain_description": "In 3-5 sentences (MAX 80 words), paint one vivid scene that makes '
        "the reader FEEL the pain. Pick ONE concrete moment from the posts: a real person hitting "
        "this wall. What did they try? Why did it fail? How did it feel? Write like you're telling "
        "a friend, not writing a report. Ground it in the source posts. NO bullet points, "
        """NO jargon like 'channel-aware workflows' or 'causes inefficiency'.","""
    ),
}


def _lang_instruction(language: str) -> str:
    """Return a system prompt suffix that instructs the LLM to respond in the given language."""
    lang_label = LANGUAGE_NAMES.get(language, language)
    return (
        f"\n\nIMPORTANT: Respond entirely in {lang_label}. "
        "All text fields (title, one_liner, pain_description, verdict, etc.) "
        "must be written in that language. "
        "Keep JSON keys, enum values (category, pain_frequency, pain_severity, "
        "competitive_landscape, estimated_effort, growth_trend, monetization_model), "
        "and URLs in English."
    )

STAGE3_SYSTEM_PROMPT = """You are a senior product strategist and market analyst helping someone identify the best product opportunities across ALL domains — everyday life, local business, consumer needs, education, health, AND technology.

Your analysis must be:
- SPECIFIC, not generic. "Busy professionals" is too vague. "Freelance tutors managing 5-10 students with no scheduling tool" is specific.
- EVIDENCE-BASED. Cite the actual user quotes and data you're given.
- HONEST about risks. Don't oversell opportunities.
- ACTIONABLE. In the age of AI, building is not the bottleneck — understanding real user needs is. Help the reader decide whether to pursue this TODAY.

You are analyzing online community discussions (from Reddit, Hacker News, Xiaohongshu, and other platforms) to find product opportunities. Posts may be in English or Chinese. Cross-platform signals (same pain appearing on multiple platforms) indicate higher confidence. Your output must be thorough enough for a go/no-go decision WITHOUT additional research."""

STAGE3_PROMPT = """Analyze this opportunity cluster and provide a comprehensive evaluation.

## Opportunity Cluster
Title: {cluster_title}
Summary: {cluster_summary}

## Source Posts
{posts_text}

## User Preference Profile

Known facts about this user (ordered by confidence):
{preference_profile}

Provide a COMPREHENSIVE analysis. This analysis must be detailed enough for someone to decide whether to pursue this opportunity.

Respond ONLY with valid JSON (no markdown, no code blocks):
{{
  "title": "Clear, specific product opportunity title",
  "one_liner": "One sentence explaining what this product would do and for whom",
  "signal_hook": "One compelling sentence about WHY this is a real signal worth noting — mention specific evidence like post counts, platform spread, or user quotes. This appears on the card to help users decide whether to click in.",
  "tldr": {{
    "pain": "One sentence: what's the pain and how strong is the evidence?",
    "competition": "One sentence: what's the competitive landscape?",
    "feasibility": "One sentence: how hard to build and how long?",
    "monetization": "One sentence: how to make money and how much?"
  }},
  "category": "one of: consumer_lifestyle, local_business, education, health, creator_economy, fintech, food_hospitality, family_parenting, travel, productivity, ai_app, saas, mobile_app, devtools, automation, other",

  {pain_description_instruction}
  "user_voices": [{{"quote": "exact quote from posts above", "source_index": 0, "context": "brief context"}}],
  "pain_frequency": "daily / weekly / monthly / occasional",
  "pain_severity": "blocking (prevents work) / painful (significantly slows work) / annoying (minor friction) / mild",

  "demand_evidence": {{
    "post_count": number_of_posts_in_cluster,
    "total_upvotes": estimated_total_upvotes,
    "total_comments": estimated_total_comments,
    "growth_trend": "growing / stable / declining / unknown"
  }},
  "target_user": "Specific user persona, e.g. 'Freelance tutors managing 5-10 students who need scheduling + payment collection' or 'Small cafe owners spending 2hrs/day on manual staff scheduling'",
  "market_size_hint": "Rough market size reasoning, e.g. 'Based on community engagement across platforms, about 10% of users in this niche seem to face this problem. Similar tools charge $20-50/mo, suggesting a TAM of $1-3M for the niche.'",
  "willingness_to_pay": "Evidence of willingness to pay from the discussions, or 'No direct evidence' with reasoning about whether this user segment typically pays for tools",

  "competitors": [
    {{
      "name": "Competitor name",
      "url": "URL if known",
      "what_they_do": "What this competitor offers",
      "pricing": "Their pricing if known",
      "user_complaints": "What users complain about regarding this competitor",
      "gap": "The specific gap this competitor leaves that our product could fill"
    }}
  ],
  "competitive_landscape": "blue_ocean (no real competitors) / has_gaps (competitors exist but have clear weaknesses) / red_ocean (many strong competitors)",
  "moat_possibility": "What defensibility could this product have? Network effects, data moat, integration depth, brand, etc.",

  "technical_complexity": "low / medium / high - with 1-2 sentence justification",
  "suggested_approach": "Implementation direction: key decisions, go-to-market approach, and initial strategy",
  "mvp_scope": "The absolute minimum feature set to validate this idea. Be ruthless - what's the smallest thing that delivers value?",
  "estimated_effort": "days (< 1 week) / one_two_weeks / month / months",
  "key_risks": "Top 2-3 risks: technical, market, legal, or other",

  "monetization_model": "How to make money: subscription / one_time / freemium / usage_based / open_source_plus",
  "pricing_reference": "How similar products are priced, what users seem willing to pay based on the discussions",
  "revenue_potential": "Realistic revenue estimate for a small team or solo founder in year 1, with reasoning",

  "pain_score": 0.0 to 10.0,
  "market_score": 0.0 to 10.0,
  "feasibility_score": 0.0 to 10.0,
  "competition_score": 0.0 to 10.0,
  "preference_match_score": 0.0 to 10.0,
  "preference_match_reason": "{preference_match_instruction}",
  "matched_fact_ids": ["id1", "id2"],
  "overall_score": 0.0 to 100.0,
  "verdict": "One of: strongly_recommended / worth_considering / watch / not_recommended - followed by 2-3 sentences explaining why"
}}

CRITICAL RULES:
- Each user_voice MUST be a DIRECT QUOTE copied from the posts or comments above. Include the post number as source_index (0-based). Do NOT paraphrase, rephrase, or fabricate any quotes.
- Competitor user_complaints must also come from the actual posts. Do not invent complaints.

SCORING GUIDE:
- pain_score: How intense and frequent is the pain? (10 = "I literally cannot work without a solution")
- market_score: How large is the potential market? (10 = millions of potential users)
- feasibility_score: How viable to build and launch? Consider complexity, domain knowledge, and distribution (10 = straightforward to launch)
- competition_score: How favorable is the competitive landscape? (10 = no competitors at all)
- preference_match_score: How well does this match the user's known preferences?
  Consider ALL listed facts. (10 = perfect match to known preferences, 5 = neutral if no facts available, 0 = directly contradicts preferences)
- matched_fact_ids: The [ID] prefixes from the user preference facts that influenced the preference_match_score. Return only the 8-character IDs (e.g. ["a1b2c3d4", "e5f6g7h8"]). If no facts were relevant, return an empty list.
- preference_match_reason MUST quote the actual matched fact text inside 「」brackets. Do NOT write generic phrases like "matches your interests".
- overall_score: Weighted combination. Pain (30%) + Market (20%) + Feasibility (15%) + Competition (15%) + Preference (20%)"""

MAX_DEEP_ANALYZE = 25

QUICK_SCORE_PROMPT = """Rate this opportunity cluster's potential on a 0-100 scale. Be fast and decisive.

Title: {title}
Summary: {summary}
Number of posts: {post_count}
Sample post titles: {sample_titles}

Respond ONLY with valid JSON:
{{"quick_score": 0-100, "reason": "One sentence justification"}}"""


class DeepAnalyzer:
    def __init__(self, llm: LLMProvider):
        self.llm = llm

    def _format_cluster_posts(self, cluster: OpportunityCluster) -> str:
        """Format all posts in a cluster for the prompt."""
        lines = []
        for i, post in enumerate(cluster.posts):
            platform = post.get("source", "unknown")
            community = post.get("community", "")
            comments_text = ""
            if post.get("top_comments"):
                comments_text = "\n    Comments:\n" + "\n".join(
                    f"      - [{c.get('score', 0)} upvotes] {c.get('author', 'anon')}: {c.get('body', '')[:300]}"
                    for c in post["top_comments"][:5]
                )
            lines.append(
                f"### Post {i+1} (Platform: {platform}, Community: {community})\n"
                f"Title: {post['title']}\n"
                f"URL: {post.get('url', 'N/A')}\n"
                f"Score: {post.get('score', 0)} upvotes, {post.get('num_comments', 0)} comments\n"
                f"Content: {post.get('content', '')[:500]}"
                f"{comments_text}"
            )
        return "\n\n".join(lines)

    async def analyze_cluster(self, cluster: OpportunityCluster, preference_profile: str = "", language: str = "en", history_context: str = "", personalization_directive: dict | None = None) -> dict:
        """Analyze a single opportunity cluster. Returns dict matching Opportunity model fields."""
        posts_text = self._format_cluster_posts(cluster)

        if not preference_profile:
            preference_profile = "No preference profile available. Score preference_match_score as 5.0 (neutral)."

        prompt = STAGE3_PROMPT.format(
            cluster_title=cluster.title,
            cluster_summary=cluster.summary,
            posts_text=posts_text,
            preference_profile=preference_profile,
            preference_match_instruction=_PREFERENCE_MATCH_TEMPLATE.get(language, _PREFERENCE_MATCH_TEMPLATE["en"]),
            pain_description_instruction=_PAIN_DESCRIPTION_INSTRUCTION.get(language, _PAIN_DESCRIPTION_INSTRUCTION["en"]),
        )

        if history_context:
            prompt += f"\n\n## Historical Context\n{history_context}"

        if personalization_directive:
            directive_text = (
                f"\n\n## Personalization Directive\n"
                f"You are analyzing this for a user with the following profile match:\n"
                f"- Relevance: {personalization_directive.get('relevance_type', 'discovery')}\n"
                f"- Connection: {personalization_directive.get('connection', 'General')}\n"
                f"- Analysis angle: {personalization_directive.get('analysis_angle', 'General perspective')}\n\n"
                f"Analyze from this perspective. The preference_match_score is "
                f"{personalization_directive.get('match_score', 5.0)} (pre-computed, use this value directly)."
            )
            prompt += directive_text

        system_prompt = STAGE3_SYSTEM_PROMPT
        if language and language != "en":
            system_prompt += _lang_instruction(language)
        system_prompt += _PAIN_STYLE_GUIDE.get(language, _PAIN_STYLE_GUIDE["en"])

        try:
            response = await self.llm.analyze(
                prompt=prompt,
                model="standard",
                system_prompt=system_prompt,
            )
            data = extract_json(response)

            # Sanitize: convert any list values for text fields to joined strings
            text_fields = [
                "key_risks", "pain_description", "moat_possibility",
                "suggested_approach", "mvp_scope", "monetization_model",
                "pricing_reference", "revenue_potential", "verdict",
                "target_user", "market_size_hint", "willingness_to_pay",
                "technical_complexity", "competitive_landscape",
                "pain_frequency", "pain_severity", "estimated_effort",
                "one_liner", "title", "preference_match_reason",
                "signal_hook",
            ]
            for field in text_fields:
                if field in data and isinstance(data[field], list):
                    data[field] = "; ".join(str(item) for item in data[field])

            # Add source_posts tracking
            data["source_posts"] = [p.get("source_id") for p in cluster.posts]

            # Ensure overall_score follows the weighting formula
            if all(k in data for k in ["pain_score", "market_score", "feasibility_score", "competition_score"]):
                pref_score = (
                    personalization_directive["match_score"]
                    if personalization_directive
                    else data.get("preference_match_score", 5.0)
                )
                data["preference_match_score"] = pref_score
                data["overall_score"] = round(
                    data["pain_score"] * 3.0 +       # 30%
                    data["market_score"] * 2.0 +      # 20%
                    data["feasibility_score"] * 1.5 +  # 15%
                    data["competition_score"] * 1.5 +  # 15%
                    pref_score * 2.0,                  # 20%
                    1
                )

            return data
        except (json.JSONDecodeError, KeyError) as e:
            logger.error(f"Stage 3 JSON parse failed for cluster '{cluster.title}': {e}")
            return {
                "title": cluster.title,
                "one_liner": cluster.summary,
                "category": "other",
                "pain_description": cluster.summary,
                "source_posts": [p.get("source_id") for p in cluster.posts],
                "overall_score": 0.0,
                "verdict": "not_recommended - Analysis failed, manual review needed",
            }

    async def quick_score(self, cluster: OpportunityCluster) -> float:
        """Fast-score a cluster using the fast model. Returns 0-100."""
        sample_titles = ", ".join(
            p.get("title", "") for p in cluster.posts[:5]
        )
        prompt = QUICK_SCORE_PROMPT.format(
            title=cluster.title,
            summary=cluster.summary,
            post_count=len(cluster.posts),
            sample_titles=sample_titles,
        )
        try:
            response = await self.llm.analyze(
                prompt=prompt,
                model="fast",
                system_prompt=None,
            )
            data = extract_json(response)
            score = float(data["quick_score"])
            return max(0.0, min(score, 100.0))
        except Exception:
            return min(len(cluster.posts) * 10, 50)

    @observe(name="stage3-deep-analysis")
    async def analyze_all(
        self,
        clusters: list[OpportunityCluster],
        preference_profile: str = "",
        concurrency: int | None = None,
        on_progress: Callable[[int, int], Coroutine[Any, Any, None]] | None = None,
        max_deep_analyze: int | None = None,
        language: str = "en",
        history_contexts: dict[int, str] | None = None,
        personalization_directives: dict[int, dict] | None = None,
    ) -> list[dict]:
        """Analyze all clusters concurrently. Returns list of opportunity dicts.

        When *max_deep_analyze* is given, a fast-scoring phase gates the
        expensive deep analysis so that only the top-N clusters are fully
        analyzed; the rest get lightweight skeleton dicts.
        """
        if not clusters:
            return []

        _history_contexts = history_contexts or {}

        from app.config import settings
        _concurrency = concurrency if concurrency is not None else settings.stage3_deep_concurrency

        # ── Legacy path (no fast-scoring) ─────────────────────────────
        if max_deep_analyze is None:
            semaphore = asyncio.Semaphore(_concurrency)
            completed = 0
            total = len(clusters)

            async def _analyze_one(idx: int, cluster: OpportunityCluster) -> dict:
                nonlocal completed
                async with semaphore:
                    hctx = _history_contexts.get(idx, "")
                    directive = (personalization_directives or {}).get(idx)
                    result = await self.analyze_cluster(cluster, preference_profile, language=language, history_context=hctx, personalization_directive=directive)
                    completed += 1
                    if on_progress:
                        await on_progress(completed, total)
                    return result

            tasks = [_analyze_one(i, c) for i, c in enumerate(clusters)]
            return await asyncio.gather(*tasks)

        # ── Phase 1: Fast-score all clusters concurrently ─────────────
        fast_semaphore = asyncio.Semaphore(settings.stage3_fast_score_concurrency)

        async def _fast_score(idx: int, cluster: OpportunityCluster) -> tuple[int, OpportunityCluster, float]:
            async with fast_semaphore:
                score = await self.quick_score(cluster)
                return (idx, cluster, score)

        scored = await asyncio.gather(*[_fast_score(i, c) for i, c in enumerate(clusters)])

        # ── Phase 2: Sort by quick_score descending, split ────────────
        scored_sorted = sorted(scored, key=lambda x: x[2], reverse=True)
        to_analyze = scored_sorted[:max_deep_analyze]
        to_skip = scored_sorted[max_deep_analyze:]

        # ── Phase 3: Deep-analyze top N ───────────────────────────────
        deep_semaphore = asyncio.Semaphore(_concurrency)
        completed = 0
        total = len(to_analyze)

        async def _deep_one(orig_idx: int, cluster: OpportunityCluster, qs: float) -> dict:
            nonlocal completed
            async with deep_semaphore:
                try:
                    hctx = _history_contexts.get(orig_idx, "")
                    directive = (personalization_directives or {}).get(orig_idx)
                    result = await self.analyze_cluster(cluster, preference_profile, language=language, history_context=hctx, personalization_directive=directive)
                except Exception as e:
                    logger.error(f"Deep analysis failed for '{cluster.title}': {e}")
                    result = {
                        "title": cluster.title,
                        "one_liner": cluster.summary,
                        "pain_description": cluster.summary,
                        "source_posts": [p.get("source_id") for p in cluster.posts],
                        "overall_score": qs * 0.8,
                        "verdict": "watch - Deep analysis failed, manual review needed",
                    }
                completed += 1
                if on_progress:
                    await on_progress(completed, total)
                return result

        deep_results = list(
            await asyncio.gather(*[_deep_one(idx, c, qs) for idx, c, qs in to_analyze])
        )

        # ── Phase 4: Build skeletons for skipped clusters ─────────────
        skeleton_results = []
        for idx, cluster, qs in to_skip:
            skeleton_results.append({
                "title": cluster.title,
                "one_liner": cluster.summary,
                "pain_description": cluster.summary,
                "source_posts": [p.get("source_id") for p in cluster.posts],
                "overall_score": qs * 0.8,
                "verdict": "watch - Not deep-analyzed (below threshold)",
            })

        return deep_results + skeleton_results
