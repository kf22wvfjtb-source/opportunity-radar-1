# Explore Detail Panel — Visual Redesign

**Date:** 2026-03-08
**Status:** Approved
**Scope:** Pure UI/visual — no content, data, or functionality changes

## Problem

The current `OpportunityPreview` component is too text-heavy with flat visual hierarchy. All content looks the same weight, making rapid Go/No-Go scanning difficult.

## Design Direction

Keep the existing progressive disclosure (collapsible sections) information architecture. Only change layout, spacing, card structure, and color usage.

## Changes

### 1. Header
- Score number in a colored box (green/amber/red by score threshold)
- Category/trend/confidence as small badge pills below title
- Signal hook in a card with subtle left border (not inline italic text)

### 2. Personal Match
- Wrapped in a card (`bg-card` + `border`) with uppercase label
- No color accent — neutral card

### 3. TLDR Quick View → 3x2 Card Grid
- Each TLDR key (PAIN, ACTION, TIMING, COMPETITION, FEASIBILITY, MONETIZATION) becomes a separate card
- Card structure: emoji + label header → bold value keyword → description text (2-line clamp)
- Background: `bg-card`, border: `border`
- No colored backgrounds or borders on individual cards

### 4. Score Dimensions
- Keep horizontal progress bars
- Bar fill color is data-driven: green (ratio ≥ 0.7), amber (≥ 0.4), red (< 0.4)
- Score text color matches bar color
- No emoji icons before labels

### 5. Collapsible Sections (expanded state)
- Section header: emoji icon + title + bottom border separator
- All content blocks use `bg-card` cards instead of inline text where structured data exists
- Specific layouts per section:
  - **Pain Analysis:** paragraph + tag pills + quote cards (quote icon + italic text + source link)
  - **Market Analysis:** 2-col info cards (target user, market size) + paragraph + 3-col stat cards (posts, upvotes, comments)
  - **Competitors:** overview paragraph + vertical competitor cards (name+link → description → gap label → gap text)
  - **Feasibility:** 2-col info cards (complexity, effort) + approach paragraph + bulleted list
  - **Monetization:** 2x2 info cards (model, WTP, pricing ref, revenue) + strategy card
  - **Action Plan:** numbered step cards (circle number + title + description)
  - **Risks & Barriers:** 2-col grid, each column has group title + risk item cards

### 6. Footer
- Platform badges + stats line (unchanged structure, just consistent spacing)

### 7. Verdict
- Card with `bg-muted` background

## Color Rules

| Element | Color |
|---------|-------|
| Score box | green-dim/amber-dim/red-dim background + matching text (data-driven) |
| Progress bars + score text | green/amber/red by ratio threshold |
| Starred button | green-dim bg + green text + green-border |
| Links | fg-tertiary with underline |
| Everything else | fg / fg-secondary / fg-tertiary / card / muted / border |

**Principle:** Color only appears where it encodes data meaning (scores, status). All structural elements are neutral gray.

## Spacing

- Panel inner padding: 32px
- Section gap: 32px
- Within-section gap: 16px
- Card padding: 14px
- Card gap (grids): 10px

## Reference

HTML mockup: `/tmp/opportunity-detail-redesign.html`
Component: `frontend/src/components/explore/OpportunityPreview.tsx`

## Non-Changes

- No content text modifications (length, wording, font size)
- No new data fields or API changes
- No changes to collapsible open/close behavior
- No changes to the left-side list or Explore page layout
- No changes to interaction tracking or status transitions
