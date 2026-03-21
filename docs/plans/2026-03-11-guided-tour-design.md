# Guided Tour Design

## Overview

Add a progressive overlay tour system to guide new users through the product's key features. Three independent tours trigger on first visit to each page, using a frosted-glass tooltip style that matches the product's dark monochromatic aesthetic.

## Design Decisions

- **Overlay Tour (not inline hints)**: Users already face high information density on the Daily Report page. Inline hints would add more noise. The overlay dims everything except the focused area, reducing cognitive load.
- **Frosted glass tooltip**: `backdrop-filter: blur` + semi-transparent white background. Matches the product's dark aesthetic without introducing new colors (no blue/colored accents).
- **Progressive (not all-at-once)**: Each page's tour triggers independently on first visit. Users learn in context when they need it.
- **No residual hints**: Tour completes cleanly — page returns to normal state. No persistent badges or labels.
- **Pure frontend**: localStorage flags, no backend changes needed.
- **`data-tour` attributes for targeting**: Each target element gets a `data-tour="step-id"` attribute instead of fragile CSS selectors. Self-documenting and refactor-safe.

## Tour Steps

> Note: Chinese text below is for illustration. Implementation uses i18n keys (`guidedTour.dailyReport.*`, etc.) with translations in both `en.ts` and `zh.ts`.

### Daily Report — 5 steps

| Step | data-tour attribute | Title | Content | Placement |
|------|-------------------|-------|---------|-----------|
| 1 | `daily-briefing-header` | 📊 你的每日简报 | 我们每天从海量论坛、技术社区、科技媒体和开源平台中收集信息，用 AI 帮你筛选出最有价值的创业和产品机会。这里是今天的精选结果。 | bottom |
| 2 | `daily-highlight-card` | 🔥 今天最值得关注的 | 这是今天评分最高的机会。右边的数字是综合得分，分数越高越值得关注。 | bottom |
| 3 | `daily-action-buttons` | 🎯 告诉我们你的想法 | 觉得不错就点"感兴趣"，不合适就"跳过"。用得越多，推荐就越懂你。 | bottom |
| 4 | `daily-opportunity-list` | 📋 往下还有更多 | 所有机会按得分排列。点击任意一个可以看到完整分析。 | top |
| 5 | `sidebar-nav-links` | 🧭 还有这些功能 | **我的机会** — 收藏和追踪感兴趣的机会。**探索** — 搜索所有历史机会。 | right |

**Required `data-tour` attributes to add:**
- `BriefingHeader.tsx` — root wrapper div: `data-tour="daily-briefing-header"`
- `HighlightCard.tsx` — root card div: `data-tour="daily-highlight-card"`
- `HighlightCard.tsx` — action buttons container: `data-tour="daily-action-buttons"`
- `DailyReport.tsx` — Worth Your Attention section wrapper: `data-tour="daily-opportunity-list"`
- `app-sidebar.tsx` — "My Space" nav group (我的机会 + 探索 links): `data-tour="sidebar-nav-links"`

### My Opportunities — 2 steps

| Step | data-tour attribute | Title | Content | Placement |
|------|-------------------|-------|---------|-----------|
| 1 | `my-opps-list` | 📡 你收藏的机会都在这 | 在简报里点"感兴趣"的都会出现在这里。点进去可以看到详细分析。 | bottom |
| 2 | `my-opps-first-card` | 🔬 点击查看完整分析 | 每个机会都有详细报告：谁在吐槽、市场多大、有哪些竞品、怎么入手。 | bottom |

> Step 2 targets the first card in the list (not a detail pane — the detail view is a separate page at `/my-opportunities/:id`). If the list is empty, step 2 is skipped.

**Required `data-tour` attributes to add:**
- `MyOpportunities.tsx` — opportunity list container: `data-tour="my-opps-list"`
- `MyOpportunities.tsx` — first opportunity card: `data-tour="my-opps-first-card"`

### Explore — 2 steps

| Step | data-tour attribute | Title | Content | Placement |
|------|-------------------|-------|---------|-----------|
| 1 | `explore-search` | 🔍 自由搜索 | 这里可以搜索所有历史机会，按分类和评分筛选，找到每日简报之外你感兴趣的方向。 | bottom |
| 2 | `explore-results` | 💡 看到喜欢的？ | 点击查看详情，标记"感兴趣"就会加入你的追踪列表。 | top |

**Required `data-tour` attributes to add:**
- `Explore.tsx` — search bar + filters area: `data-tour="explore-search"`
- `Explore.tsx` — result list container: `data-tour="explore-results"`

## Component Design

### GuidedTour component

```typescript
interface TourStep {
  target: string          // data-tour attribute value (queried as [data-tour="..."])
  title: string           // i18n key
  content: string         // i18n key
  placement: 'top' | 'bottom' | 'left' | 'right'
}

interface GuidedTourProps {
  tourId: string          // localStorage key: tour_completed_{tourId}
  steps: TourStep[]
  onComplete?: () => void
}
```

### useTourState hook

Extract tour state logic into a reusable hook:

```typescript
function useTourState(tourId: string): {
  isCompleted: boolean
  isActive: boolean
  currentStep: number
  start: () => void
  next: () => void
  skip: () => void
  complete: () => void
  reset: () => void       // for "replay tour" feature
}
```

