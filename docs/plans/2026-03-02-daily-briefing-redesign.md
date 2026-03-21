# Daily Briefing Experience Redesign

**Date**: 2026-03-02
**Status**: Approved
**Scope**: Frontend DailyReport page + backend Stage 3/4 enhancements

---

## Product Vision

> **Opportunity Radar is your personal startup signal radar.** It continuously scans internet community noise, extracts real market signals with a high-quality analysis engine, and presents the most relevant opportunities based on your background and interests. Gets smarter the more you use it — only 5 minutes a day.

### Core Principles

1. **Signal quality > quantity** — Better to miss 10 than push 1 bad one
2. **Know you > know the market** — Same opportunity means different things to different people
3. **Evidence > opinion** — Every conclusion traceable to sources
4. **Less is more** — Discovery + judgment only, not execution + management

### Product Form: Personal Briefing (not Feed)

Daily Briefing model — finite, curated, narrative structure, clear endpoint. AI acts as "your personal analyst who read everything and wrote you a briefing."

**Why not Feed**: Feed implies infinite scroll, consumption without decision, no endpoint, recency bias. Our users come with a focused intent: "Is there anything worth my attention today?" — a task with a clear finish line.

---

## Page Structure (6 Modules)

### Module 1: Briefing Header

**Replaces**: ReportHeader + Executive Summary

**Content**:
- Date + personal greeting: "3月2日 · 你的机会简报"
- One-line narrative intro: "今天扫描了 5 个来源的 287 条帖子，为你筛选出 3 个值得关注的信号。"
- Funnel stats: `287 帖子 → 18 痛点 → 3 推荐 → 1 亮点`
- "Re-analyze" button (visually de-emphasized, not primary action)

**Backend field**: `briefing_intro` (Stage 4), `funnel_stats` (Stage 4)

### Module 2: Today's Highlight

**New module** — expanded large card for the #1 opportunity.

**Appears when**: Highest-scored opportunity has score ≥ 70. Otherwise, this module is hidden.

**Card content (top to bottom)**:
1. Score badge (large) + Title
2. Hook paragraph — one sentence summarizing WHY this is a signal (condensed from pain_description + demand_evidence)
3. "Recommended for you" callout — `preference_match_reason` (promoted from detail panel bottom to here)
4. Badges row: category, pain_type, trend, platforms
5. Source summary: "Reddit(5) · HN(2) · 7 days"
6. Action buttons: [Interested ✓] [Skip] [View Details →]

**Key**: User should be able to decide whether to pursue WITHOUT opening detail panel.

**Backend field**: `signal_hook` (Stage 3)

### Module 3: Worth Your Attention

**Replaces**: High Priority + Notable tiers

**Content**: Opportunities ranked 2nd-Nth with score ≥ 50 (excluding highlight).

**Card design**: Enhanced card = current card + `signal_hook` line + preference match indicator.

- `signal_hook`: One sentence about why this is a signal ("5 indie devs on Reddit complaining about the same problem")
- Preference match indicator: If `preference_match_score ≥ 7`, show a subtle indicator

**Scaling rules**:
- Default: up to 6 cards (2 columns × 3 rows)
- Overflow: "N more worth your attention" + expand button (+6 each time)
- 1-2 items: single column, don't force 2-column grid

### Module 4: Quick Scan

**Replaces**: Low Priority tier

**Content**: All remaining opportunities (score < 50 + overflow from Module 3).

**Display**: Compact rows — `score | title | category | trend` per line.

**Scaling rules**:
- Default: 5 rows visible
- Expand: show all remaining
- Click row: opens detail panel
- 0 items: module hidden

### Module 5: Trend Insights

**Replaces**: Trend Notes

**Content**:
- Week-over-week comparison: "Compared to last week: devtools pain points up 40%..."
- Personal context: "The API doc tool you were interested in last week appeared again today"
- Category heat bar chart (simple horizontal bars)

**Backend field**: `weekly_comparison` (Stage 4, queries historical report data)

### Module 6: Detail Panel Redesign (Progressive Disclosure)

**Replaces**: OpportunityDetail (current 10-section wall)

**Structure**:
- **First screen (TL;DR)**: Score + title + recommendation reason + 4-point summary (pain/competition/feasibility/monetization, one sentence each) + action buttons
- **Second screen (collapsed)**: Full analysis in accordion sections — pain analysis, market data, competitors, feasibility, monetization, score breakdown. Each section independently expandable.

