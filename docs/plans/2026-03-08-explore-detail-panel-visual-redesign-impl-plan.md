# Explore Detail Panel Visual Redesign — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Improve the visual layout of `OpportunityPreview` — better spacing, card structure, and data-driven color — without changing any content, data, or functionality.

**Architecture:** Single component rewrite. Same props, same data, same collapsible behavior. Only JSX structure and Tailwind classes change.

**Tech Stack:** React, Tailwind CSS v4, shadcn/ui, lucide-react

**Design reference:** `docs/plans/2026-03-08-explore-detail-panel-visual-redesign.md` and HTML mockup at `/tmp/opportunity-detail-redesign.html`

---

### Task 1: Header — Score Box + Badges + Signal Hook Card

**Files:**
- Modify: `frontend/src/components/explore/OpportunityPreview.tsx:38-79`

**Step 1: Rewrite header section**

Replace lines 42-79 (the HEADER block) with:

```tsx
{/* ===== HEADER ===== */}
<div className="space-y-3.5">
  <div className="flex items-start gap-4">
    {/* Score box — data-driven color */}
    <div className={cn(
      "w-14 h-14 rounded-lg border flex items-center justify-center text-2xl font-bold tabular-nums shrink-0",
      opp.overall_score >= 70
        ? "bg-green-500/12 border-green-500/25 text-green-500"
        : opp.overall_score >= 40
        ? "bg-amber-500/10 border-amber-500/25 text-amber-500"
        : "bg-red-400/10 border-red-400/25 text-red-400"
    )}>
      {opp.overall_score}
    </div>
    <div className="flex-1 min-w-0 space-y-1">
      <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground uppercase tracking-wide">
        <span>{t(`categories.${opp.category}`, { defaultValue: opp.category })}</span>
        {opp.trend_direction && (
          <>
            <span>·</span>
            <span>{opp.trend_direction === "rising" ? "↑ Rising" : opp.trend_direction === "declining" ? "↓ Declining" : "→ Stable"}</span>
          </>
        )}
        {opp.confidence_level && (
          <>
            <span>·</span>
            <span className="capitalize">{opp.confidence_level}</span>
          </>
        )}
      </div>
      <h2 className="text-lg font-semibold text-foreground leading-snug">{opp.title}</h2>
    </div>
  </div>
  <p className="text-sm text-muted-foreground leading-relaxed">{opp.one_liner}</p>
  {opp.signal_hook && (
    <div className="rounded-r-lg bg-card border-l-2 border-border px-3.5 py-2.5">
      <p className="text-xs text-muted-foreground italic leading-relaxed">{opp.signal_hook}</p>
    </div>
  )}
  <div>
    <Button
      size="sm"
      variant={isStarred ? "secondary" : "outline"}
      onClick={() => onStatusChange(opp.id, isStarred ? "new" : "starred")}
      className={cn("gap-1.5", isStarred && "bg-green-500/12 text-green-400 hover:bg-green-500/20 border-green-500/25")}
    >
      <Check className={cn("h-3.5 w-3.5", isStarred && "text-green-400")} />
      {isStarred ? t("explore.detail.starred") : t("explore.detail.star")}
    </Button>
  </div>
</div>
```

**Step 2: Update outer container spacing**

Change line 40 from `<div className="p-6 space-y-5">` to:

```tsx
<div className="p-8 space-y-8">
```

**Step 3: Visual check**

Run: `cd frontend && npm run dev`
Open Explore page, click an opportunity. Verify:
- Score number in colored box (green for ≥70, amber for ≥40, red below)
- Badges appear as inline text above title (not pills)
- Signal hook in a card with left border
- Starred button still works

**Step 4: Commit**

```bash
git add frontend/src/components/explore/OpportunityPreview.tsx
git commit -m "style(explore): redesign header — score box + signal hook card"
```

---

### Task 2: Personal Match Card

**Files:**
- Modify: `frontend/src/components/explore/OpportunityPreview.tsx:81-87`

**Step 1: Restyle personal match**

Replace lines 81-87 with:

```tsx
{/* ===== PERSONAL MATCH ===== */}
{opp.preference_match_reason && (
  <div className="rounded-lg bg-card border border-border p-3.5">
    <div className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground mb-1.5">{t("explore.detail.personalMatch")}</div>
    <p className="text-xs text-muted-foreground leading-relaxed">{opp.preference_match_reason}</p>
  </div>
)}
```

