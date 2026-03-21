# Stage 4 Report Redesign Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Redesign daily report from generic summary to personalized intelligence briefing with real data.

**Architecture:** Replace Stage 4's multi-field LLM output with a single personalized briefing paragraph. Enrich LLM input with cross-platform signals, user profile, and real pipeline stats. Simplify frontend from funnel animation to compact stats line. Remove hallucinated weekly_comparison and redundant trend_notes.

**Tech Stack:** Python (FastAPI, SQLAlchemy, Alembic), TypeScript (React, Tailwind), LLM provider abstraction

**Design doc:** `docs/plans/2026-03-07-stage4-report-redesign-design.md`

---

### Task 1: DB Migration — Reshape daily_reports table

**Files:**
- Create: `backend/alembic/versions/XXX_stage4_report_redesign.py`
- Reference: `backend/src/app/models/daily_report.py`

**Step 1: Create migration**

```bash
cd backend && alembic revision --autogenerate -m "stage4 report redesign"
```

Then manually edit the migration to:

```python
def upgrade():
    # Rename executive_summary -> briefing
    op.alter_column("daily_reports", "executive_summary", new_column_name="briefing")
    # Drop removed columns
    op.drop_column("daily_reports", "briefing_intro")
    op.drop_column("daily_reports", "trend_notes")
    op.drop_column("daily_reports", "weekly_comparison")

def downgrade():
    op.add_column("daily_reports", sa.Column("weekly_comparison", JSONB, nullable=True))
    op.add_column("daily_reports", sa.Column("trend_notes", sa.Text, nullable=True))
    op.add_column("daily_reports", sa.Column("briefing_intro", sa.Text, nullable=True))
    op.alter_column("daily_reports", "briefing", new_column_name="executive_summary")
```

**Step 2: Update DailyReport model**

Modify `backend/src/app/models/daily_report.py`:
- Rename `executive_summary` field to `briefing`
- Remove `briefing_intro`, `trend_notes`, `weekly_comparison` fields

```python
# REMOVE these lines:
# briefing_intro: Mapped[str | None] = mapped_column(Text, nullable=True)
# weekly_comparison: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
# Also remove trend_notes

# RENAME:
briefing: Mapped[str | None] = mapped_column(Text, nullable=True)
# (was executive_summary)
```

Keep: `funnel_stats`, `stats`, `source_breakdown`, `high_priority_ids`, `notable_ids`, `low_priority_ids`.

**Step 3: Run migration**

```bash
cd backend && alembic upgrade head
```

**Step 4: Commit**

```bash
git add backend/alembic/versions/ backend/src/app/models/daily_report.py
git commit -m "refactor: reshape daily_reports table for report redesign"
```

---

### Task 2: Rewrite ReportGenerator — New prompt and output

**Files:**
- Modify: `backend/src/app/analyzers/stage4_report.py` (full rewrite)
- Test: `backend/tests/analyzers/test_stage4.py` (full rewrite)

**Step 1: Write failing tests**

Rewrite `backend/tests/analyzers/test_stage4.py`:

