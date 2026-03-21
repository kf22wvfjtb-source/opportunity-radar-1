# Daily Briefing Redesign Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Transform the DailyReport page from a card grid into a premium personal briefing experience with narrative structure, progressive disclosure, and polished visual design.

**Architecture:** Backend adds new fields to Stage 3 (signal_hook, tldr) and Stage 4 (briefing_intro, funnel_stats, weekly_comparison). Frontend replaces DailyReport.tsx with a new briefing layout using 6 modules: header, highlight, worth-your-attention cards, quick scan rows, trend insights, and a redesigned detail panel. All changes are backward-compatible — old reports without new fields degrade gracefully.

**Tech Stack:** Python/FastAPI (backend), React 19 + TypeScript + Tailwind 4 + shadcn/ui (frontend), Alembic (migrations), pytest (backend tests)

**Design doc:** `docs/plans/2026-03-02-daily-briefing-redesign.md`

---

## Task 1: Backend — Add new columns to Opportunity and DailyReport models

**Files:**
- Create: `backend/alembic/versions/005_daily_briefing_fields.py`
- Modify: `backend/src/app/models/opportunity.py`
- Modify: `backend/src/app/models/daily_report.py`

**Step 1: Create Alembic migration**

```python
# backend/alembic/versions/005_daily_briefing_fields.py
"""Add briefing fields to opportunities and daily_reports"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "005_daily_briefing_fields"
down_revision = "004_user_fact_system"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Opportunity: signal_hook and tldr
    op.add_column("opportunities", sa.Column("signal_hook", sa.Text(), nullable=True))
    op.add_column("opportunities", sa.Column("tldr", JSONB(), nullable=True))

    # DailyReport: briefing_intro, funnel_stats, weekly_comparison
    op.add_column("daily_reports", sa.Column("briefing_intro", sa.Text(), nullable=True))
    op.add_column("daily_reports", sa.Column("funnel_stats", JSONB(), nullable=True))
    op.add_column("daily_reports", sa.Column("weekly_comparison", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("opportunities", "signal_hook")
    op.drop_column("opportunities", "tldr")
    op.drop_column("daily_reports", "briefing_intro")
    op.drop_column("daily_reports", "funnel_stats")
    op.drop_column("daily_reports", "weekly_comparison")
```

**Step 2: Add columns to Opportunity model**

In `backend/src/app/models/opportunity.py`, add after the `verdict` field (line 63):

```python
    # Briefing fields
    signal_hook: Mapped[str | None] = mapped_column(Text, nullable=True)
    tldr: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
```

**Step 3: Add columns to DailyReport model**

In `backend/src/app/models/daily_report.py`, add after `source_breakdown` (line 32):

```python
    # Briefing fields
    briefing_intro: Mapped[str | None] = mapped_column(Text, nullable=True)
    funnel_stats: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    weekly_comparison: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
```

**Step 4: Run migration**

```bash
cd backend && alembic upgrade head
```

**Step 5: Commit**

```bash
git add backend/alembic/versions/005_daily_briefing_fields.py backend/src/app/models/opportunity.py backend/src/app/models/daily_report.py
git commit -m "feat: add briefing fields to opportunity and daily_report models"
```

---

## Task 2: Backend — Add signal_hook and tldr to Stage 3 prompt and output

**Files:**
- Modify: `backend/src/app/analyzers/stage3_deep_analysis.py`
- Modify: `backend/tests/analyzers/test_stage3.py`

**Step 1: Write test for new fields**

Add to `backend/tests/analyzers/test_stage3.py`:

```python
@pytest.mark.anyio
async def test_analyze_cluster_includes_briefing_fields():
    """Stage 3 should produce signal_hook and tldr fields."""
    mock_llm = AsyncMock()
    response = _make_valid_response(
        signal_hook="5 indie devs on Reddit complaining about the same CI/CD problem",
        tldr={
            "pain": "Developers waste hours configuring CI pipelines manually",
            "competition": "Existing tools (Jenkins, GitHub Actions) are over-engineered for solo devs",
            "feasibility": "A focused CLI tool could ship in 1-2 weeks",
            "monetization": "Freemium at $10-20/mo, similar to Railway pricing"
        },
    )
    mock_llm.analyze.return_value = json.dumps(response)

    analyzer = DeepAnalyzer(llm=mock_llm)
    cluster = _make_cluster()
    result = await analyzer.analyze_cluster(cluster, preference_profile="Likes devtools")

    assert "signal_hook" in result
    assert isinstance(result["signal_hook"], str)
    assert len(result["signal_hook"]) > 0
    assert "tldr" in result
    assert isinstance(result["tldr"], dict)
    assert set(result["tldr"].keys()) == {"pain", "competition", "feasibility", "monetization"}
```

