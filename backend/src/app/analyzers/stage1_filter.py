import json
import asyncio
import logging
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any
from langfuse import observe
from app.config import settings
from app.llm.base import LLMProvider
from app.llm.json_utils import extract_json

logger = logging.getLogger(__name__)

CHUNK_SIZE = 15
CHUNK_CONCURRENCY = getattr(settings, "stage1_concurrency", 50)

@dataclass
class FilterResult:
    has_pain_point: bool
    keywords: list[str]
    pain_type: str  # pain_point, solution_request, willingness_to_pay, feature_request, workaround, market_validation
    source_id: str  # To track which post this result is for
    opportunity_score: int = 0  # 1-5 for passing posts, 0 for rejected

STAGE1_SYSTEM_PROMPT = """You are an opportunity analyst. Your job is to identify user pain points, unmet needs, and underserved markets across ALL domains — technology, consumer products, health & wellness, parenting & family, personal finance, home & lifestyle, education, small business, and more.

PASS (true) — real opportunities for an indie builder:
- User frustrated with existing products/apps/services AND the problem could be solved by a new product, tool, or service
- "I wish there was..." or "someone should build..." for things that don't exist yet
- User describes a hacky workaround for a problem no good solution solves
- User actively looking for a product/app/service and can't find one
- User explicitly willing to pay for a solution
- Cross-product integration pain that a new product could bridge
- Real-life friction in daily routines (parenting, health, finance, home, etc.) where a simple product or service could help — even if the user doesn't frame it as a "product idea"
- [Product Launch] posts (e.g. from Product Hunt): These are NOT self-promotion — they are market signals. A product launch validates that someone found a real pain point worth building for. PASS if the underlying problem is clear and an indie dev could build a better, cheaper, or more focused alternative. Look at user comments for unmet needs and gaps.

Examples of valid opportunities — EVERY domain counts equally:
- A parent who can't find a good app to coordinate school pickups with other families
- A caregiver overwhelmed by tracking multiple medications and doctor appointments
- A pet owner frustrated that no service combines vet records, food delivery, and sitter booking
- A small restaurant owner struggling with staff scheduling
- A fitness enthusiast frustrated with meal planning apps that don't account for allergies
- A homeowner who can't find a reliable way to compare and book local contractors
- A retiree confused by Medicare supplement options wanting a simple comparison tool
- A freelancer struggling to track expenses across multiple currencies
- A developer frustrated with CLI tool compatibility across platforms
- A Product Hunt launch for an AI meeting summarizer with 200+ upvotes — validates demand
- Consumer frustrations expressed casually ("why is this so hard", "spent hours trying to...") are VALID signals — they don't need to explicitly ask for a product

REJECT (false) — not actionable opportunities:
- Bug reports or feature requests for specific large existing products — only their own team can fix these
- Version updates, compatibility issues, or migration problems within a specific product
- Self-promotion on forums, "Show HN", "how I built X" blog posts (Note: [Product Launch] posts are different — evaluate them for the underlying pain point)
- General news, opinion pieces, industry commentary
- Content marketing or advice articles disguised as pain points: "why you fail at X", productivity tips, "N things you should know", listicles — these are articles ABOUT problems, not users EXPERIENCING problems
- Aimless venting with no identifiable problem to solve ("everything sucks", pure rants)
- Internal project management issues (staffing, process, politics)
- Questions that are just asking for help using an existing product
- Security vulnerability reports
- Posts about pricing/billing of existing services (unless revealing unserved market)
- [Product Launch] products that are trivial clones, joke/novelty products, or solve no clear problem

Classify the pain type:
- pain_point: Clear frustration with existing products/apps/services/workflows that a new product could solve
- solution_request: Actively looking for a product/app/service that doesn't exist or is inadequate
- willingness_to_pay: Explicitly mentions paying for a solution
- feature_request: Wants capability that could be a standalone product (NOT internal feature requests for existing large products)
- workaround: Describes a hacky workaround, indicating a product gap
- market_validation: A product launch or competitive signal that validates demand — someone invested in solving this problem, and the space has room for alternatives"""

STAGE1_PROMPT = """Does this post contain any product opportunity signal? Look for pain points, unmet needs, market validation, or demand signals.

Platform: {platform}
Community: {community}
Engagement: {score} upvotes, {num_comments} comments
Title: {title}
Content: {content}
Top Comments: {comments}

Respond ONLY with valid JSON (no markdown, no code blocks):
{{"has_pain_point": true/false, "keywords": ["keyword1", "keyword2"], "pain_type": "pain_point|solution_request|willingness_to_pay|feature_request|workaround|market_validation", "opportunity_score": 0-5}}

Keywords should capture the core opportunity (2-5 keywords).
opportunity_score rates content quality and actionability (NOT engagement):
  1=vague frustration, 2=real pain but broad, 3=clear unmet need, 4=specific actionable opportunity, 5=strongest (willing to pay/hiring)
If has_pain_point is false, set pain_type to "", keywords to [], and opportunity_score to 0."""