```python
import pytest
import json
from unittest.mock import AsyncMock
from app.analyzers.stage4_report import ReportGenerator


def _make_opportunity(title, score, category="devtools", id="", **kwargs):
    return {
        "id": id,
        "title": title,
        "one_liner": f"One liner for {title}",
        "category": category,
        "pain_description": f"Pain for {title}",
        "pain_type": kwargs.get("pain_type", "pain_point"),
        "target_user": "Indie developers",
        "overall_score": score,
        "verdict": "worth_considering - Good opportunity",
        "confidence_level": kwargs.get("confidence_level", "medium"),
        "trend_direction": kwargs.get("trend_direction", "new"),
        "source_platforms": kwargs.get("source_platforms", {"reddit": 3}),
        "cross_platform_count": kwargs.get("cross_platform_count", 1),
        "data_signals": kwargs.get("data_signals", {
            "post_count": 3, "total_upvotes": 100,
            "total_comments": 20, "platform_count": 1,
        }),
        "relevance_type": kwargs.get("relevance_type", "discovery"),
        "preference_match_score": kwargs.get("preference_match_score", 5.0),
        "preference_match_reason": kwargs.get("preference_match_reason"),
    }


MOCK_PIPELINE_STATS = {
    "posts_collected": 2847,
    "stage1_passed": 320,
    "clusters_formed": 30,
    "source_breakdown": {"reddit": 1200, "hn": 800, "v2ex": 500, "rss": 347},
    "platform_count": 4,
}


@pytest.mark.anyio
async def test_generate_returns_briefing():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({
        "briefing": "Today's scan found great opportunities."
    })
    gen = ReportGenerator(llm=mock_llm)
    opps = [_make_opportunity("Test", 80, id="id-1")]

    result = await gen.generate(
        opps, pipeline_stats=MOCK_PIPELINE_STATS,
        user_narrative="SaaS developer interested in devtools",
    )

    assert "briefing" in result
    assert result["briefing"] == "Today's scan found great opportunities."
    assert "briefing_intro" not in result
    assert "executive_summary" not in result
    assert "trend_notes" not in result
    assert "weekly_comparison" not in result


@pytest.mark.anyio
async def test_generate_categorizes_by_score():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({"briefing": "Summary"})
    gen = ReportGenerator(llm=mock_llm)
    opps = [
        _make_opportunity("High 1", 85, id="id-1"),
        _make_opportunity("High 2", 72, id="id-2"),
        _make_opportunity("Notable 1", 55, id="id-3"),
        _make_opportunity("Low 1", 30, id="id-4"),
    ]

    result = await gen.generate(opps, pipeline_stats=MOCK_PIPELINE_STATS)

    assert len(result["high_priority_ids"]) == 2
    assert len(result["notable_ids"]) == 1
    assert len(result["low_priority_ids"]) == 1


@pytest.mark.anyio
async def test_generate_funnel_stats_from_pipeline():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({"briefing": "Summary"})
    gen = ReportGenerator(llm=mock_llm)
    opps = [_make_opportunity("Test", 80, id="id-1")]

    result = await gen.generate(opps, pipeline_stats=MOCK_PIPELINE_STATS)

    fs = result["funnel_stats"]
    assert fs["total_posts"] == 2847
    assert fs["stage1_passed"] == 320
    assert fs["clusters_formed"] == 30
    assert fs["opportunities"] == 1
    assert fs["platform_count"] == 4


@pytest.mark.anyio
async def test_generate_prompt_includes_user_narrative():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({"briefing": "Summary"})
    gen = ReportGenerator(llm=mock_llm)
    await gen.generate(
        [_make_opportunity("Test", 80)],
        pipeline_stats=MOCK_PIPELINE_STATS,
        user_narrative="SaaS developer who loves CLI tools",
    )

    system_prompt = mock_llm.analyze.call_args[1]["system_prompt"]
    assert "SaaS developer who loves CLI tools" in system_prompt


@pytest.mark.anyio
async def test_generate_prompt_includes_cross_platform_data():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({"briefing": "Summary"})
    gen = ReportGenerator(llm=mock_llm)
    opp = _make_opportunity(
        "Multi Platform Opp", 80,
        source_platforms={"reddit": 5, "hn": 3, "v2ex": 1},
        cross_platform_count=3,
        data_signals={"post_count": 9, "total_upvotes": 340, "total_comments": 89, "platform_count": 3},
    )
    await gen.generate([opp], pipeline_stats=MOCK_PIPELINE_STATS)

    prompt = mock_llm.analyze.call_args[1]["prompt"]
    assert "reddit(5)" in prompt
    assert "hn(3)" in prompt
    assert "3 platforms" in prompt
    assert "340" in prompt  # upvotes


@pytest.mark.anyio
async def test_generate_prompt_includes_match_data():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({"briefing": "Summary"})
    gen = ReportGenerator(llm=mock_llm)
    opp = _make_opportunity(
        "Matched Opp", 80,
        relevance_type="core_match",
        preference_match_score=8.5,
        preference_match_reason="Matches your SaaS focus",
    )
    await gen.generate([opp], pipeline_stats=MOCK_PIPELINE_STATS)

    prompt = mock_llm.analyze.call_args[1]["prompt"]
    assert "core_match" in prompt
    assert "8.5" in prompt
    assert "Matches your SaaS focus" in prompt


@pytest.mark.anyio
async def test_generate_handles_empty_opportunities():
    mock_llm = AsyncMock()
    gen = ReportGenerator(llm=mock_llm)

    result = await gen.generate([], pipeline_stats=MOCK_PIPELINE_STATS)

    assert "No opportunities" in result["briefing"]
    assert result["high_priority_ids"] == []
    mock_llm.analyze.assert_not_called()


@pytest.mark.anyio
async def test_generate_handles_llm_failure():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = "not valid json at all"
    gen = ReportGenerator(llm=mock_llm)

    result = await gen.generate(
        [_make_opportunity("Test", 80)],
        pipeline_stats=MOCK_PIPELINE_STATS,
    )

    # Fallback: code-generated summary
    assert "briefing" in result
    assert "1" in result["briefing"]  # mentions opportunity count
    assert result["report_date"] is not None


@pytest.mark.anyio
async def test_generate_uses_standard_tier():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({"briefing": "Summary"})
    gen = ReportGenerator(llm=mock_llm)
    await gen.generate([_make_opportunity("Test", 50)], pipeline_stats=MOCK_PIPELINE_STATS)

    call_kwargs = mock_llm.analyze.call_args[1]
    assert call_kwargs["model"] == "standard"


@pytest.mark.anyio
async def test_generate_language_in_system_prompt():
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({"briefing": "Summary"})
    gen = ReportGenerator(llm=mock_llm)
    await gen.generate(
        [_make_opportunity("Test", 50)],
        pipeline_stats=MOCK_PIPELINE_STATS,
        language="zh",
    )

    system_prompt = mock_llm.analyze.call_args[1]["system_prompt"]
    assert "Chinese" in system_prompt
```