**Step 2: Commit**

```bash
git add frontend/src/components/explore/OpportunityPreview.tsx
git commit -m "style(explore): restyle personal match as neutral card"
```

---

### Task 3: TLDR Quick View → 3x2 Card Grid

**Files:**
- Modify: `frontend/src/components/explore/OpportunityPreview.tsx:89-102`

**Step 1: Replace TLDR key-value list with card grid**

Replace lines 89-102 with:

```tsx
{/* ===== TLDR DASHBOARD ===== */}
{opp.tldr && (
  <div className="grid grid-cols-3 gap-2.5">
    {Object.entries(opp.tldr).filter(([, v]) => v).map(([key, value]) => (
      <div key={key} className="rounded-lg bg-card border border-border p-3.5 space-y-1.5">
        <div className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
          {key}
        </div>
        <p className="text-xs text-muted-foreground leading-relaxed line-clamp-3">{value}</p>
      </div>
    ))}
  </div>
)}
```

Note: `line-clamp-3` is a Tailwind utility. The TLDR typically has 6 keys (pain, action, timing, competition, feasibility, monetization) — this produces a 3x2 grid.

**Step 2: Visual check**

Verify: TLDR renders as 3-column grid of cards. Each card shows uppercase label + description text. If fewer than 6 entries, grid still renders correctly.

**Step 3: Commit**

```bash
git add frontend/src/components/explore/OpportunityPreview.tsx
git commit -m "style(explore): TLDR as 3x2 card grid"
```

---

### Task 4: Score Dimensions — Data-Driven Bar Colors

**Files:**
- Modify: `frontend/src/components/explore/OpportunityPreview.tsx:104-130`

**Step 1: Update score dimensions with data-driven colors on bars AND score text**

Replace the score dimensions block with:

```tsx
{/* ===== SCORE DIMENSIONS ===== */}
<div className="space-y-2">
  {DIMENSION_CONFIG.map(({ key, label, max }) => {
    const score = opp[key as keyof Opportunity] as number
    if (score == null) return null
    const pct = Math.min((score / max) * 100, 100)
    const ratio = score / max
    const barColor = ratio >= 0.7 ? "bg-green-500" : ratio >= 0.4 ? "bg-amber-500" : "bg-red-400"
    const textColor = ratio >= 0.7 ? "text-green-500" : ratio >= 0.4 ? "text-amber-500" : "text-red-400"
    return (
      <div key={key} className="flex items-center gap-2.5">
        <span className="text-xs text-muted-foreground w-20 shrink-0">{label}</span>
        <div className="flex-1 h-1 bg-muted rounded-full overflow-hidden">
          <div className={cn("h-full rounded-full", barColor)} style={{ width: `${pct}%` }} />
        </div>
        <span className={cn("text-[11px] font-medium tabular-nums w-9 text-right", textColor)}>
          {score}/{max}
        </span>
      </div>
    )
  })}
</div>
```

Key changes from current:
- Removed icon before label (cleaner)
- Bar uses Tailwind class instead of inline `backgroundColor` style
- Score text color matches bar color

**Step 2: Remove unused icon imports**

The dimension icons (Zap, TrendingUp, Shield, Target, Clock, DollarSign, User) are still used in Collapsible sections, so keep the imports. But remove `icon` from `DIMENSION_CONFIG`:

```tsx
const DIMENSION_CONFIG = [
  { key: "pain_score", label: "Pain", max: 25 },
  { key: "market_score", label: "Market", max: 15 },
  { key: "competition_score", label: "Competition", max: 10 },
  { key: "feasibility_score", label: "Feasibility", max: 15 },
  { key: "timing_score", label: "Timing", max: 10 },
  { key: "monetization_score", label: "Monetization", max: 10 },
  { key: "preference_match_score", label: "Fit", max: 15 },
] as const
```

**Step 3: Commit**

```bash
git add frontend/src/components/explore/OpportunityPreview.tsx
git commit -m "style(explore): data-driven bar colors for score dimensions"
```

---

### Task 5: Collapsible Section Styling — Header with Bottom Border