STAGE1_BATCH_PROMPT = """For each post below, determine whether it contains any product opportunity signal: pain points, unmet needs, demand signals, or market validation.

{posts_text}

Respond ONLY with valid JSON (no markdown, no code blocks). Return one result per post using the post's index number:
{{"results": [
  {{"index": 0, "has_pain_point": true/false, "keywords": ["keyword1", "keyword2"], "pain_type": "pain_point|solution_request|willingness_to_pay|feature_request|workaround|market_validation", "opportunity_score": 0-5}},
  ...
]}}

Rules:
- Include a result for EVERY post index (0 to {max_index})
- Keywords should capture the core opportunity (2-5 keywords)
- opportunity_score rates content quality and actionability (NOT engagement):
  1=vague frustration, 2=real pain but broad, 3=clear unmet need, 4=specific actionable opportunity, 5=strongest (willing to pay/hiring)
- If has_pain_point is false, set pain_type to "", keywords to [], and opportunity_score to 0"""

# JSON Schema for structured output — eliminates parsing errors and missing indices
_SINGLE_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "has_pain_point": {"type": "boolean"},
        "keywords": {"type": "array", "items": {"type": "string"}},
        "pain_type": {
            "type": "string",
            "enum": ["pain_point", "solution_request", "willingness_to_pay",
                     "feature_request", "workaround", "market_validation", ""],
        },
        "opportunity_score": {"type": "integer"},
    },
    "required": ["has_pain_point", "keywords", "pain_type", "opportunity_score"],
    "additionalProperties": False,
}

_BATCH_RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "results": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "index": {"type": "integer"},
                    "has_pain_point": {"type": "boolean"},
                    "keywords": {"type": "array", "items": {"type": "string"}},
                    "pain_type": {
                        "type": "string",
                        "enum": ["pain_point", "solution_request", "willingness_to_pay",
                                 "feature_request", "workaround", "market_validation", ""],
                    },
                    "opportunity_score": {"type": "integer"},
                },
                "required": ["index", "has_pain_point", "keywords", "pain_type", "opportunity_score"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["results"],
    "additionalProperties": False,
}

# Shared LLM kwargs for Stage 1 calls — low temperature for deterministic classification.
# json_object is sufficient here; json_schema is also supported but adds maintenance overhead.
_STAGE1_LLM_KWARGS: dict = {
    "temperature": 0.3,
    "extra_body": {"enable_thinking": False},
    "response_format": {"type": "json_object"},
}

_STAGE1_SINGLE_LLM_KWARGS: dict = {
    "temperature": 0.3,
    "extra_body": {"enable_thinking": False},
    "response_format": {"type": "json_object"},
}


