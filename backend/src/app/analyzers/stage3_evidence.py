"""Stage 3, Step 1: Evidence Extractor.

Extracts structured factual evidence from opportunity cluster posts using a
fast LLM call.  This step does NOT analyze or score — it only extracts what
is explicitly present in the posts.
"""

import asyncio
import html as html_lib
import json
import logging

from langfuse import observe

from app.llm.base import LLMProvider
from app.llm.json_utils import extract_json

logger = logging.getLogger(__name__)

EVIDENCE_SYSTEM_PROMPT = (
    "You are a fact extraction system. Extract information ONLY from the "
    "provided posts. Do NOT invent, infer, or add any information not "
    "explicitly present in the text. If no evidence exists for a field, "
    "return an empty array []."
)

EVIDENCE_SCHEMA = """{
  "pain_points": [
    {"description": "...", "severity": "blocking|painful|annoying|mild", "affected_users": "...", "source_posts": [0, 2]}
  ],
  "user_quotes": [
    {"quote": "Exact text from post/comment", "source_index": 0, "context": "who said it and why"}
  ],
  "mentioned_tools": [
    {"name": "Tool X", "sentiment": "negative|positive|neutral|mixed", "mentioned_in": [1], "what_users_say": "..."}
  ],
  "workarounds": ["..."],
  "pay_signals": ["..."],
  "target_user_hints": ["..."],
  "solution_requests": ["..."],
  "urls_shared": [{"url": "https://...", "context": "...", "post_index": 0}],
  "scale_indicators": [{"evidence": "...", "post_index": 0}],
  "use_cases": ["..."]
}"""

EVIDENCE_PROMPT = """Extract factual evidence from these forum posts about: {cluster_title}

## Posts
{formatted_posts}

## Hard Rules
- ONLY extract information explicitly present in the posts above
- user_quotes must be EXACT text — no paraphrasing, no fabrication
- mentioned_tools must be real product/tool names from posts, not generic categories
- If no evidence exists for a field, return an empty array []
- Do NOT infer, speculate, or add context beyond what's written

Respond ONLY with valid JSON:
{schema}"""

# Truncation limits
MAX_CONTENT_CHARS = 1500
MAX_COMMENT_CHARS = 500
MAX_COMMENTS_PER_POST = 8
MAX_POSTS_PER_CLUSTER = 15


def _empty_evidence() -> dict:
    """Return a dict with all 10 evidence fields set to empty lists."""
    return {
        "pain_points": [],
        "user_quotes": [],
        "mentioned_tools": [],
        "workarounds": [],
        "pay_signals": [],
        "target_user_hints": [],
        "solution_requests": [],
        "urls_shared": [],
        "scale_indicators": [],
        "use_cases": [],
    }


def evidence_from_single_post(post: dict) -> dict:
    """Create minimal evidence from a single post without LLM extraction.

    For single-post clusters, LLM extraction just paraphrases the content
    (completion/prompt ratio ~6x). This function passes through the post
    content directly in the expected evidence format.
    """
    title = post.get("title", "")
    content = post.get("content", "")
    url = post.get("url", "")
    pain_type = post.get("pain_type", "")

    result = _empty_evidence()

    if title:
        result["pain_points"] = [{
            "description": title,
            "severity": "unknown",
            "affected_users": "",
            "source_posts": [0],
        }]

    if content:
        result["user_quotes"] = [{
            "quote": content[:500],
            "source_index": 0,
            "context": f"Original post on {post.get('source', 'unknown')}",
        }]

    if url:
        result["urls_shared"] = [{"url": url, "context": title, "post_index": 0}]

    if pain_type == "willingness_to_pay":
        result["pay_signals"] = [title]
    elif pain_type == "workaround":
        result["workarounds"] = [content[:300] if content else title]
    elif pain_type == "solution_request":
        result["solution_requests"] = [title]

    return result


