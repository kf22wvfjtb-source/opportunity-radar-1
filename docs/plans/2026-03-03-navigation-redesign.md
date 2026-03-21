# Navigation & Feature Redesign

**Date**: 2026-03-03
**Status**: Approved
**Scope**: Sidebar restructure, page additions/removals, interaction model changes, onboarding, notifications

---

## Product Vision (Reaffirmed)

> **Opportunity Radar is your personal startup signal radar.** It continuously scans internet community noise, extracts real market signals with a high-quality analysis engine, and presents the most relevant opportunities based on your background and interests. Gets smarter the more you use it — only 5 minutes a day.

### Core Principles

1. **Signal quality > quantity** — Better to miss 10 than push 1 bad one
2. **Know you > know the market** — Same opportunity means different things to different people
3. **Evidence > opinion** — Every conclusion traceable to sources
4. **Less is more** — Discovery + judgment only, not execution + management

---

## Navigation Changes

### Before → After

| Before | Decision | After |
|--------|----------|-------|
| 今日 (Today) | Keep + Enhance | **今日简报** (Daily Briefing) |
| 历史记录 (History) | Transform | **探索** (Explore) — lightweight topic search |
| 仪表盘 (Dashboard) | **Delete** | Trend data moves to Today's Trend Insights module |
| 我的机会 (My Opportunities) | Transform | **追踪雷达** (Tracking Radar) — signal monitoring |
| 我的报告 (My Reports) | **Delete** | Merged into Today page via date picker |

### New Sidebar Layout

```
┌─────────────────────────┐
│ 🎯 OpportunityRadar     │
│                         │
│ 我的空间                │
│ ───────────────         │
│ 📅 今日简报      /      │
│ 📡 追踪雷达      /tracking │
│ 🔍 探索          /explore  │
│                         │
│ ──── footer ────        │
│ 🔔 通知                 │
│ ⚙️ 设置          /settings │
│ 👤 User Menu            │
└─────────────────────────┘
```

Theme toggle removed from sidebar (available in Settings > Account).

---

## Page Designs

### 1. Daily Briefing (`/`)

The core product page. 5-minute daily reading experience.

#### Modules

| Module | Content |
|--------|---------|
| **Briefing Header** | Date with **date picker** (calendar popup, dots on dates with reports, "back to today" button), greeting, funnel stats, re-analyze button (de-emphasized for returning users, prominent for first-time) |
| **Today's Highlight** | Top opportunity (score ≥ 70), large card with signal_hook, recommendation reason, action buttons |
| **Worth Your Attention** | Score ≥ 50 opportunities, enhanced cards, 6 per page default, "show more" button |
| **Quick Scan** | Score < 50 opportunities, compact rows, 5 visible default |
| **Trend Insights** | **Replaces Radar Tracker**. Weekly comparison, category heat bars, personal context ("The API doc tool you starred last week appeared again today") |
| **Detail Panel** | Progressive disclosure: TL;DR first screen, full analysis in accordion sections |

#### Date Picker (Replaces My Reports Page)

- Calendar icon next to date in Briefing Header
- Click opens date picker popup
- Dates with generated reports show dot indicators
- Dates without reports are grayed out
- "Back to today" button at bottom
- Selecting a date loads that day's full briefing in the same page layout

#### Card Interaction Model

**Two actions only** (replaces interested/building/dismissed three-state):

| Action | UI Feedback | System Response |
|--------|-------------|-----------------|
| **⭐ 值得关注** (Star) | Star icon fills with scale-bounce animation, button changes to "已关注" (amber fill), left amber border line appears (animated top-to-bottom), brief warm glow on card | Saves as "starred", feeds positive signal into personalization, system learns user prefers this category/pain_type/direction |
| **跳过** (Skip) | Button changes to "已跳过 ✓", card fades to 55% opacity over 300ms, padding slightly reduces | Saves as "skipped", mild negative signal for personalization, means "not for me today" not "never show me this" |
| **No action** | Default state | Neutral, no learning signal |

**Three visual states create a reading progress indicator:**
- Gold border + full opacity = starred (decision: interested)
- Default appearance = unread (decision: pending)
- Faded/muted = skipped (decision: not now)

When all cards are starred or skipped, the briefing feels "complete" — clear endpoint.