class RoughFilter:
    def __init__(self, llm: LLMProvider):
        self.llm = llm

    async def filter_post(
        self,
        source_id: str,
        title: str,
        content: str,
        comments: str = "",
        platform: str = "",
        community: str = "",
        score: int = 0,
        num_comments: int = 0,
    ) -> FilterResult:
        """Filter a single post. Returns FilterResult."""
        prompt = STAGE1_PROMPT.format(
            platform=platform or "unknown",
            community=community or "unknown",
            score=score,
            num_comments=num_comments,
            title=title,
            content=content[:500],  # Truncate long content to save tokens
            comments=comments[:500],
        )
        try:
            response = await self.llm.analyze(
                prompt=prompt,
                model="fast",
                system_prompt=STAGE1_SYSTEM_PROMPT,
                **_STAGE1_SINGLE_LLM_KWARGS,
            )
            data = extract_json(response)
            return FilterResult(
                has_pain_point=data.get("has_pain_point", False),
                keywords=data.get("keywords", []),
                pain_type=data.get("pain_type", ""),
                source_id=source_id,
                opportunity_score=max(0, min(5, int(float(data.get("opportunity_score", 0))))),
            )
        except Exception as e:
            # If LLM call or JSON parsing fails, skip the post
            logger.warning(f"Stage 1 filter failed for post: {e}", exc_info=True)
            return FilterResult(has_pain_point=False, keywords=[], pain_type="", source_id=source_id, opportunity_score=0)

    async def filter_chunk(self, posts: list[dict]) -> list[FilterResult]:
        """Filter a chunk of posts with a single LLM call.

        Falls back to individual filter_post calls if the batch response
        is unparseable or incomplete.
        """
        if not posts:
            return []

        # Build numbered post text
        lines = []
        for i, post in enumerate(posts):
            comments_text = ""
            if post.get("top_comments"):
                comments_text = " | Comments: " + "; ".join(
                    c.get("body", "")[:100] for c in post["top_comments"][:5]
                )
            score = post.get("score", 0)
            num_comments = post.get("num_comments", 0)
            lines.append(
                f"[{i}] Platform: {post.get('source', 'unknown')} | "
                f"Community: {post.get('community', 'unknown')} | "
                f"Engagement: {score} upvotes, {num_comments} comments\n"
                f"    Title: {post.get('title', '')}\n"
                f"    Content: {post.get('content', '')[:500]}"
                f"{comments_text}"
            )
        posts_text = "\n\n".join(lines)

        prompt = STAGE1_BATCH_PROMPT.format(
            posts_text=posts_text,
            max_index=len(posts) - 1,
        )

        try:
            response = await self.llm.analyze(
                prompt=prompt,
                model="fast",
                system_prompt=STAGE1_SYSTEM_PROMPT,
                **_STAGE1_LLM_KWARGS,
            )
            data = extract_json(response)
            results_list = data.get("results", [])

            # Index results by their index field
            indexed: dict[int, dict] = {}
            for item in results_list:
                idx = item.get("index")
                if isinstance(idx, int) and 0 <= idx < len(posts):
                    indexed[idx] = item

            # Build results, retry missing indices individually
            results: list[FilterResult] = []
            for i, post in enumerate(posts):
                if i in indexed:
                    item = indexed[i]
                    results.append(FilterResult(
                        has_pain_point=item.get("has_pain_point", False),
                        keywords=item.get("keywords", []),
                        pain_type=item.get("pain_type", ""),
                        source_id=post["source_id"],
                        opportunity_score=max(0, min(5, int(float(item.get("opportunity_score", 0))))),
                    ))
                else:
                    logger.warning(f"Batch missing index {i}, retrying individually: {post.get('title', '?')}")
                    result = await self._filter_single(post)
                    results.append(result)

            return results

        except Exception as e:
            logger.warning(f"Batch filter failed ({e}), falling back to individual calls for {len(posts)} posts")
            results = []
            for post in posts:
                result = await self._filter_single(post)
                results.append(result)
            return results

    async def _filter_single(self, post: dict) -> FilterResult:
        """Filter a single post (used as fallback). Wraps filter_post with post dict."""
        comments_text = ""
        if post.get("top_comments"):
            comments_text = "\n".join(
                f"- {c.get('body', '')}" for c in post["top_comments"][:5]
            )
        return await self.filter_post(
            source_id=post.get("source_id", ""),
            title=post.get("title", ""),
            content=post.get("content", ""),
            comments=comments_text,
            platform=post.get("source", ""),
            community=post.get("community", ""),
            score=post.get("score", 0),
            num_comments=post.get("num_comments", 0),
        )

    @observe(name="stage1-filter")
    async def filter_batch(
        self,
        posts: list[dict],
        on_progress: Callable[[int, int], Coroutine[Any, Any, None]] | None = None,
    ) -> list[dict]:
        """Filter a batch of posts using chunked LLM calls.

        Posts are split into chunks of CHUNK_SIZE and processed concurrently
        (up to CHUNK_CONCURRENCY at a time). Returns only posts with pain points.
        """
        if not posts:
            return []

        total = len(posts)
        passed = 0

        # Split into chunks
        chunks = [posts[i:i + CHUNK_SIZE] for i in range(0, total, CHUNK_SIZE)]
        semaphore = asyncio.Semaphore(CHUNK_CONCURRENCY)

        async def _process_chunk(chunk: list[dict]) -> list[tuple[dict, FilterResult]]:
            async with semaphore:
                results = await self.filter_chunk(chunk)
                return list(zip(chunk, results))

        chunk_tasks = [_process_chunk(chunk) for chunk in chunks]
        chunk_results = await asyncio.gather(*chunk_tasks)

        filtered = []
        for pairs in chunk_results:
            for post, result in pairs:
                if result.has_pain_point:
                    post["filter_keywords"] = result.keywords
                    post["pain_type"] = result.pain_type
                    post["opportunity_score"] = result.opportunity_score
                    filtered.append(post)
                    passed += 1
            if on_progress:
                await on_progress(passed, total)

        return filtered