This allows other components to query tour state (e.g., suppress the existing guidance banner during an active tour).

### Implementation details

- **Overlay**: `position: fixed; inset: 0` with `z-index: 100` (above sidebar Sheet z-50, dialogs z-50, dropdowns z-50)
- **Highlight cutout**: Calculate target element rect via `getBoundingClientRect()`. Use `box-shadow: 0 0 0 9999px rgba(0,0,0,0.65)` on a positioned div matching the target's rect to create the cutout effect
- **Auto-scroll**: Before showing each step, call `targetElement.scrollIntoView({ behavior: 'smooth', block: 'center' })` on the correct scroll container. The main content scrolls within `main.flex-1.overflow-auto` in AppLayout, not the window — attach scroll listener to this container
- **Tooltip**: Absolutely positioned relative to target element + placement. Frosted glass style (see Visual Style section)
- **Arrow**: Rotated square div with matching background and border
- **Step progression**: Internal state via `useTourState` hook. "Skip" and final step button both trigger completion
- **Completion**: Set `localStorage.setItem('tour_completed_{tourId}', 'true')` and unmount
- **Reposition**: Recalculate positions on resize via ResizeObserver, and on scroll of the main content container
- **Missing target**: If a target element doesn't exist (e.g., empty list), skip that step automatically
- **Transition**: 200ms opacity + translateY fade transition between steps to prevent jarring jumps
- **Keyboard**: Escape key dismisses tour. `role="dialog"` and `aria-modal="true"` on overlay. Focus trapped within tooltip

### File structure

```
frontend/src/components/guided-tour/
  GuidedTour.tsx        — Main component (overlay + highlight + tooltip + step logic)
  useTourState.ts       — Tour state hook (localStorage, step tracking, completion)
  tour-configs.ts       — Step configurations for all 3 pages
```

### Integration points

- `pages/DailyReport.tsx` — Add `<GuidedTour tourId="daily-report" steps={dailyReportSteps} />`
- `pages/MyOpportunities.tsx` — Add `<GuidedTour tourId="my-opportunities" steps={myOpportunitiesSteps} />`
- `pages/Explore.tsx` — Add `<GuidedTour tourId="explore" steps={exploreSteps} />`
- `components/settings/` — Add "Replay guided tour" button that calls `reset()` on each tour's localStorage key

### i18n

All tour step text goes through i18n (`useTranslation` hook). Keys structure:

```
guidedTour:
  dailyReport:
    step1Title / step1Content
    step2Title / step2Content
    ...
  myOpportunities:
    step1Title / step1Content
    ...
  explore:
    step1Title / step1Content
    ...
  skip: "跳过" / "Skip"
  next: "下一步" / "Next"
  finish: "知道了 ✨" / "Got it ✨"
  stepCounter: "{{current}} / {{total}}"
```

## Visual Style

```css
/* Overlay */
position: fixed;
inset: 0;
z-index: 100;

/* Highlight frame */
border: 1.5px solid rgba(255, 255, 255, 0.2);
border-radius: 12px;
box-shadow: 0 0 0 3px rgba(255, 255, 255, 0.05);

/* Tooltip */
background: rgba(255, 255, 255, 0.07);
backdrop-filter: blur(20px);
border: 1px solid rgba(255, 255, 255, 0.12);
border-radius: 12px;
padding: 14px 18px;
max-width: min(300px, calc(100vw - 32px));  /* responsive on mobile */
box-shadow: 0 8px 24px rgba(0, 0, 0, 0.4);

/* Step transition */
transition: opacity 200ms, transform 200ms;

/* Button */
background: rgba(255, 255, 255, 0.12);
color: #fff;
border: 1px solid rgba(255, 255, 255, 0.15);
border-radius: 7px;
padding: 5px 14px;

/* Step counter */
color: #888;
font-size: 11px;

/* Skip link */
color: #888;
font-size: 12px;
```

## Edge Cases

- **No report yet**: If DailyReport shows empty state (no report), don't trigger the tour. Wait until there's actual content to highlight.
- **ReportReadyPopup conflict**: The `ReportReadyPopup` fires on login when a new report is available — same timing as the tour. Delay tour start until `ReportReadyPopup` is dismissed. Check for open dialogs before starting.
- **Mobile sidebar (Step 5)**: Use `useIsMobile()` hook. On mobile, skip the sidebar step (step 5) since the sidebar is a Sheet overlay.
- **Mobile tooltip width**: `max-width: min(300px, calc(100vw - 32px))` ensures tooltip fits narrow screens.
- **My Opportunities empty**: If list is empty, step 1 still works (highlight empty state area) with adjusted content: "标记感兴趣的机会后会出现在这里". Step 2 (first card) is skipped.
- **Explore loading**: If result list is still loading when step 2 would trigger, wait for loading to complete (observe target element appearance) before showing step.
- **Existing guidance banner**: Suppress the DailyReport first-time guidance banner (`factCount <= 2` banner) while the tour is active to avoid redundant messaging.
- **Tours are independent**: Visiting Explore doesn't require completing the My Opportunities tour first.
- **Replay**: Settings page includes a "Replay guided tour" option that clears all `tour_completed_*` localStorage keys.