**Key changes**:
- `preference_match_reason` moved to top (was at very bottom)
- Action buttons on first screen (was at bottom, required scrolling)
- Full analysis default-collapsed (was all visible at once)

**Backend field**: `tldr` (Stage 3, four bullet points)

---

## Visual Design Requirements

### Design Philosophy

The product's core capability is singular (discover opportunities), so the **experience quality IS the differentiator**. Reference: Linear's approach — every interaction polished, every pixel intentional.

### Design Standards

1. **Premium card design**: Not flat colored boxes. Use subtle gradients, glass-morphism effects, layered shadows, and depth through border/background treatments. Cards should feel tactile and alive.

2. **Micro-interactions**: Hover states that feel responsive (subtle scale, shadow lift, border glow). Transition animations between states. Loading → loaded smooth transitions.

3. **Typography hierarchy**: Clear visual weight system. Headlines bold and large. Supporting text lighter. Numbers (scores) should be the most visually prominent element on each card — they're the first thing users look at.

4. **Score visualization**: The score badge should be a visual centerpiece, not just a colored number. Consider gradient fills, ring/arc indicators, or subtle pulse effects for high scores.

5. **Funnel visualization**: The header funnel stats should feel like a story unfolding — progressive reveal or connected flow, not just 4 separate numbers.

6. **Stagger animations**: When cards load, they should appear with a staggered fade-in, not all at once. The highlight card appears first, then the "Worth Your Attention" cards cascade in.

7. **Color system**: Deliberate semantic color usage. Green for high scores, amber for mid, red for low — but implemented with sophistication (gradients, opacity variations), not flat primary colors.

8. **Section transitions**: As user scrolls, sections should feel distinct but connected. Subtle background color shifts or divider treatments between modules.

9. **Empty states**: When modules are hidden (e.g., no highlight), the page should still feel complete, not like something is missing.

10. **Dark mode first**: Design for dark mode as the primary mode, light mode as secondary. Dark backgrounds make the data visualization and color system pop.

---

## Backend Changes Summary

### New Fields (Stage 3 — per opportunity)

| Field | Type | Description |
|-------|------|-------------|
| `signal_hook` | string | One-sentence hook: why this is a signal worth noting |
| `tldr` | object | `{pain, competition, feasibility, monetization}` — one sentence each |

### New Fields (Stage 4 — per report)

| Field | Type | Description |
|-------|------|-------------|
| `briefing_intro` | string | Personalized one-line narrative intro |
| `funnel_stats` | object | `{total_posts, pain_points, recommended, highlight}` |
| `weekly_comparison` | object | Category-level week-over-week changes |

### Prompt Changes

- Stage 3 prompt: Add `signal_hook` and `tldr` to output schema
- Stage 4 prompt: Add `briefing_intro`, replace generic executive_summary; add weekly comparison generation (requires querying previous report data)

---

## Scaling Behavior

| Scenario | High (≥70) | Notable (40-69) | Low (<40) | Page Layout |
|----------|-----------|-----------------|----------|-------------|
| Signal-rich | 10 | 15 | 8 | Header + Highlight(1) + Worth(6+18 expandable) + Quick(8) + Trends |
| Normal | 3 | 8 | 5 | Header + Highlight(1) + Worth(6) + Quick(5+4) + Trends |
| Quiet | 0 | 3 | 2 | Header + Worth(3) + Quick(2) + Trends |
| Empty | 0 | 0 | 0 | Header + "No signals today" + Trends (week summary) |

---

## Out of Scope

- Feed-style infinite scroll (wrong for decision-oriented UX)
- Action management / TODO / project tracking (discovery + judgment only)
- Social features / sharing / collaboration (personal tool)
- Cross-day signal tracking (future iteration, not this redesign)
- Mobile-specific layout (desktop-first, responsive later)

---

## User Journey (5-minute flow)

```
0:00  Open app
0:10  Glance at header — "3 new signals today, 1 highlight"
0:30  Read highlight card — decide: interested or skip
2:00  Scan 2-4 "worth your attention" cards (hook lines help triage)
3:30  Glance at quick scan rows — confirm nothing missed
4:30  Read trend insights — "devtools up 40% this week"
5:00  Close app — feeling: "I know what's happening in the market today"
```

**Key feelings**: Control (not overwhelmed), Personalization (briefing is for ME), Efficiency (clear endpoint), Trust (evidence-backed recommendations).