**Step 2: Run test to verify it fails**

```bash
cd backend && python -m pytest tests/analyzers/test_stage3.py::test_analyze_cluster_includes_briefing_fields -v
```

Expected: FAIL (signal_hook and tldr not in prompt output)

**Step 3: Update `_make_valid_response` helper** to include the new fields by default

In `test_stage3.py`, update the `_make_valid_response` function to include:

```python
        "signal_hook": "Users are frustrated with existing developer tools in this space",
        "tldr": {
            "pain": "Developers report spending hours on tasks that should take minutes",
            "competition": "Existing tools are too complex and expensive",
            "feasibility": "MVP can be built in 1-2 weeks with standard tech stack",
            "monetization": "Freemium model at $10-30/mo based on competitor pricing"
        },
```

**Step 4: Update STAGE3_PROMPT**

In `stage3_deep_analysis.py`, add these two fields to the JSON schema in `STAGE3_PROMPT`, after the `"one_liner"` field:

```
  "signal_hook": "One compelling sentence about WHY this is a real signal worth noting — mention specific evidence like post counts, platform spread, or user quotes. This appears on the card to help users decide whether to click.",
  "tldr": {{
    "pain": "One sentence: what's the pain and how strong is the evidence?",
    "competition": "One sentence: what's the competitive landscape?",
    "feasibility": "One sentence: how hard to build and how long?",
    "monetization": "One sentence: how to make money and how much?"
  }},
```

**Step 5: Add signal_hook to text_fields sanitization list**

In `analyze_cluster()` method (~line 191), add `"signal_hook"` to the `text_fields` list.

**Step 6: Run tests**

```bash
cd backend && python -m pytest tests/analyzers/test_stage3.py -v
```

Expected: ALL PASS

**Step 7: Commit**

```bash
git add backend/src/app/analyzers/stage3_deep_analysis.py backend/tests/analyzers/test_stage3.py
git commit -m "feat: add signal_hook and tldr fields to Stage 3 analysis"
```

---

## Task 3: Backend — Add briefing_intro, funnel_stats, weekly_comparison to Stage 4

**Files:**
- Modify: `backend/src/app/analyzers/stage4_report.py`
- Modify: `backend/tests/analyzers/test_stage4.py`

**Step 1: Write test for new fields**

Add to `backend/tests/analyzers/test_stage4.py`:

```python
@pytest.mark.anyio
async def test_generate_includes_briefing_fields():
    """Stage 4 should produce briefing_intro, funnel_stats."""
    mock_llm = AsyncMock()
    mock_llm.analyze.return_value = json.dumps({
        "executive_summary": "Summary here",
        "trend_notes": "Trends here",
        "briefing_intro": "Scanned 300 posts from 5 sources, found 3 signals worth your attention.",
        "weekly_comparison": {
            "devtools": {"this_week": 5, "last_week": 3, "change_pct": 67},
            "ai_app": {"this_week": 2, "last_week": 2, "change_pct": 0},
        },
    })

    gen = ReportGenerator(llm=mock_llm)
    opps = [
        _make_opportunity("Opp 1", 80, id="id-1"),
        _make_opportunity("Opp 2", 55, id="id-2"),
        _make_opportunity("Opp 3", 30, id="id-3"),
    ]

    result = await gen.generate(opps, posts_scanned=300, source_breakdown={"reddit": 200, "hn": 100})

    # briefing_intro from LLM
    assert "briefing_intro" in result
    assert isinstance(result["briefing_intro"], str)
    # funnel_stats computed from data
    assert "funnel_stats" in result
    assert result["funnel_stats"]["total_posts"] == 300
    assert result["funnel_stats"]["opportunities_found"] == 3
    assert result["funnel_stats"]["high_priority_count"] == 1
    assert result["funnel_stats"]["highlight_score"] == 80
    # weekly_comparison from LLM
    assert "weekly_comparison" in result
```

**Step 2: Run test to verify it fails**

```bash
cd backend && python -m pytest tests/analyzers/test_stage4.py::test_generate_includes_briefing_fields -v
```