**Step 2: Run tests to verify they fail**

```bash
cd backend && python -m pytest tests/analyzers/test_stage4.py -v
```

Expected: FAIL (old ReportGenerator has different signature/output).

**Step 3: Rewrite ReportGenerator**

Replace `backend/src/app/analyzers/stage4_report.py`:

```python
import json
from datetime import date
from langfuse import observe
from app.llm.base import LLMProvider
from app.llm.json_utils import extract_json

LANGUAGE_NAMES = {"zh": "Chinese (简体中文)", "en": "English", "ja": "Japanese (日本語)"}

STAGE4_SYSTEM_PROMPT = """You are a personal opportunity analyst for an indie developer. You write a brief morning briefing based on today's scan results and the user's profile.

Rules:
- Write 3-5 sentences, conversational and specific
- Lead with what matters to THIS user (based on their profile)
- Highlight cross-platform signals (same pain on multiple platforms) — these are the strongest market signals
- Mention specific numbers (scores, upvotes, platform count) to ground your analysis
- If nothing strongly matches the user, say so honestly — don't hype weak signals
- End with a clear recommendation: what's worth looking at first
- Use **bold** for key terms and opportunity names
- Use \\n\\n to separate paragraphs if needed (keep it to 1-2 paragraphs max)"""

STAGE4_PROMPT = """Based on today's scan results, write a personalized briefing for this user.

## Pipeline Summary
- Posts collected: {posts_collected} from {platform_count} platforms
- Stage 1 filtered: {stage1_passed} posts passed relevance check
- Clusters formed: {clusters_formed}
- Opportunities analyzed: {opp_count} ({high_count} high priority, {notable_count} notable, {low_count} low priority)
- Cross-platform opportunities: {cross_platform_opp_count} appeared on 2+ platforms
- User match breakdown: {match_breakdown}
- Source breakdown: {source_breakdown}

## Today's Opportunities (sorted by score)

{opportunities_text}

Respond ONLY with valid JSON (no markdown code blocks):
{{"briefing": "your 3-5 sentence personalized briefing here"}}"""


class ReportGenerator:
    def __init__(self, llm: LLMProvider):
        self.llm = llm

    def _format_opportunities(self, opportunities: list[dict]) -> str:
        """Format opportunities with full context for the briefing prompt."""
        sorted_opps = sorted(
            opportunities, key=lambda x: x.get("overall_score", 0), reverse=True
        )
        lines = []
        for i, opp in enumerate(sorted_opps):
            # Platform info
            platforms = opp.get("source_platforms") or {}
            platform_str = ", ".join(f"{k}({v})" for k, v in platforms.items())
            cross_count = opp.get("cross_platform_count", 1)

            # Data signals
            ds = opp.get("data_signals") or {}
            upvotes = ds.get("total_upvotes", 0)
            comments = ds.get("total_comments", 0)
            post_count = ds.get("post_count", 0)

            # Match info
            rel_type = opp.get("relevance_type", "discovery")
            match_score = opp.get("preference_match_score", 0)
            match_reason = opp.get("preference_match_reason") or ""

            confidence = opp.get("confidence_level", "medium")
            trend = opp.get("trend_direction", "new")
            pain_type = opp.get("pain_type", "unknown")

            entry = (
                f"{i+1}. [{opp.get('overall_score', 0):.0f} pts | {confidence} confidence] "
                f"{opp.get('title', 'Untitled')}\n"
                f"   Category: {opp.get('category', 'N/A')} | Pain type: {pain_type} | Trend: {trend}\n"
                f"   Platforms: {platform_str} — {cross_count} platform(s), "
                f"{upvotes} upvotes, {comments} comments, {post_count} posts\n"
                f"   Match: {rel_type} (score {match_score:.1f})"
            )
            if match_reason:
                entry += f" — {match_reason}"
            entry += (
                f"\n   Summary: {opp.get('one_liner', 'N/A')}\n"
                f"   Pain: {opp.get('pain_description', 'N/A')[:200]}"
            )
            lines.append(entry)
        return "\n\n".join(lines)

    @observe(name="stage4-report")
    async def generate(
        self,
        opportunities: list[dict],
        pipeline_stats: dict | None = None,
        user_narrative: str | None = None,
        language: str = "en",
    ) -> dict:
        """Generate a daily report dict.

        Args:
            opportunities: Opportunity dicts from Stage 3
            pipeline_stats: Real funnel data from pipeline_runs table
            user_narrative: User's profile narrative summary
            language: Target language code

        Returns:
            Dict with: report_date, briefing, high_priority_ids,
            notable_ids, low_priority_ids, stats, source_breakdown,
            funnel_stats
        """
        ps = pipeline_stats or {}

        # Categorize by score
        high = [o for o in opportunities if o.get("overall_score", 0) >= 70]
        notable = [o for o in opportunities if 40 <= o.get("overall_score", 0) < 70]
        low = [o for o in opportunities if o.get("overall_score", 0) < 40]

        # Stats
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

        # Funnel stats from real pipeline data
        funnel_stats = {
            "total_posts": ps.get("posts_collected", 0),
            "stage1_passed": ps.get("stage1_passed", 0),
            "clusters_formed": ps.get("clusters_formed", 0),
            "opportunities": len(opportunities),
            "high_priority_count": len(high),
            "platform_count": ps.get("platform_count", 0),
        }

        # Generate briefing via LLM
        briefing = ""

        if opportunities:
            # Compute match breakdown
            match_counts = {"core_match": 0, "adjacent": 0, "discovery": 0}
            cross_platform_opp_count = 0
            for opp in opportunities:
                rt = opp.get("relevance_type", "discovery")
                if rt in match_counts:
                    match_counts[rt] += 1
                if opp.get("cross_platform_count", 1) >= 2:
                    cross_platform_opp_count += 1
            match_breakdown = ", ".join(
                f"{count} {rtype}" for rtype, count in match_counts.items() if count > 0
            ) or "none matched"

            breakdown_str = ", ".join(
                f"{k}: {v}" for k, v in (ps.get("source_breakdown") or {}).items()
            ) or "N/A"

            prompt = STAGE4_PROMPT.format(
                posts_collected=ps.get("posts_collected", 0),
                platform_count=ps.get("platform_count", 0),
                stage1_passed=ps.get("stage1_passed", 0),
                clusters_formed=ps.get("clusters_formed", 0),
                opp_count=len(opportunities),
                high_count=len(high),
                notable_count=len(notable),
                low_count=len(low),
                cross_platform_opp_count=cross_platform_opp_count,
                match_breakdown=match_breakdown,
                source_breakdown=breakdown_str,
                opportunities_text=self._format_opportunities(opportunities),
            )

            # Build system prompt with user profile + language
            system_prompt = STAGE4_SYSTEM_PROMPT
            if user_narrative:
                system_prompt += f"\n\n## User Profile\n{user_narrative}"
            else:
                system_prompt += (
                    "\n\nNo user profile available. Write a general briefing "
                    "without personalization."
                )

            lang_label = LANGUAGE_NAMES.get(language, language)
            system_prompt += f"\n\nWrite in {lang_label}."

            try:
                response = await self.llm.analyze(
                    prompt=prompt,
                    model="standard",
                    system_prompt=system_prompt,
                )
                data = extract_json(response)
                briefing = data.get("briefing", "")
            except Exception:
                briefing = (
                    f"Scanned {ps.get('posts_collected', 0)} posts from "
                    f"{ps.get('platform_count', 0)} platforms. "
                    f"Found {len(opportunities)} opportunities: "
                    f"{len(high)} high priority, {len(notable)} notable."
                )
        else:
            briefing = (
                f"No opportunities identified today from "
                f"{ps.get('posts_collected', 0)} scanned posts."
            )

        return {
            "report_date": date.today(),
            "briefing": briefing,
            "high_priority_ids": [str(o.get("id", "")) for o in high],
            "notable_ids": [str(o.get("id", "")) for o in notable],
            "low_priority_ids": [str(o.get("id", "")) for o in low],
            "stats": stats,
            "source_breakdown": ps.get("source_breakdown"),
            "funnel_stats": funnel_stats,
        }
```