**Files:**
- Modify: `frontend/src/components/explore/OpportunityPreview.tsx` (Collapsible sub-component, lines 346-371)

**Step 1: Restyle Collapsible header with section separator**

Replace the `Collapsible` sub-component with:

```tsx
function Collapsible({
  title, icon: Icon, preview, children,
}: {
  title: string
  icon?: React.ComponentType<{ className?: string }>
  preview?: string
  children: React.ReactNode
}) {
  const [open, setOpen] = useState(false)
  return (
    <div>
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-center gap-2.5 pb-2.5 border-b border-border text-left"
      >
        <ChevronRight className={cn("h-3.5 w-3.5 text-muted-foreground transition-transform", open && "rotate-90")} />
        {Icon && <Icon className="h-4 w-4 text-muted-foreground" />}
        <span className="text-sm font-semibold text-foreground">{title}</span>
        {!open && preview && (
          <span className="text-xs text-muted-foreground truncate ml-auto max-w-[50%]">{preview}</span>
        )}
      </button>
      {open && <div className="pt-4 space-y-3">{children}</div>}
    </div>
  )
}
```

Changes:
- Title font: `text-xs font-medium` → `text-sm font-semibold`
- Icon size: `h-3.5 w-3.5` → `h-4 w-4`
- Added `pb-2.5 border-b border-border` for section separator
- Expanded content: `pl-6 pt-1.5 pb-1` → `pt-4 space-y-3` (no left indent, more vertical space)

**Step 2: Commit**

```bash
git add frontend/src/components/explore/OpportunityPreview.tsx
git commit -m "style(explore): collapsible sections with border separator"
```

---

### Task 6: Sub-component Styling — InfoCard, InfoRow, MiniStat, Quote Cards

**Files:**
- Modify: `frontend/src/components/explore/OpportunityPreview.tsx` (sub-components, lines 373-398)

**Step 1: Update InfoCard to use proper card styling**

```tsx
function InfoCard({ label, value, fullWidth }: { label: string; value: string; fullWidth?: boolean }) {
  return (
    <div className={cn("rounded-lg bg-card border border-border p-3.5", fullWidth && "col-span-2")}>
      <div className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground mb-1">{label}</div>
      <div className="text-xs text-foreground leading-relaxed">{value}</div>
    </div>
  )
}
```

**Step 2: Update MiniStat**

```tsx
function MiniStat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="flex-1 rounded-lg bg-card border border-border p-3.5 text-center">
      <div className="text-lg font-bold text-foreground">{value}</div>
      <div className="text-[10px] text-muted-foreground mt-0.5">{label}</div>
    </div>
  )
}
```

Changes: value on top (larger), label below (smaller). Card styling with border.

**Step 3: Update quote card styling in Pain Analysis section**

In the Pain Analysis collapsible content (around line 150-165), update the quote card classes:

From:
```tsx
<div key={i} className="flex gap-2 rounded-md bg-muted/30 p-2">
  <Quote className="h-3 w-3 text-muted-foreground/40 mt-0.5 shrink-0" />
  <div className="min-w-0">
    <p className="text-[11px] text-foreground/80 leading-relaxed italic">{voice.quote}</p>
```

To:
```tsx
<div key={i} className="flex gap-2.5 rounded-lg bg-card border border-border p-3">
  <Quote className="h-4 w-4 text-muted-foreground/50 mt-0.5 shrink-0" />
  <div className="min-w-0">
    <p className="text-xs text-muted-foreground leading-relaxed italic">{voice.quote}</p>
```

**Step 4: Update demand_evidence MiniStat container to flex row**

In Market Analysis collapsible (around line 180-185), change the container:

From: `<div className="flex flex-wrap gap-1.5 mt-1">`
To: `<div className="flex gap-2.5 mt-2">`

**Step 5: Update competitor card styling**

In Competitors collapsible (around line 202-217), replace competitor card markup:

From:
```tsx
<div key={i} className="rounded-md border border-border/50 p-2.5 space-y-1">
  <div className="flex items-center justify-between">
    <span className="text-xs font-medium text-foreground">{comp.name}</span>
```

To:
```tsx
<div key={i} className="rounded-lg bg-card border border-border p-3.5 space-y-1.5">
  <div className="flex items-center justify-between">
    <span className="text-sm font-semibold text-foreground">{comp.name}</span>
```