**Star/Skip are reversible**: clicking again un-stars or un-skips.

---

### 2. Tracking Radar (`/tracking`)

A signal health monitoring page for starred opportunities. Like a portfolio health check — you don't manage projects here, you monitor signal strength.

#### User Mental Model

```
Day 1-3:   "I starred this, let me think about it"      → needs: original analysis
Day 3-14:  "Is this pain point real and persistent?"     → needs: signal freshness, new discussions
Day 14-30: "Should I act or let go?"                     → needs: trend direction, momentum
Day 30+:   "Time to decide or archive"                   → needs: clear status indicator
```

#### Page Layout

**Top Section — Change Alerts** (only if changes exist):

```
⚡ 2 signals need attention
📈 CLI Testing Tool: Signal strengthened +35% this week (8 new discussions)
📉 Log Analysis SaaS: Quiet for 14 days, signal may be fading
```

**Main Section — All Tracked Signals** (sorted by attention-needed):

Each signal card shows:

| Field | Description | Source |
|-------|-------------|--------|
| **Health Status** | 🟢 Active (discussed in last 7 days) / 🟡 Quiet (7-14 days) / 🔴 Fading (14+ days) | Recency of related discussions |
| **Momentum** | ↑ Strengthening / → Stable / ↓ Weakening | Week-over-week discussion volume |
| **Latest Signal** | Most recent related post title + platform + date | Pipeline association |
| **Cumulative Signals** | Total related discussions found since starring | Pipeline association |
| **Tracking Duration** | "Tracking for 12 days" | Star timestamp |

#### Card Expansion — Accordion Pattern

Clicking a signal card reveals three collapsible sections. **Default: all collapsed.** Each section title shows a summary preview (key data visible without expanding).

**Section 1: 原始分析 (Original Analysis)**
- Pain description, scores (overall/pain/market/feasibility), AI verdict
- "View full" expands complete analysis

**Section 2: 信号趋势 (Signal Trends)**
- Week-over-week comparison (e.g., "This week: 8 new discussions, last week: 3, ↑167%")
- List of recent related discussions (title + platform + date + upvotes/points)
- Default shows 3 most recent, "View all N →" expands
- Each discussion links to original source

**Section 3: 信息来源 (Information Sources)**
- First discovered: date + which report
- Appeared in: N reports (persistence indicator)
- Platform distribution: Reddit(12) · HN(3)
- Related categories

**Accordion behavior**: Optionally collapse other sections when opening one (keeps page compact).

#### Technical Implementation (Phased)

**Phase 1 (Immediate — no pipeline changes):**
- Starred items list with original analysis data
- Tracking duration
- Basic display (no dynamic monitoring yet)

**Phase 2 (Requires pipeline modification):**
- Daily pipeline checks new opportunities against starred ones (semantic similarity)
- If similar → create association link
- This enables: "related discussions count", "last seen date", health status, momentum
- Signal strength = related discussions found in last 7 days

**Phase 3 (Future):**
- Competitor change detection
- AI-generated validation suggestions

---

### 3. Explore (`/explore`)

Lightweight topic search tool. **Not a database** — an auxiliary retrieval/browsing tool.

#### Design

- **Default view (no search)**: Shows user's starred items grouped by time ("This week" / "Earlier")
- **Search mode**: Large search box (auto-focused on page load) + results

#### Search Features

| Feature | Description |
|---------|-------------|
| **Semantic search** | Embedding-based similarity search (pgvector), not just keyword matching. "电商" finds "Shopify alternatives", "cross-border payments", etc. |
| **Category quick tags** | Clickable tag pills: DevTools, SaaS, AI, Mobile, API, Infra, etc. (appear during search) |
| **Time range** | Last 7 days / Last 30 days / All |
| **Sort** | Relevance (default when searching), Score (default when browsing), Date |
| **Starred filter** | "Only starred ☐" checkbox |
| **Results** | Compact rows (reuse Quick Scan style). Starred items show ⭐ marker |

#### Why Not a Database (BigIdeasDB comparison)

| | BigIdeasDB | Opportunity Radar |
|--|-----------|-------------------|
| Product form | Database / directory | Personalized briefing / radar |
| User behavior | Active search & browse | Passive receive & judge |
| Update frequency | Batch updates | Daily real-time |
| Personalization | None | Profile-based scoring & ranking |
| Core value | Large data, wide coverage | Precise, time-saving, knows you |