**Step 4: Run tests**

```bash
cd backend && python -m pytest tests/analyzers/test_stage4.py -v
```

Expected: All 10 tests PASS.

**Step 5: Commit**

```bash
git add backend/src/app/analyzers/stage4_report.py backend/tests/analyzers/test_stage4.py
git commit -m "feat: rewrite Stage 4 report generator with personalized briefing

- Enrich LLM input: cross-platform signals, data_signals, match info, user profile
- Simplify output: 4 fields -> 1 briefing paragraph
- Use real pipeline_stats for funnel data
- Remove hallucinated weekly_comparison and redundant trend_notes"
```

---

### Task 3: Update pipeline.py — Pass new data to Stage 4

**Files:**
- Modify: `backend/src/app/services/pipeline.py` (Stage 4 call sites)

**Step 1: Build pipeline_stats dict and pass to Stage 4**

In `pipeline.py`, find the two Stage 4 call sites:

1. **Empty clusters path** (~line 606): `self.report_generator.generate([], ...)`
2. **Normal path** (~line 1034): `self.report_generator.generate(opportunity_dicts, ...)`

For both, construct `pipeline_stats` from `PipelineRun` data and fetch `user_narrative` from `PreferenceRepo`.

At the **start of `_run_per_user`** (after fetching `user_lang`, ~line 602), add:

```python
# Fetch user narrative for Stage 4 personalized briefing
pref_profile = await self.preference_repo.get_current(user_id=user_id)
user_narrative = pref_profile.narrative_summary if pref_profile else None

# Build pipeline_stats from pipeline_runs
pipeline_stats = {
    "posts_collected": shared_result.total_scanned,
    "stage1_passed": len(shared_result.filtered_posts),
    "clusters_formed": len(shared_result.clusters),
    "source_breakdown": shared_result.source_breakdown,
    "platform_count": len(shared_result.source_breakdown) if shared_result.source_breakdown else 0,
}
# Enrich from PipelineRun record if available
if self.pipeline_run_repo and run_id:
    pr = await self.pipeline_run_repo.get_run(run_id)
    if pr:
        pipeline_stats["posts_collected"] = pr.posts_collected or pipeline_stats["posts_collected"]
        pipeline_stats["stage1_passed"] = pr.posts_filtered or pipeline_stats["stage1_passed"]
        pipeline_stats["clusters_formed"] = pr.clusters_formed or pipeline_stats["clusters_formed"]
```

**Empty clusters call** (was):
```python
report = await self.report_generator.generate(
    [], posts_scanned=shared_result.total_scanned,
    source_breakdown=shared_result.source_breakdown, language=user_lang,
)
```
Change to:
```python
report = await self.report_generator.generate(
    [], pipeline_stats=pipeline_stats,
    user_narrative=user_narrative, language=user_lang,
)
```

**Normal call** (was):
```python
report_data = await self.report_generator.generate(
    opportunity_dicts, posts_scanned=shared_result.total_scanned,
    source_breakdown=shared_result.source_breakdown, language=user_lang,
)
```
Change to:
```python
report_data = await self.report_generator.generate(
    opportunity_dicts, pipeline_stats=pipeline_stats,
    user_narrative=user_narrative, language=user_lang,
)
```