**Step 3: Update STAGE4_SUMMARY_PROMPT**

In `stage4_report.py`, update the JSON response format in `STAGE4_SUMMARY_PROMPT` to request:

```
Respond ONLY with valid JSON (do not wrap in markdown code blocks).
Use \\n\\n inside JSON string values to separate paragraphs:
{{
  "executive_summary": "...",
  "trend_notes": "...",
  "briefing_intro": "A single conversational sentence summarizing today's findings for the user. Example: 'Scanned 300 posts from 5 sources today — found 3 signals worth your attention, led by a rising demand for API doc tooling.' Be specific with numbers.",
  "weekly_comparison": {{
    "category_name": {{"this_week": count, "last_week": estimated_count, "change_pct": percentage}},
    ...for each category that has opportunities...
  }}
}}
```

**Step 4: Update `generate()` method**

In the `generate()` method, after extracting `executive_summary` and `trend_notes`, add:

```python
briefing_intro = data.get("briefing_intro", "")
weekly_comparison = data.get("weekly_comparison", {})
```

Add `funnel_stats` computation (computed, not LLM-generated):

```python
# Compute funnel stats
sorted_opps = sorted(opportunities, key=lambda x: x.get("overall_score", 0), reverse=True)
highlight_score = sorted_opps[0].get("overall_score", 0) if sorted_opps else 0
funnel_stats = {
    "total_posts": posts_scanned,
    "pain_points_found": len(opportunities),
    "opportunities_found": len(opportunities),
    "high_priority_count": len(high),
    "highlight_score": highlight_score,
}
```

Add to return dict:

```python
"briefing_intro": briefing_intro,
"funnel_stats": funnel_stats,
"weekly_comparison": weekly_comparison,
```

**Step 5: Run tests**

```bash
cd backend && python -m pytest tests/analyzers/test_stage4.py -v
```

Expected: ALL PASS

**Step 6: Commit**

```bash
git add backend/src/app/analyzers/stage4_report.py backend/tests/analyzers/test_stage4.py
git commit -m "feat: add briefing_intro, funnel_stats, weekly_comparison to Stage 4"
```

---

## Task 4: Backend — Update serializer and API hydration

**Files:**
- Modify: `backend/src/app/api/serializers.py`
- Modify: `backend/src/app/api/v1/reports.py`

**Step 1: Add new fields to serialize_opportunity**

In `backend/src/app/api/serializers.py`, add after the `"verdict"` line:

```python
        # Briefing fields
        "signal_hook": opp.signal_hook,
        "tldr": opp.tldr,
```

**Step 2: Add new fields to _hydrate_report**

In `backend/src/app/api/v1/reports.py`, update the `_hydrate_report` function's result dict to include:

```python
        "briefing_intro": report.briefing_intro,
        "funnel_stats": report.funnel_stats,
        "weekly_comparison": report.weekly_comparison,
```

**Step 3: Run existing API tests to verify no regressions**

```bash
cd backend && python -m pytest tests/api/test_reports.py -v
```

Expected: ALL PASS

**Step 4: Commit**

```bash
git add backend/src/app/api/serializers.py backend/src/app/api/v1/reports.py
git commit -m "feat: expose briefing fields in API serialization"
```

---

## Task 5: Frontend — Update TypeScript types and i18n

**Files:**
- Modify: `frontend/src/api/types.ts`
- Modify: `frontend/src/i18n/en.ts`
- Modify: `frontend/src/i18n/zh.ts`

**Step 1: Add new fields to Opportunity type**

In `frontend/src/api/types.ts`, add to the Opportunity interface after `verdict`:

```typescript
  signal_hook?: string | null;
  tldr?: {
    pain: string;
    competition: string;
    feasibility: string;
    monetization: string;
  } | null;
```

**Step 2: Add new fields to DailyReport type**

Add to DailyReport interface after `source_breakdown`:

```typescript
  briefing_intro?: string | null;
  funnel_stats?: {
    total_posts: number;
    pain_points_found: number;
    opportunities_found: number;
    high_priority_count: number;
    highlight_score: number;
  } | null;
  weekly_comparison?: Record<string, {
    this_week: number;
    last_week: number;
    change_pct: number;
  }> | null;
```

**Step 3: Add i18n keys for briefing**

In `frontend/src/i18n/en.ts`, add a `briefing` section:

```typescript
briefing: {
  yourBriefing: "Your Opportunity Briefing",
  todayHighlight: "Today's Highlight",
  worthAttention: "Worth Your Attention",
  quickScan: "Quick Scan",
  trendInsights: "This Week's Trends",
  recommendedForYou: "Recommended for you",
  showMore: "Show {{count}} more",
  showAll: "Show all",
  noHighlight: "No standout signals today",
  emptyDay: "No new signals today. Your radar is still scanning — check back tomorrow.",
  funnelPosts: "posts scanned",
  funnelPainPoints: "pain points",
  funnelRecommended: "recommended",
  funnelHighlight: "highlight",
  comparedToLastWeek: "Compared to last week",
  categoryUp: "{{category}} up {{pct}}%",
  categoryDown: "{{category}} down {{pct}}%",
  categoryStable: "{{category}} stable",
  tldrPain: "Pain",
  tldrCompetition: "Competition",
  tldrFeasibility: "Feasibility",
  tldrMonetization: "Monetization",
  viewDetails: "View Details",
  skip: "Skip",
},
```

Add equivalent Chinese translations in `zh.ts`:

```typescript
briefing: {
  yourBriefing: "你的机会简报",
  todayHighlight: "今日亮点",
  worthAttention: "值得关注",
  quickScan: "快速浏览",
  trendInsights: "本周趋势",
  recommendedForYou: "推荐给你的理由",
  showMore: "还有 {{count}} 个",
  showAll: "展开全部",
  noHighlight: "今天没有特别突出的信号",
  emptyDay: "今天没有发现新信号。你的雷达仍在运行，明天再来看看。",
  funnelPosts: "条帖子",
  funnelPainPoints: "个痛点",
  funnelRecommended: "个推荐",
  funnelHighlight: "个亮点",
  comparedToLastWeek: "相比上周",
  categoryUp: "{{category}} 增长 {{pct}}%",
  categoryDown: "{{category}} 下降 {{pct}}%",
  categoryStable: "{{category}} 稳定",
  tldrPain: "痛点",
  tldrCompetition: "竞品",
  tldrFeasibility: "可行性",
  tldrMonetization: "变现",
  viewDetails: "查看详情",
  skip: "跳过",
},
```

**Step 4: Verify frontend compiles**

```bash
cd frontend && npx tsc --noEmit
```

**Step 5: Commit**

```bash
git add frontend/src/api/types.ts frontend/src/i18n/en.ts frontend/src/i18n/zh.ts
git commit -m "feat: add briefing types and i18n keys"
```

---

## Task 6: Frontend — Create BriefingHeader component

**Files:**
- Create: `frontend/src/components/briefing/BriefingHeader.tsx`

**Goal:** Replace the current ReportHeader with a narrative header featuring a one-line intro and funnel stats visualization.

**Step 1: Create the component**

Create `frontend/src/components/briefing/BriefingHeader.tsx`. This component receives:

```typescript
interface BriefingHeaderProps {
  reportDate: string;
  briefingIntro?: string | null;
  funnelStats?: {
    total_posts: number;
    pain_points_found: number;
    opportunities_found: number;
    high_priority_count: number;
    highlight_score: number;
  } | null;
  onTrigger: () => void;
  triggering: boolean;
}
```

Design requirements:
- Date display: "3月2日 · 你的机会简报" format using locale-aware date
- briefing_intro as natural language paragraph (fallback to generic text if null)
- Funnel stats as 4 animated stat blocks connected with subtle flow arrows: posts → pain points → recommended → highlight
- Each stat block: large number on top, label below, subtle background with gradient
- "Re-analyze" button: ghost/outline variant, visually de-emphasized
- Entry animation: stats should count up from 0 when visible (use `useEffect` with `requestAnimationFrame`)
- Premium feel: subtle gradient border, glass-morphism effect on stat blocks

**Step 2: Verify it renders**

```bash
cd frontend && npm run dev
```

Manually verify: navigate to daily report, confirm header renders.

**Step 3: Commit**

```bash
git add frontend/src/components/briefing/BriefingHeader.tsx
git commit -m "feat: add BriefingHeader component with funnel stats"
```

---

## Task 7: Frontend — Create HighlightCard component

**Files:**
- Create: `frontend/src/components/briefing/HighlightCard.tsx`

**Goal:** A large, expanded card for the #1 opportunity that provides enough context to judge without clicking into details.

**Step 1: Create the component**

Props:

```typescript
interface HighlightCardProps {
  opportunity: Opportunity;
  onStatusUpdate: (id: string, status: string, reason?: string) => void;
  onViewDetails: () => void;
}
```

Layout (top to bottom):
1. Score badge (extra large, with gradient ring effect) + Title (large font)
2. `signal_hook` text (or fallback to `one_liner`) — this is the compelling hook
3. `preference_match_reason` in a highlighted callout box (label: "Recommended for you")
4. `tldr` as 4 mini-cards in a 2×2 grid, each with icon + label + one sentence: pain (🔥), competition (⚔️), feasibility (🔧), monetization (💰)
5. Badges row: category, pain_type, trend, platforms
6. Action buttons: [Interested ✓] [Skip] [View Details →]

Design requirements:
- Card should feel like a hero section, not just a bigger card
- Score badge: gradient background matching score range, subtle glow/shadow
- signal_hook: slightly larger text, max 2 lines
- TL;DR grid: each cell has a colored left-border accent, compact text
- Hover on "View Details" shows arrow animation
- Responsive: on smaller screens, TL;DR grid goes to single column

**Step 2: Verify**

```bash
cd frontend && npm run dev
```

**Step 3: Commit**

```bash
git add frontend/src/components/briefing/HighlightCard.tsx
git commit -m "feat: add HighlightCard component for today's highlight"
```

---

## Task 8: Frontend — Create EnhancedCard component

**Files:**
- Create: `frontend/src/components/briefing/EnhancedCard.tsx`

**Goal:** Enhanced version of OpportunityCard with signal_hook line and preference match indicator.

**Step 1: Create the component**

Props: Same as current `OpportunityCard` — `{opportunity: Opportunity; onClick: () => void}`

Changes from current OpportunityCard:
1. Add `signal_hook` as a third line after one_liner (muted color, italic, 1-line clamp)
2. If `preference_match_score >= 7`, show a small "✦ Matches you" indicator badge
3. Score badge: use a gradient ring or arc instead of flat colored background
4. Hover effect: subtle scale(1.01) + shadow elevation + border glow
5. Entry animation: stagger fade-in (receive `index` prop for delay calculation)

Design requirements:
- Cards must feel tactile — hover should feel like lifting off the surface
- Gradient score badge that transitions smoothly between green/amber/red ranges
- `signal_hook` text should be clearly visually distinct from `one_liner` (different weight/style)

**Step 2: Verify**

**Step 3: Commit**

```bash
git add frontend/src/components/briefing/EnhancedCard.tsx
git commit -m "feat: add EnhancedCard with signal hook and match indicator"
```

---

## Task 9: Frontend — Create CompactRow component

**Files:**
- Create: `frontend/src/components/briefing/CompactRow.tsx`

**Goal:** Minimal one-line representation for quick-scan opportunities.

**Step 1: Create the component**

Props:

```typescript
interface CompactRowProps {
  opportunity: Opportunity;
  onClick: () => void;
}
```

Layout: Single row — `[score] [title (truncated)] [category badge] [trend icon]`
- Score: small number with colored background (same palette as cards)
- Title: truncated to 1 line, flex-grow
- Category: small outline badge
- Trend: small icon only (no text)
- Hover: background highlight + cursor pointer
- Click opens detail panel

Design: Clean, minimal. Think of a compact file listing.

**Step 2: Commit**

```bash
git add frontend/src/components/briefing/CompactRow.tsx
git commit -m "feat: add CompactRow component for quick scan section"
```

---

## Task 10: Frontend — Create TrendInsights component

**Files:**
- Create: `frontend/src/components/briefing/TrendInsights.tsx`

**Goal:** Week-over-week trend visualization with category heat bars.

**Step 1: Create the component**

Props:

```typescript
interface TrendInsightsProps {
  trendNotes?: string | null;
  weeklyComparison?: Record<string, {
    this_week: number;
    last_week: number;
    change_pct: number;
  }> | null;
}
```

Layout:
1. Section title: "This Week's Trends"
2. `trendNotes` rendered with FormattedText (reuse existing)
3. If `weeklyComparison` exists: horizontal bar chart showing category counts
   - Each bar: category label | bar (width proportional to count) | change indicator (↑ +40% / → stable / ↓ -20%)
   - Bars colored by change: green if up, gray if stable, red if down
   - Animate bars in from left on mount

Fallback: If no `weeklyComparison`, just show `trendNotes`.

**Step 2: Commit**