The Explore page is supplementary. The core product experience lives in Daily Briefing + Tracking Radar.

---

## Deleted Pages

### Dashboard (仪表盘) — REMOVED

**Reason**: Vanity metrics (total reports, total opportunities, interested count, etc.) don't help users make decisions. The only valuable data (trends, category distribution) moves to Today's Trend Insights module.

### My Opportunities (我的机会) — REPLACED by Tracking Radar

**Reason**: Three-tab status management (Interested/Building/Dismissed) violates core principle #4 "Discovery + judgment only, not execution + management." Tracking Radar serves the same need (review starred items) with a better value proposition (signal monitoring).

### My Reports (我的报告) — MERGED into Daily Briefing

**Reason**: Overlap with History/Explore page. Viewing past briefings is an occasional need, not a daily one. Date picker in Briefing Header handles this use case without a dedicated page.

---

## New Features

### Onboarding Flow (2-step)

**When**: After registration, before first Daily Briefing.

**Step 1: Who are you**
- Role selection (single): Indie developer / Entrepreneur / Freelancer / Enterprise developer
- Tech stack (multi-select): Web Frontend / Backend / Full-stack / Mobile / AI-ML / DevOps / Data / Design

**Step 2: What do you want**
- Goal selection (single): Find a side project / Find a startup idea / Monetize existing skills / Track industry trends
- Interested areas (free text, optional, max 3): e.g., "e-commerce tools, developer productivity, AI applications"
- [Skip] button available

**System response**: Automatically generates initial UserFacts from selections, feeds into Stage 3 personalization.

**No data source selection**: System uses sensible defaults. Users can adjust later in Settings > Sources.

**After onboarding**: Triggers first analysis → redirects to Daily Briefing page.

### First Analysis "WOW Moment"

Full-screen cinematic analysis progress on the Daily Briefing page:

- **Central radar scan animation**: Data source icons (Reddit, HN, V2EX) sending particle streams into a central processor
- **Stage progress bar**: Clear 4-stage progress with percentage
- **Real-time log stream**: Terminal-style scrolling showing what the system is doing ("Scanning r/webdev: found 12 relevant discussions")
- **Stage transition animations**: Visual changes when moving between stages

Design reference: Manus AI's computer screen visual — make the user feel like "the system is scanning the entire internet for me."

### Notification System (In-App Only for MVP)

**Delivery**: Bell icon in sidebar footer, shows unread count badge.

**Core notification types:**

| Type | Trigger | Priority |
|------|---------|----------|
| 🔥 High-score signal | Analysis complete + opportunity score ≥ 85 | Medium |
| 📈 Tracked signal change | Starred opportunity's weekly discussion volume changes significantly | Medium |
| ⚠️ New competitor | System detects new competing solution for a tracked signal | Medium |
| 🔗 Signal convergence | Multiple tracked signals point to same direction | Low |

Clicking a notification navigates to the relevant content (Daily Briefing or Tracking Radar).

---

## Settings Changes

| Tab | Status | Change |
|-----|--------|--------|
| Account | Keep | Add theme toggle (moved from sidebar) |
| Sources | Keep | No changes |
| Personalization | Keep | Add Radar Tracker visualization (moved from Daily Briefing — shows how facts affect scoring) |
| Schedule | Keep | No changes |
| ~~Status~~ | **Remove** | Was a mini-dashboard with vanity metrics |

---

## Summary of Decisions

1. **5 sidebar entries → 3** (今日简报, 追踪雷达, 探索)
2. **Card interaction**: ⭐ Star + Skip replaces three-state management
3. **Radar Tracker** moves from Daily Briefing to Settings > Personalization
4. **Trend Insights** restores as Module 5 in Daily Briefing (weekly trends, not personalization transparency)
5. **Date picker** in Briefing Header replaces My Reports page
6. **Tracking Radar**: Signal health monitoring for starred items (accordion detail view)
7. **Explore**: Lightweight semantic search + starred items default view
8. **Onboarding**: 2-step profile setup → first analysis with cinematic progress
9. **Notifications**: In-app only, 4 core types tied to briefing and tracking
10. **Theme toggle** moves from sidebar to Settings