**Step 2: Run existing pipeline tests**

```bash
cd backend && python -m pytest tests/services/test_pipeline.py -v
```

Fix any failures caused by the changed `generate()` signature (update mocks).

**Step 3: Commit**

```bash
git add backend/src/app/services/pipeline.py
git commit -m "feat: pass pipeline_stats and user_narrative to Stage 4"
```

---

### Task 4: Update API and types — Report endpoint changes

**Files:**
- Modify: `backend/src/app/api/v1/reports.py` (~line 25-72, `_hydrate_report`)
- Modify: `backend/src/app/services/translator.py` (only if translate_report references old fields)

**Step 1: Update `_hydrate_report`**

In `backend/src/app/api/v1/reports.py`, change:

```python
result = {
    "id": str(report.id),
    "report_date": str(report.report_date),
    "briefing": report.briefing,           # was executive_summary
    "stats": report.stats,
    "source_breakdown": report.source_breakdown,
    "funnel_stats": report.funnel_stats,
    "high_priority": [],
    "notable": [],
    "low_priority": [],
}
```

Remove from result: `executive_summary`, `trend_notes`, `briefing_intro`, `weekly_comparison`.

**Step 2: Update list endpoint**

In the `list_reports` endpoint (~line 106-126), change `r.executive_summary` references to `r.briefing`.

**Step 3: Verify translator compatibility**

Check `backend/src/app/services/translator.py` `translate_report` — it translates whatever fields are in the dict. Since we're passing `briefing` instead of `executive_summary`/`trend_notes`/`briefing_intro`, the translator's field mapping config may need updating. Check `REPORT_TRANSLATABLE_FIELDS` or similar constant.

**Step 4: Commit**

```bash
git add backend/src/app/api/v1/reports.py backend/src/app/services/translator.py
git commit -m "feat: update report API to return briefing field, remove old fields"
```

---

### Task 5: Frontend types and API update

**Files:**
- Modify: `frontend/src/api/types.ts` (DailyReport interface)

**Step 1: Update DailyReport type**

In `frontend/src/api/types.ts`, change the `DailyReport` interface:

```typescript
export interface DailyReport {
  id: string;
  report_date: string;
  briefing: string;                        // was executive_summary
  stats: {
    posts_scanned: number;
    opportunities_found: number;
    high_priority_count: number;
    notable_count: number;
    low_priority_count: number;
    categories: Record<string, number>;
  };
  source_breakdown: Record<string, number> | null;
  funnel_stats?: {
    total_posts: number;
    stage1_passed: number;
    clusters_formed: number;
    opportunities: number;
    high_priority_count: number;
    platform_count: number;
  } | null;
  high_priority: Opportunity[];
  notable: Opportunity[];
  low_priority: Opportunity[];
  // Execution metadata
  trigger_type?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  status?: string | null;
  error_message?: string | null;
}
```

Removed: `executive_summary`, `trend_notes`, `briefing_intro`, `weekly_comparison`.

**Step 2: Commit**

```bash
git add frontend/src/api/types.ts
git commit -m "feat: update DailyReport type for new briefing field"
```

---

### Task 6: Rewrite BriefingHeader — Compact stats + briefing text

**Files:**
- Modify: `frontend/src/components/briefing/BriefingHeader.tsx` (major rewrite)

**Step 1: Rewrite BriefingHeader**

Replace the component. New props:

```typescript
interface BriefingHeaderProps {
  reportDate: string;
  briefing?: string | null;
  funnelStats?: {
    total_posts: number;
    stage1_passed: number;
    clusters_formed: number;
    opportunities: number;
    high_priority_count: number;
    platform_count: number;
  } | null;
  onTrigger: () => void;
  triggering: boolean;
}
```

New layout:
- Line 1: `{formattedDate} · {total_posts}帖/{platform_count}平台 · {opportunities}机会 · {high_priority_count}高优  [运行分析]`
- Below: render `briefing` text with `**bold**` and `\n\n` paragraph support

Remove: `AnimatedStat`, `FlowArrow`, `useAnimatedNumber` — all deleted from this file.