```bash
git add frontend/src/components/briefing/TrendInsights.tsx
git commit -m "feat: add TrendInsights component with weekly comparison"
```

---

## Task 11: Frontend — Redesign OpportunityDetail with progressive disclosure

**Files:**
- Modify: `frontend/src/components/opportunity-detail.tsx`

**Goal:** Restructure from a flat 10-section wall to TL;DR first screen + collapsible full analysis.

**Step 1: Refactor the component**

Keep all existing data display code but reorganize into two zones:

**Zone 1 (Always visible — "30-second judgment"):**
- Score badge (large) + Title + one_liner
- `preference_match_reason` callout (promoted from bottom)
- `tldr` 4-point summary (if available), else skip
- Action buttons: [Interested ✓] [Skip]

**Zone 2 (Collapsed by default — "Full analysis"):**
- Wrap in a `Collapsible` component with trigger "View full analysis ▾"
- Inside: all existing sections (pain, market, competitors, feasibility, monetization, scores) each wrapped in their own collapsible accordion section
- Each section: `CollapsibleTrigger` with section title + `CollapsibleContent` with the data

Backward compatibility: If `tldr` is null (old data), Zone 1 shows score + title + one_liner + verdict + action buttons. Zone 2 shown expanded by default.

Design requirements:
- Zone 1 should feel complete on its own — user should NOT feel they're missing info
- "View full analysis" trigger should be visually interesting, not just a boring button
- Accordion sections: smooth height animations, subtle background differentiation

**Step 2: Verify with existing data**

```bash
cd frontend && npm run dev
```

Click an opportunity card — detail should show TL;DR first, full analysis collapsed.

**Step 3: Commit**

```bash
git add frontend/src/components/opportunity-detail.tsx
git commit -m "feat: redesign opportunity detail with progressive disclosure"
```

---

## Task 12: Frontend — Rewrite DailyReport page with briefing layout

**Files:**
- Modify: `frontend/src/pages/DailyReport.tsx`

**Goal:** Compose all new components into the briefing layout, replacing the current tier-based card grid.

**Step 1: Refactor DailyReport.tsx**

Replace the current structure with:

```tsx
<div className="space-y-8 p-6 max-w-4xl mx-auto">
  {/* Analysis progress (unchanged) */}
  {triggering && <AnalysisProgress ... />}

  {/* Module 1: Briefing Header */}
  <BriefingHeader
    reportDate={report.report_date}
    briefingIntro={report.briefing_intro}
    funnelStats={report.funnel_stats}
    onTrigger={handleTrigger}
    triggering={triggering}
  />

  {/* Module 2: Today's Highlight (if top score >= 70) */}
  {highlight && (
    <section>
      <SectionLabel>{t("briefing.todayHighlight")}</SectionLabel>
      <HighlightCard
        opportunity={highlight}
        onStatusUpdate={handleStatusUpdate}
        onViewDetails={() => setSelectedId(highlight.id)}
      />
    </section>
  )}

  {/* Module 3: Worth Your Attention */}
  {worthAttention.length > 0 && (
    <section>
      <SectionLabel count={worthAttentionTotal}>
        {t("briefing.worthAttention")}
      </SectionLabel>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {worthAttentionVisible.map((opp, i) => (
          <EnhancedCard
            key={opp.id}
            opportunity={opp}
            onClick={() => setSelectedId(opp.id)}
            index={i}
          />
        ))}
      </div>
      {worthAttentionRemaining > 0 && (
        <ShowMoreButton count={worthAttentionRemaining} onExpand={...} />
      )}
    </section>
  )}

  {/* Module 4: Quick Scan */}
  {quickScan.length > 0 && (
    <section>
      <SectionLabel count={quickScan.length}>
        {t("briefing.quickScan")}
      </SectionLabel>
      <div className="rounded-2xl border border-border bg-card divide-y divide-border">
        {quickScanVisible.map((opp) => (
          <CompactRow
            key={opp.id}
            opportunity={opp}
            onClick={() => setSelectedId(opp.id)}
          />
        ))}
      </div>
      {quickScanRemaining > 0 && <ShowMoreButton ... />}
    </section>
  )}

  {/* Module 5: Trend Insights */}
  <TrendInsights
    trendNotes={report.trend_notes}
    weeklyComparison={report.weekly_comparison}
  />

  {/* Detail Dialog (unchanged structure, uses redesigned component) */}
  <Dialog ...>
    <OpportunityDetail ... />
  </Dialog>
</div>
```