class EvidenceExtractor:
    def __init__(self, llm: LLMProvider):
        self.llm = llm

    def _format_posts(self, cluster) -> str:
        """Format cluster posts for the extraction prompt.

        Limits:
        - Posts per cluster: 15 (top by score)
        - Post content: 1500 chars
        - Comment body: 500 chars
        - Comments per post: 8
        """
        posts = cluster.posts
        if len(posts) > MAX_POSTS_PER_CLUSTER:
            logger.info(
                "Cluster '%s' has %d posts, capping to top %d by score",
                cluster.title, len(posts), MAX_POSTS_PER_CLUSTER,
            )
            posts = sorted(
                posts,
                key=lambda p: p.get("score", 0),
                reverse=True,
            )[:MAX_POSTS_PER_CLUSTER]

        lines = []
        for i, post in enumerate(posts):
            platform = post.get("source", "unknown")
            community = post.get("community", "")
            comments_text = ""
            if post.get("top_comments"):
                comment_lines = []
                for c in post["top_comments"][:MAX_COMMENTS_PER_POST]:
                    score = c.get("score", 0)
                    author = c.get("author", "anon")
                    body = html_lib.unescape(c.get("body", ""))[:MAX_COMMENT_CHARS]
                    comment_lines.append(
                        f"      - [{score} upvotes] {author}: {body}"
                    )
                comments_text = "\n    Comments:\n" + "\n".join(comment_lines)

            content = html_lib.unescape(post.get("content", ""))[:MAX_CONTENT_CHARS]
            score = post.get("score", 0)
            num_comments = post.get("num_comments", 0)
            url = post.get("url", "N/A")

            lines.append(
                f"### Post {i + 1} (Platform: {platform}, Community: {community})\n"
                f"Title: {html_lib.unescape(post.get('title', ''))}\n"
                f"URL: {url}\n"
                f"Score: {score} upvotes, {num_comments} comments\n"
                f"Content: {content}"
                f"{comments_text}"
            )
        return "\n\n".join(lines)

    @observe(name="stage3-step1-evidence")
    async def extract(self, cluster) -> dict:
        """Extract structured evidence from a single opportunity cluster.

        Returns a dict with 10 evidence fields. On error, returns empty evidence.
        """
        try:
            formatted_posts = self._format_posts(cluster)
            prompt = EVIDENCE_PROMPT.format(
                cluster_title=cluster.title,
                formatted_posts=formatted_posts,
                schema=EVIDENCE_SCHEMA,
            )
            response = await self.llm.analyze(
                prompt=prompt,
                model="fast",
                system_prompt=EVIDENCE_SYSTEM_PROMPT,
                response_format={"type": "json_object"},
            )
            data = extract_json(response)

            # Ensure all expected keys exist, filling missing ones with []
            result = _empty_evidence()
            for key in result:
                if key in data:
                    result[key] = data[key]

            return result
        except Exception as e:
            logger.error(
                "Evidence extraction failed for cluster '%s': %s",
                cluster.title, e, exc_info=True,
            )
            return _empty_evidence()

    @observe(name="stage3-step1-evidence-all")
    async def extract_all(
        self,
        clusters: list,
        concurrency: int | None = None,
        on_progress=None,
    ) -> list[dict]:
        """Run extract() on all clusters concurrently with bounded concurrency.

        Args:
            clusters: List of OpportunityCluster objects.
            concurrency: Max concurrent LLM calls.
            on_progress: Optional async callback(completed, total).

        Returns:
            List of evidence dicts, one per cluster, in the same order.
        """
        from app.config import settings
        _concurrency = concurrency if concurrency is not None else settings.stage3_evidence_concurrency
        semaphore = asyncio.Semaphore(_concurrency)
        completed = 0
        total = len(clusters)

        async def _extract_one(cluster) -> dict:
            nonlocal completed
            async with semaphore:
                result = await self.extract(cluster)
                completed += 1
                if on_progress:
                    await on_progress(completed, total)
                return result

        tasks = [_extract_one(c) for c in clusters]
        return list(await asyncio.gather(*tasks))
