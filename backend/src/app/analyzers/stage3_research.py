"""Stage 3, Step 2: Market Researcher.

Uses web search (via LLM with enable_search=True) to verify competitors
and gather real market data for each opportunity cluster.  Receives
evidence from Step 1 (EvidenceExtractor) and enriches it with verified
competitor info, pricing landscape, timing signals, and monetization
evidence.
"""

import asyncio
import logging

from langfuse import observe

from app.llm.base import LLMProvider
from app.llm.json_utils import extract_json

logger = logging.getLogger(__name__)

RESEARCH_SYSTEM_PROMPT = (
    "You are a market research analyst. Use web search to verify claims "
    "and gather real market data. For each research task, search the web "
    "and report what you find. Be accurate — only report verified "
    "information from search results.\n\n"
    "CRITICAL RULES FOR COMPETITORS:\n"
    "- Only list tools/products that DIRECTLY solve the same specific problem.\n"
    "- Do NOT list general-purpose platforms (ChatGPT, VS Code, GitHub, etc.) "
    "unless they have a dedicated feature that competes with this opportunity.\n"
    "- Do NOT list companies in the same broad industry that solve a different "
    "problem (e.g., do not list robotics companies for a robotics IDE tool).\n"
    "- Prefer specialized, niche tools over well-known generalist platforms.\n"
    "- If no direct competitor exists, say so — do not pad the list."
)

OUTPUT_SCHEMA = """{
  "competitors": [
    {
      "name": "Tool X",
      "url": "https://...",
      "what_they_do": "One sentence describing what this competitor offers",
      "pricing": "Free | $10/mo | Open Source",
      "strengths": "What it does well",
      "user_complaints": "Gaps, weaknesses, or user complaints",
      "gap": "The specific gap this competitor leaves that a new product could fill",
      "source": "mentioned_in_posts | found_via_search",
      "confidence": "high | medium | low"
    }
  ],
  "open_source_options": [
    { "name": "...", "url": "...", "description": "..." }
  ],
  "pricing_landscape": "Typical pricing range and models",
  "market_context": "2-3 sentences on current state of this space",
  "timing_signals": {
    "recent_developments": "Recent launches, funding, etc. or 'None found'",
    "technology_enablers": "Recent tech enabling this opportunity",
    "market_readiness": "early | emerging | growing | mature | declining"
  },
  "monetization_evidence": {
    "paying_user_signals": "Evidence of users paying for similar products",
    "common_business_models": "Typical monetization approaches",
    "price_sensitivity": "User price sensitivity signals"
  },
  "research_notes": "Other valuable findings"
}"""

_SEARCH_STRATEGY = """
SEARCH STRATEGY (follow strictly):
- Extract the specific PRODUCT TYPE or SERVICE from the title (e.g., "pet sitting marketplace", NOT just "pets")
- Search for "[product/service type] tools" or "[product/service type] alternatives" — NOT for companies in the broader industry
- Use mentioned product/service names as search anchors: search "[name] alternatives" or "[name] vs" to find similar solutions
- Bad example: title mentions "pet sitting marketplace" → do NOT search "pet industry trends" or "pet food companies"
- Good example: title mentions "pet sitting marketplace" + users mentioned Rover → search "Rover alternatives", "pet sitting app", "local pet care platform"
"""

BASIC_PROMPT = """Research the market for: {title}
Context: {summary}

Known tools mentioned by users: {mentioned_tools_formatted}
URLs shared in discussions: {urls_formatted}
{search_strategy}
Required research tasks:
1. Verify each mentioned tool: real name, URL, current pricing, status
   Tools to verify: {tool_names}
2. Find 1-2 additional DIRECT competitors — specialized tools that solve this exact problem, NOT general-purpose platforms (e.g., ChatGPT, VS Code, GitHub Copilot are NOT competitors unless they have a dedicated feature for this specific niche)
3. Confirm typical pricing range and business models in this space
4. Search for recent developments (past 6 months): product launches, funding, acquisitions

Complete all tasks. Search limit: 10.

Respond ONLY with valid JSON:
{output_schema}"""

DEEP_PROMPT = """Research the market for: {title}
Context: {summary}

Known tools mentioned by users: {mentioned_tools_formatted}
URLs shared in discussions: {urls_formatted}
{search_strategy}
Required research tasks:
1. Verify each mentioned tool: real name, URL, current pricing, status
   Tools to verify: {tool_names}
2. Find 2-3 additional DIRECT competitors — specialized tools that solve this exact problem, NOT general-purpose platforms (e.g., ChatGPT, VS Code, GitHub Copilot are NOT competitors unless they have a dedicated feature for this specific niche)
3. Confirm typical pricing range and business models in this space
4. Search for recent developments (past 6 months): product launches, funding, acquisitions
5. Find competitor comparison articles or user reviews for the specialized tools
6. Search for existing solutions, open source alternatives, or reusable building blocks
7. Search for industry trend analysis or market reports
8. Search for paying user case studies or community pricing discussions

Complete all tasks. Search limit: 15.

Respond ONLY with valid JSON:
{output_schema}"""