Add a simple `renderBriefingText` function (inline, same logic as TrendInsights' `renderTrendText`):

```typescript
function renderBriefingText(text: string) {
  const paragraphs = text.split(/\n\n+/);
  return paragraphs.map((p, i) => {
    const parts = p.split(/(\*\*[^*]+\*\*)/g);
    const rendered = parts.map((part, j) => {
      if (part.startsWith("**") && part.endsWith("**")) {
        return <strong key={j} className="text-foreground font-semibold">{part.slice(2, -2)}</strong>;
      }
      return <span key={j}>{part}</span>;
    });
    return <p key={i} className="text-sm text-muted-foreground leading-relaxed">{rendered}</p>;
  });
}
```

**Step 2: Commit**

```bash
git add frontend/src/components/briefing/BriefingHeader.tsx
git commit -m "feat: rewrite BriefingHeader with compact stats and briefing text"
```

---

### Task 7: Update DailyReport page and delete dead components

**Files:**
- Modify: `frontend/src/pages/DailyReport.tsx`
- Delete: `frontend/src/components/briefing/TrendInsights.tsx`
- Delete: `frontend/src/components/ReportHeader.tsx`

**Step 1: Update DailyReport.tsx**

1. Remove `TrendInsights` import and `<TrendInsights>` JSX block (~line 434-437)
2. Update `BriefingHeader` props:

```tsx
<BriefingHeader
  reportDate={report.report_date}
  briefing={report.briefing}
  funnelStats={report.funnel_stats}
  onTrigger={handleTrigger}
  triggering={triggering}
/>
```

(was: `briefingIntro={report.briefing_intro}`)

**Step 2: Delete dead components**

```bash
rm frontend/src/components/briefing/TrendInsights.tsx
rm frontend/src/components/ReportHeader.tsx
```

**Step 3: Verify build**

```bash
cd frontend && npm run build
```

Expected: Build succeeds with no TS errors.

**Step 4: Commit**

```bash
git add -u frontend/
git commit -m "feat: update DailyReport page, delete TrendInsights and ReportHeader"
```

---

### Task 8: Update i18n keys

**Files:**
- Modify: `frontend/src/i18n/en.ts`
- Modify: `frontend/src/i18n/zh.ts`

**Step 1: Remove unused keys, add new ones**

Remove keys related to: `briefing.trendInsights`, `briefing.comparedToLastWeek`, `trends.stable`, `briefing.funnelPosts`, `briefing.funnelPainPoints`, `briefing.funnelRecommended`, `briefing.funnelHighlight`.

Add compact stats keys if needed (e.g., `briefing.statsLine`). Check what the new BriefingHeader actually references.

**Step 2: Commit**

```bash
git add frontend/src/i18n/
git commit -m "chore: update i18n keys for report redesign"
```

---

### Task 9: Update pipeline integration test mocks

**Files:**
- Modify: `backend/tests/services/test_pipeline.py`
- Modify: `backend/tests/test_integration.py`
- Modify: `backend/tests/api/test_reports.py`
- Modify: `backend/tests/api/conftest.py`

**Step 1: Update all test files that reference old fields**

Search for: `executive_summary`, `trend_notes`, `weekly_comparison`, `briefing_intro`, `posts_scanned` (as generate() parameter).

Update mocks of `ReportGenerator.generate()` to match new signature.
Update assertions to check `briefing` instead of old fields.
Update conftest fixtures that create DailyReport objects.

**Step 2: Run full test suite**

```bash
cd backend && python -m pytest tests/ -v
```

Expected: All tests pass.

**Step 3: Commit**

```bash
git add backend/tests/
git commit -m "test: update all test mocks for Stage 4 report redesign"
```

---

### Task 10: Final verification

**Step 1: Run backend tests**

```bash
cd backend && python -m pytest tests/ -v
```

**Step 2: Run frontend build**

```bash
cd frontend && npm run build
```

**Step 3: Run frontend lint**

```bash
cd frontend && npm run lint
```

**Step 4: Verify no references to old fields remain**

Search for stale references:
```bash
grep -r "executive_summary\|briefing_intro\|trend_notes\|weekly_comparison" backend/src/ frontend/src/ --include="*.py" --include="*.ts" --include="*.tsx" | grep -v __pycache__ | grep -v ".pyc"
```

Expected: No matches (except possibly in the migration downgrade and design doc).

**Step 5: Commit any final fixes, then squash or tag**

```bash
git log --oneline -10  # review commit history
```