**Opportunity sorting/splitting logic:**

```typescript
// All opportunities flat, sorted by score descending
const allOpps = [
  ...report.high_priority,
  ...report.notable,
  ...report.low_priority,
].sort((a, b) => (b.overall_score ?? 0) - (a.overall_score ?? 0));

// Module 2: Highlight (top 1, if >= 70)
const highlight = allOpps[0]?.overall_score >= 70 ? allOpps[0] : null;

// Module 3: Worth Your Attention (score >= 50, excluding highlight)
const startIdx = highlight ? 1 : 0;
const worthAttention = allOpps.slice(startIdx).filter(o => o.overall_score >= 50);
const WORTH_PAGE = 6;
const worthAttentionVisible = worthAttention.slice(0, worthVisibleCount);

// Module 4: Quick Scan (the rest)
const quickScan = allOpps.slice(startIdx).filter(o => o.overall_score < 50);
const QUICK_PAGE = 5;
const quickScanVisible = quickScan.slice(0, quickVisibleCount);
```

**Step 2: Handle empty/loading/error states**

Keep existing states but update empty state to use briefing language:

```tsx
{/* No Report State */}
<div className="text-center py-16">
  <p>{t("briefing.emptyDay")}</p>
  <Button onClick={handleTrigger}>{t("dailyReport.runAnalysis")}</Button>
</div>
```

**Step 3: Stagger animation on section load**

Add a `motion` wrapper (or CSS animation) that staggers sections appearing:
- Header: immediate
- Highlight: 100ms delay
- Worth Your Attention: 200ms delay
- Quick Scan: 300ms delay
- Trends: 400ms delay

Use CSS `animation-delay` + `@keyframes fadeInUp` for simplicity (no extra lib needed).

**Step 4: Verify end-to-end**

```bash
cd frontend && npm run dev
```

1. If today has a report: verify all 5 modules render correctly
2. If no report: verify empty state + trigger button works
3. Click "Run Analysis": verify progress shows, then briefing loads

**Step 5: Commit**

```bash
git add frontend/src/pages/DailyReport.tsx
git commit -m "feat: rewrite DailyReport page with briefing layout"
```

---

## Task 13: Frontend — Polish visual design and animations

**Files:**
- Modify: All `frontend/src/components/briefing/*.tsx` files
- Modify: `frontend/src/index.css` (add keyframe animations)

**Goal:** Achieve the premium visual quality specified in the design doc.

**Step 1: Add global CSS animations**

In `frontend/src/index.css`, add:

```css
@keyframes fadeInUp {
  from {
    opacity: 0;
    transform: translateY(12px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@keyframes countUp {
  from { opacity: 0; }
  to { opacity: 1; }
}

.animate-fade-in-up {
  animation: fadeInUp 0.4s ease-out both;
}
```

**Step 2: Review and polish each component**

For each briefing component, verify:
- [ ] Hover states feel responsive (subtle scale + shadow)
- [ ] Score badges use gradients, not flat colors
- [ ] Cards have proper depth (shadow layers)
- [ ] Typography hierarchy is clear (headline > hook > meta)
- [ ] Dark mode looks premium (test with both themes)
- [ ] Responsive at mobile widths (cards go single column)
- [ ] Stagger animations work on page load

**Step 3: Commit**

```bash
git add frontend/src/components/briefing/ frontend/src/index.css
git commit -m "feat: polish briefing visual design and animations"
```

---

## Task 14: Integration verification

**Step 1: Run all backend tests**

```bash
cd backend && python -m pytest -v --tb=short
```

Expected: ALL PASS

**Step 2: Run frontend type check**

```bash
cd frontend && npx tsc --noEmit
```

Expected: No errors

**Step 3: Run frontend build**

```bash
cd frontend && npm run build
```

Expected: Build succeeds

**Step 4: Manual E2E test**

1. Start backend + frontend
2. Trigger a new analysis
3. Verify SSE progress works
4. Verify report loads with new briefing layout
5. Verify highlight card (if score ≥ 70 exists)
6. Verify enhanced cards with signal_hook
7. Verify quick scan compact rows
8. Verify detail panel opens with TL;DR
9. Verify "Interested" / "Skip" actions work
10. Verify trend insights section renders

**Step 5: Final commit**

```bash
git add -A
git commit -m "feat: complete daily briefing experience redesign"
```