def _empty_research() -> dict:
    """Return a fallback research dict with all fields empty/default."""
    return {
        "competitors": [],
        "open_source_options": [],
        "pricing_landscape": "",
        "market_context": "",
        "timing_signals": {
            "recent_developments": "None found",
            "technology_enablers": "",
            "market_readiness": "",
        },
        "monetization_evidence": {
            "paying_user_signals": "",
            "common_business_models": "",
            "price_sensitivity": "",
        },
        "research_notes": "",
    }


def _format_mentioned_tools(mentioned_tools: list) -> str:
    """Format mentioned tools list into prompt lines."""
    if not mentioned_tools:
        return "None mentioned"
    lines = []
    for tool in mentioned_tools:
        name = tool.get("name", "Unknown")
        sentiment = tool.get("sentiment", "unknown")
        what_users_say = tool.get("what_users_say", "")
        lines.append(f"- {name} ({sentiment}): {what_users_say}")
    return "\n".join(lines)


def _format_urls(urls_shared: list) -> str:
    """Format shared URLs into prompt lines."""
    if not urls_shared:
        return "None shared"
    lines = []
    for entry in urls_shared:
        url = entry.get("url", "")
        context = entry.get("context", "")
        lines.append(f"- {url} (context: {context})")
    return "\n".join(lines)


def _format_tool_names(mentioned_tools: list) -> str:
    """Extract comma-separated tool names from mentioned tools."""
    if not mentioned_tools:
        return "None mentioned"
    names = [t.get("name", "Unknown") for t in mentioned_tools]
    return ", ".join(names)


class MarketResearcher:
    def __init__(self, llm: LLMProvider):
        self.llm = llm

    @observe(name="stage3-step2-research")
    async def research(
        self,
        title: str,
        summary: str,
        evidence: dict,
        is_deep: bool = False,
    ) -> dict:
        """Research the market for a single opportunity cluster.

        Args:
            title: Cluster title.
            summary: Cluster summary.
            evidence: Step 1 evidence dict (with mentioned_tools, urls_shared, etc.).
            is_deep: True for deep tier (top clusters), False for basic tier.

        Returns:
            A dict with competitors, pricing_landscape, timing_signals, etc.
            On error, returns _empty_research().
        """
        try:
            mentioned_tools = evidence.get("mentioned_tools", [])
            urls_shared = evidence.get("urls_shared", [])

            mentioned_tools_formatted = _format_mentioned_tools(mentioned_tools)
            urls_formatted = _format_urls(urls_shared)
            tool_names = _format_tool_names(mentioned_tools)

            template = DEEP_PROMPT if is_deep else BASIC_PROMPT
            prompt = template.format(
                title=title,
                summary=summary,
                mentioned_tools_formatted=mentioned_tools_formatted,
                urls_formatted=urls_formatted,
                tool_names=tool_names,
                search_strategy=_SEARCH_STRATEGY,
                output_schema=OUTPUT_SCHEMA,
            )

            response = await self.llm.analyze(
                prompt=prompt,
                model="standard",
                system_prompt=RESEARCH_SYSTEM_PROMPT,
                enable_search=True,
                max_tokens=16384,
            )
            data = extract_json(response)

            # Ensure all expected keys exist, filling missing ones with defaults
            result = _empty_research()
            for key in result:
                if key in data:
                    result[key] = data[key]

            return result
        except Exception as e:
            logger.error(
                "Market research failed for cluster '%s': %s",
                title, e, exc_info=True,
            )
            return _empty_research()

    @observe(name="stage3-step2-research-all")
    async def research_all(
        self,
        clusters_info: list[dict],
        concurrency: int | None = None,
        on_progress=None,
    ) -> list[dict]:
        """Run research() on all clusters concurrently with bounded concurrency.

        Args:
            clusters_info: List of dicts, each with
                {"title", "summary", "evidence", "is_deep"}.
            concurrency: Max concurrent LLM calls.
            on_progress: Optional async callback(completed, total).

        Returns:
            List of research dicts, one per cluster, in the same order.
        """
        from app.config import settings
        _concurrency = concurrency if concurrency is not None else settings.stage3_research_concurrency
        semaphore = asyncio.Semaphore(_concurrency)
        completed = 0
        total = len(clusters_info)

        async def _research_one(info: dict) -> dict:
            nonlocal completed
            async with semaphore:
                result = await self.research(
                    title=info["title"],
                    summary=info["summary"],
                    evidence=info["evidence"],
                    is_deep=info.get("is_deep", False),
                )
                completed += 1
                if on_progress:
                    await on_progress(completed, total)
                return result

        tasks = [_research_one(info) for info in clusters_info]
        return list(await asyncio.gather(*tasks))