And update description/gap text classes:
- `text-[11px] text-muted-foreground` → `text-xs text-muted-foreground leading-relaxed`

**Step 6: Commit**

```bash
git add frontend/src/components/explore/OpportunityPreview.tsx
git commit -m "style(explore): update sub-component card styling"
```

---

### Task 7: Action Plan — Numbered Steps

**Files:**
- Modify: `frontend/src/components/explore/OpportunityPreview.tsx:266-280`

**Step 1: Replace InfoCard-based action plan with numbered step cards**

Replace the Action Plan collapsible content (lines 273-279) with:

```tsx
<div className="space-y-2">
  {[
    { key: "first_move", label: t("explore.detail.firstMove"), num: "1" },
    { key: "validation_experiment", label: t("explore.detail.validationExperiment"), num: "2" },
    { key: "bird_in_hand", label: t("explore.detail.birdInHand"), num: "3" },
    { key: "affordable_loss", label: t("explore.detail.affordableLoss"), num: "4" },
  ].filter(({ key }) => opp.action_plan![key as keyof typeof opp.action_plan]).map(({ key, label, num }) => (
    <div key={key} className="flex gap-3.5 rounded-lg bg-card border border-border p-3.5">
      <div className="w-7 h-7 rounded-full bg-muted flex items-center justify-center text-xs font-semibold text-muted-foreground shrink-0">
        {num}
      </div>
      <div className="flex-1 min-w-0">
        <div className="text-xs font-semibold text-foreground mb-1">{label}</div>
        <div className="text-xs text-muted-foreground leading-relaxed">
          {opp.action_plan![key as keyof typeof opp.action_plan]}
        </div>
      </div>
    </div>
  ))}
</div>
```

**Step 2: Commit**

```bash
git add frontend/src/components/explore/OpportunityPreview.tsx
git commit -m "style(explore): action plan with numbered step cards"
```

---

### Task 8: Footer + Verdict Styling

**Files:**
- Modify: `frontend/src/components/explore/OpportunityPreview.tsx:304-334`

**Step 1: Update footer spacing**

Change line 306 from `<div className="pt-2 border-t border-border space-y-2">` to:

```tsx
<div className="pt-4 border-t border-border space-y-2">
```

**Step 2: Update verdict card**

Change line 331 from `<div className="rounded-lg bg-muted/40 p-4">` to:

```tsx
<div className="rounded-lg bg-muted p-4">
```

**Step 3: Remove SectionLabel component**

Delete the `SectionLabel` sub-component (line 342-344) — it is no longer used since TLDR and dimensions no longer use it.

**Step 4: Remove unused `scoreColor` function**

Delete lines 18-22 (the `scoreColor` function) — score coloring is now inline in the header and dimensions.

**Step 5: Verify build**

Run: `cd frontend && npm run build`
Expected: No errors. No unused import warnings.

**Step 6: Commit**

```bash
git add frontend/src/components/explore/OpportunityPreview.tsx
git commit -m "style(explore): footer + verdict + cleanup unused helpers"
```

---

### Task 9: Final Visual Review

**Step 1: Run dev server and full visual check**

Run: `cd frontend && npm run dev`

Check every section of the detail panel:
- [ ] Score box with correct color threshold
- [ ] Badges as inline text
- [ ] Signal hook in card with left border
- [ ] Starred button toggles correctly
- [ ] Personal match as neutral card
- [ ] TLDR as 3x2 grid
- [ ] Score bars with green/amber/red by ratio
- [ ] All collapsible sections open/close correctly
- [ ] Pain analysis: description + tags + quote cards
- [ ] Market: info cards + stat cards
- [ ] Competitors: vertical cards with gap text
- [ ] Feasibility: 2-col info cards + approach text
- [ ] Monetization: info cards + strategy card
- [ ] Action plan: numbered steps
- [ ] Risks: 2-col grid
- [ ] Footer: platform badges + stats
- [ ] Verdict: muted background card

**Step 2: Test with low-score opportunity**

Find or click an opportunity with score < 70 to verify amber/red colors appear correctly.

**Step 3: Final commit if any fixes needed**

```bash
git add frontend/src/components/explore/OpportunityPreview.tsx
git commit -m "style(explore): visual polish after review"
```
