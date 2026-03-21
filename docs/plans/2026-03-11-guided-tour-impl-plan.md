# Guided Tour Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a progressive overlay tour system that guides new users through Daily Report (5 steps), My Opportunities (2 steps), and Explore (2 steps) with frosted-glass tooltips.

**Architecture:** A reusable `GuidedTour` component reads step configs (target `data-tour` attributes, i18n keys, placement). A `useTourState` hook manages localStorage completion flags and step progression. Each page mounts its own `<GuidedTour>` instance that triggers on first visit.

**Tech Stack:** React 19, TypeScript, Tailwind CSS v4, i18next, localStorage

**Design doc:** `docs/plans/2026-03-11-guided-tour-design.md`

---

## File Structure

```
frontend/src/components/guided-tour/
  GuidedTour.tsx        — Overlay + highlight cutout + tooltip + step transitions
  useTourState.ts       — Hook: localStorage check, step tracking, completion
  tour-configs.ts       — Step definitions for all 3 pages (data-tour targets, i18n keys)
```

**Files to modify:**
- `frontend/src/components/briefing/BriefingHeader.tsx` — add `data-tour` on root div
- `frontend/src/components/briefing/HighlightCard.tsx` — add `data-tour` on root + action buttons
- `frontend/src/pages/DailyReport.tsx` — add `data-tour` on sections, mount GuidedTour, suppress guidance banner during tour
- `frontend/src/components/app-sidebar.tsx` — add `data-tour` on nav links group
- `frontend/src/pages/MyOpportunities.tsx` — add `data-tour` on list + first card, mount GuidedTour
- `frontend/src/pages/Explore.tsx` — add `data-tour` on search + results, mount GuidedTour
- `frontend/src/i18n/en.ts` — add guidedTour keys
- `frontend/src/i18n/zh.ts` — add guidedTour keys

---

## Chunk 1: Core Tour Infrastructure

### Task 1: Create `useTourState` hook

**Files:**
- Create: `frontend/src/components/guided-tour/useTourState.ts`

- [ ] **Step 1: Create the hook**

```typescript
// frontend/src/components/guided-tour/useTourState.ts
import { useState, useCallback } from "react";

const STORAGE_PREFIX = "tour_completed_";

export function useTourState(tourId: string) {
  const [isActive, setIsActive] = useState(() => {
    return !localStorage.getItem(STORAGE_PREFIX + tourId);
  });
  const [currentStep, setCurrentStep] = useState(0);

  const complete = useCallback(() => {
    localStorage.setItem(STORAGE_PREFIX + tourId, "true");
    setIsActive(false);
  }, [tourId]);

  const goTo = useCallback((step: number) => {
    setCurrentStep(step);
  }, []);

  const skip = useCallback(() => {
    complete();
  }, [complete]);

  const reset = useCallback(() => {
    localStorage.removeItem(STORAGE_PREFIX + tourId);
    setCurrentStep(0);
    setIsActive(true);
  }, [tourId]);

  return { isActive, currentStep, goTo, skip, complete, reset };
}

export function resetAllTours() {
  const keys = Object.keys(localStorage).filter((k) =>
    k.startsWith(STORAGE_PREFIX),
  );
  keys.forEach((k) => localStorage.removeItem(k));
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/components/guided-tour/useTourState.ts
git commit -m "feat(tour): add useTourState hook with localStorage tracking"
```

### Task 2: Create `GuidedTour` component

**Files:**
- Create: `frontend/src/components/guided-tour/GuidedTour.tsx`

- [ ] **Step 1: Create the component**

```tsx
// frontend/src/components/guided-tour/GuidedTour.tsx
import { useEffect, useState, useCallback, useRef } from "react";
import { useTranslation } from "react-i18next";
import { useTourState } from "./useTourState";

export interface TourStep {
  /** Value of data-tour attribute on the target element */
  target: string;
  /** i18n key for the title */
  titleKey: string;
  /** i18n key for the content */
  contentKey: string;
  placement: "top" | "bottom" | "left" | "right";
}

interface GuidedTourProps {
  tourId: string;
  steps: TourStep[];
  /** Delay start until this is true (e.g., wait for data to load) */
  enabled?: boolean;
  onComplete?: () => void;
}

interface Rect {
  top: number;
  left: number;
  width: number;
  height: number;
}

const PADDING = 8;
const TOOLTIP_GAP = 12;

function getTargetRect(target: string): Rect | null {
  const el = document.querySelector(`[data-tour="${target}"]`);
  if (!el) return null;
  const r = el.getBoundingClientRect();
  return {
    top: r.top - PADDING,
    left: r.left - PADDING,
    width: r.width + PADDING * 2,
    height: r.height + PADDING * 2,
  };
}

function scrollTargetIntoView(target: string) {
  const el = document.querySelector(`[data-tour="${target}"]`);
  if (!el) return;
  el.scrollIntoView({ behavior: "smooth", block: "center" });
}

/** Find the next step index (from `from`, inclusive) whose target element exists in the DOM */
function findNextValidStep(steps: TourStep[], from: number): number {
  for (let i = from; i < steps.length; i++) {
    if (document.querySelector(`[data-tour="${steps[i].target}"]`)) return i;
  }
  return -1;
}

export default function GuidedTour({
  tourId,
  steps,
  enabled = true,
  onComplete,
}: GuidedTourProps) {
  const { t } = useTranslation();
  const { isActive, currentStep, goTo, skip, complete } = useTourState(tourId);
  const [targetRect, setTargetRect] = useState<Rect | null>(null);
  const [transitioning, setTransitioning] = useState(false);
  const tooltipRef = useRef<HTMLDivElement>(null);

  // On mount and when currentStep changes, jump to the next valid step
  useEffect(() => {
    if (!isActive || !enabled) return;
    const valid = findNextValidStep(steps, currentStep);
    if (valid === -1) {
      complete();
      onComplete?.();
    } else if (valid !== currentStep) {
      goTo(valid);
    }
  }, [currentStep, isActive, enabled, steps, goTo, complete, onComplete]);

  // Scroll target into view and calculate rect
  useEffect(() => {
    if (!isActive || !enabled) return;
    const step = steps[currentStep];
    if (!step || !document.querySelector(`[data-tour="${step.target}"]`)) return;

    scrollTargetIntoView(step.target);

    // Wait for scroll to settle
    const timer = setTimeout(() => {
      setTargetRect(getTargetRect(step.target));
    }, 350);

    return () => clearTimeout(timer);
  }, [currentStep, isActive, enabled, steps]);

  // Reposition on resize and scroll
  useEffect(() => {
    if (!isActive || !enabled) return;
    const recalc = () => {
      const step = steps[currentStep];
      if (step) setTargetRect(getTargetRect(step.target));
    };
    window.addEventListener("resize", recalc);
    // Also listen for scroll on the main content container
    const mainEl = document.querySelector("main.overflow-auto, main[class*='overflow-auto']");
    mainEl?.addEventListener("scroll", recalc);
    return () => {
      window.removeEventListener("resize", recalc);
      mainEl?.removeEventListener("scroll", recalc);
    };
  }, [currentStep, isActive, enabled, steps]);

  // Keyboard: Escape to skip (with stopPropagation to prevent conflicts)
  useEffect(() => {
    if (!isActive || !enabled) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        e.preventDefault();
        skip();
        onComplete?.();
      }
    };
    // Use capture phase to intercept before other handlers
    window.addEventListener("keydown", handleKey, true);
    return () => window.removeEventListener("keydown", handleKey, true);
  }, [isActive, enabled, skip, onComplete]);

  // Focus tooltip on step change
  useEffect(() => {
    if (!isActive || !enabled || !tooltipRef.current) return;
    tooltipRef.current.focus();
  }, [isActive, enabled, currentStep, targetRect]);

  if (!isActive || !enabled || !targetRect) return null;

  const step = steps[currentStep];
  if (!step) return null;
  const isLast = findNextValidStep(steps, currentStep + 1) === -1;
  const totalValid = steps.filter(
    (s) => !!document.querySelector(`[data-tour="${s.target}"]`),
  ).length;
  const currentValid =
    steps
      .slice(0, currentStep + 1)
      .filter(
        (s) => !!document.querySelector(`[data-tour="${s.target}"]`),
      ).length;

  const handleNext = () => {
    if (isLast) {
      complete();
      onComplete?.();
      return;
    }
    setTransitioning(true);
    const nextValid = findNextValidStep(steps, currentStep + 1);
    setTimeout(() => {
      if (nextValid !== -1) goTo(nextValid);
      setTransitioning(false);
    }, 200);
  };

  // Calculate tooltip position based on placement
  const tooltipStyle: React.CSSProperties = {};
  const arrowStyle: React.CSSProperties = {};

  switch (step.placement) {
    case "bottom":
      tooltipStyle.top = targetRect.top + targetRect.height + TOOLTIP_GAP;
      tooltipStyle.left = targetRect.left + targetRect.width / 2;
      tooltipStyle.transform = "translateX(-50%)";
      arrowStyle.top = -7;
      arrowStyle.left = "50%";
      arrowStyle.marginLeft = -6;
      arrowStyle.borderLeft = "1px solid rgba(255,255,255,0.12)";
      arrowStyle.borderTop = "1px solid rgba(255,255,255,0.12)";
      break;
    case "top":
      tooltipStyle.bottom =
        window.innerHeight - targetRect.top + TOOLTIP_GAP;
      tooltipStyle.left = targetRect.left + targetRect.width / 2;
      tooltipStyle.transform = "translateX(-50%)";
      arrowStyle.bottom = -7;
      arrowStyle.left = "50%";
      arrowStyle.marginLeft = -6;
      arrowStyle.borderRight = "1px solid rgba(255,255,255,0.12)";
      arrowStyle.borderBottom = "1px solid rgba(255,255,255,0.12)";
      break;
    case "right":
      tooltipStyle.top =
        targetRect.top + targetRect.height / 2;
      tooltipStyle.left = targetRect.left + targetRect.width + TOOLTIP_GAP;
      tooltipStyle.transform = "translateY(-50%)";
      arrowStyle.top = "50%";
      arrowStyle.left = -7;
      arrowStyle.marginTop = -6;
      arrowStyle.borderLeft = "1px solid rgba(255,255,255,0.12)";
      arrowStyle.borderBottom = "1px solid rgba(255,255,255,0.12)";
      break;
    case "left":
      tooltipStyle.top =
        targetRect.top + targetRect.height / 2;
      tooltipStyle.right =
        window.innerWidth - targetRect.left + TOOLTIP_GAP;
      tooltipStyle.transform = "translateY(-50%)";
      arrowStyle.top = "50%";
      arrowStyle.right = -7;
      arrowStyle.marginTop = -6;
      arrowStyle.borderRight = "1px solid rgba(255,255,255,0.12)";
      arrowStyle.borderTop = "1px solid rgba(255,255,255,0.12)";
      break;
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={t(step.titleKey)}
      style={{ position: "fixed", inset: 0, zIndex: 100 }}
    >
      {/* Overlay with cutout */}
      <div
        style={{
          position: "absolute",
          top: targetRect.top,
          left: targetRect.left,
          width: targetRect.width,
          height: targetRect.height,
          borderRadius: 12,
          boxShadow: "0 0 0 9999px rgba(0,0,0,0.65)",
          border: "1.5px solid rgba(255,255,255,0.2)",
          zIndex: 101,
          pointerEvents: "none",
        }}
      />

      {/* Click blocker (prevents interaction outside tooltip) */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          zIndex: 100,
        }}
        onClick={(e) => e.stopPropagation()}
      />

      {/* Tooltip */}
      <div
        ref={tooltipRef}
        tabIndex={-1}
        style={{
          position: "fixed",
          ...tooltipStyle,
          zIndex: 102,
          background: "rgba(255,255,255,0.07)",
          backdropFilter: "blur(20px)",
          WebkitBackdropFilter: "blur(20px)",
          border: "1px solid rgba(255,255,255,0.12)",
          borderRadius: 12,
          padding: "14px 18px",
          maxWidth: "min(300px, calc(100vw - 32px))",
          boxShadow: "0 8px 24px rgba(0,0,0,0.4)",
          outline: "none",
          opacity: transitioning ? 0 : 1,
          transform: `${tooltipStyle.transform || ""} translateY(${transitioning ? "8px" : "0px"})`.trim(),
          transition: "opacity 200ms, transform 200ms",
        }}
      >
        {/* Arrow */}
        <div
          style={{
            position: "absolute",
            width: 12,
            height: 12,
            background: "rgba(255,255,255,0.07)",
            backdropFilter: "blur(20px)",
            WebkitBackdropFilter: "blur(20px)",
            transform: "rotate(45deg)",
            ...arrowStyle,
          }}
        />

        {/* Title */}
        <div
          style={{
            color: "#fff",
            fontSize: 13,
            fontWeight: 600,
            marginBottom: 6,
          }}
        >
          {t(step.titleKey)}
        </div>

        {/* Content */}
        <div
          style={{
            color: "#ccc",
            fontSize: 12,
            lineHeight: 1.7,
          }}
          dangerouslySetInnerHTML={{ __html: t(step.contentKey) }}
        />

        {/* Footer: step counter + buttons */}
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginTop: 12,
          }}
        >
          <span style={{ color: "#888", fontSize: 11 }}>
            {t("guidedTour.stepCounter", {
              current: currentValid,
              total: totalValid,
            })}
          </span>

          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            {!isLast && (
              <button
                onClick={() => {
                  skip();
                  onComplete?.();
                }}
                style={{
                  color: "#888",
                  fontSize: 12,
                  background: "none",
                  border: "none",
                  cursor: "pointer",
                  padding: 0,
                }}
              >
                {t("guidedTour.skip")}
              </button>
            )}
            <button
              onClick={handleNext}
              style={{
                background: "rgba(255,255,255,0.12)",
                color: "#fff",
                fontSize: 12,
                padding: "5px 14px",
                borderRadius: 7,
                border: "1px solid rgba(255,255,255,0.15)",
                cursor: "pointer",
              }}
            >
              {isLast ? t("guidedTour.finish") : t("guidedTour.next")}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/components/guided-tour/GuidedTour.tsx
git commit -m "feat(tour): add GuidedTour overlay component with frosted-glass tooltip"
```

### Task 3: Create tour step configurations

**Files:**
- Create: `frontend/src/components/guided-tour/tour-configs.ts`

- [ ] **Step 1: Create configs**

```typescript
// frontend/src/components/guided-tour/tour-configs.ts
import type { TourStep } from "./GuidedTour";

export const dailyReportSteps: TourStep[] = [
  {
    target: "daily-briefing-header",
    titleKey: "guidedTour.dailyReport.step1Title",
    contentKey: "guidedTour.dailyReport.step1Content",
    placement: "bottom",
  },
  {
    target: "daily-highlight-card",
    titleKey: "guidedTour.dailyReport.step2Title",
    contentKey: "guidedTour.dailyReport.step2Content",
    placement: "bottom",
  },
  {
    target: "daily-action-buttons",
    titleKey: "guidedTour.dailyReport.step3Title",
    contentKey: "guidedTour.dailyReport.step3Content",
    placement: "bottom",
  },
  {
    target: "daily-opportunity-list",
    titleKey: "guidedTour.dailyReport.step4Title",
    contentKey: "guidedTour.dailyReport.step4Content",
    placement: "top",
  },
  {
    target: "sidebar-nav-links",
    titleKey: "guidedTour.dailyReport.step5Title",
    contentKey: "guidedTour.dailyReport.step5Content",
    placement: "right",
  },
];

export const myOpportunitiesSteps: TourStep[] = [
  {
    target: "my-opps-list",
    titleKey: "guidedTour.myOpportunities.step1Title",
    contentKey: "guidedTour.myOpportunities.step1Content",
    placement: "bottom",
  },
  {
    target: "my-opps-first-card",
    titleKey: "guidedTour.myOpportunities.step2Title",
    contentKey: "guidedTour.myOpportunities.step2Content",
    placement: "bottom",
  },
];

export const exploreSteps: TourStep[] = [
  {
    target: "explore-search",
    titleKey: "guidedTour.explore.step1Title",
    contentKey: "guidedTour.explore.step1Content",
    placement: "bottom",
  },
  {
    target: "explore-results",
    titleKey: "guidedTour.explore.step2Title",
    contentKey: "guidedTour.explore.step2Content",
    placement: "top",
  },
];
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/components/guided-tour/tour-configs.ts
git commit -m "feat(tour): add tour step configurations for 3 pages"
```

### Task 4: Add i18n translations

**Files:**
- Modify: `frontend/src/i18n/en.ts` (before closing `},` around line 1145)
- Modify: `frontend/src/i18n/zh.ts` (before closing `},` around line 1110)

- [ ] **Step 1: Add English translations**

In `frontend/src/i18n/en.ts`, add the `guidedTour` block before the final closing `},`:

```typescript
  // Guided Tour
  guidedTour: {
    skip: "Skip",
    next: "Next",
    finish: "Got it ✨",
    stepCounter: "{{current}} / {{total}}",
    dailyReport: {
      step1Title: "📊 Your Daily Briefing",
      step1Content: "Every day we collect information from forums, tech communities, media, and open-source platforms, then use AI to surface the most valuable product and startup opportunities. Here are today's top picks.",
      step2Title: "🔥 Today's Top Opportunity",
      step2Content: "This is today's highest-scoring opportunity. The number on the right is the overall score — the higher, the more worth your attention.",
      step3Title: "🎯 Tell Us What You Think",
      step3Content: "Like it? Tap \"Interested\". Not for you? Tap \"Skip\". The more you interact, the better our recommendations get.",
      step4Title: "📋 More Below",
      step4Content: "All opportunities are ranked by score. Click any one to see the full analysis.",
      step5Title: "🧭 More Features",
      step5Content: "<b>My Opportunities</b> — save and track the ones you like.<br/><b>Explore</b> — search all past opportunities.",
    },
    myOpportunities: {
      step1Title: "📡 Your Saved Opportunities",
      step1Content: "Opportunities you marked as \"Interested\" in the briefing appear here. Click one to see the full analysis.",
      step2Title: "🔬 Click for Full Analysis",
      step2Content: "Each opportunity has a detailed report: who's complaining, how big the market is, what competitors exist, and how to get started.",
    },
    explore: {
      step1Title: "🔍 Free Search",
      step1Content: "Search all past opportunities, filter by category and score. Discover directions beyond the daily briefing.",
      step2Title: "💡 Found Something?",
      step2Content: "Click to view details. Mark \"Interested\" to add it to your tracking list.",
    },
  },
```

- [ ] **Step 2: Add Chinese translations**

In `frontend/src/i18n/zh.ts`, add the `guidedTour` block before the final closing `},`:

```typescript
  // 引导教程
  guidedTour: {
    skip: "跳过",
    next: "下一步",
    finish: "知道了 ✨",
    stepCounter: "{{current}} / {{total}}",
    dailyReport: {
      step1Title: "📊 你的每日简报",
      step1Content: "我们每天从海量论坛、技术社区、科技媒体和开源平台中收集信息，用 AI 帮你筛选出最有价值的创业和产品机会。这里是今天的精选结果。",
      step2Title: "🔥 今天最值得关注的",
      step2Content: "这是今天评分最高的机会。右边的数字是综合得分，分数越高越值得关注。",
      step3Title: "🎯 告诉我们你的想法",
      step3Content: "觉得不错就点"感兴趣"，不合适就"跳过"。用得越多，推荐就越懂你。",
      step4Title: "📋 往下还有更多",
      step4Content: "所有机会按得分排列。点击任意一个可以看到完整分析。",
      step5Title: "🧭 还有这些功能",
      step5Content: "<b>我的机会</b> — 收藏和追踪感兴趣的机会。<br/><b>探索</b> — 搜索所有历史机会。",
    },
    myOpportunities: {
      step1Title: "📡 你收藏的机会都在这",
      step1Content: "在简报里点"感兴趣"的都会出现在这里。点进去可以看到详细分析。",
      step2Title: "🔬 点击查看完整分析",
      step2Content: "每个机会都有详细报告：谁在吐槽、市场多大、有哪些竞品、怎么入手。",
    },
    explore: {
      step1Title: "🔍 自由搜索",
      step1Content: "这里可以搜索所有历史机会，按分类和评分筛选，找到每日简报之外你感兴趣的方向。",
      step2Title: "💡 看到喜欢的？",
      step2Content: "点击查看详情，标记"感兴趣"就会加入你的追踪列表。",
    },
  },
```

- [ ] **Step 3: Commit**

```bash
git add frontend/src/i18n/en.ts frontend/src/i18n/zh.ts
git commit -m "feat(tour): add guided tour i18n translations (en + zh)"
```

---

## Chunk 2: Integration — Add data-tour Attributes and Mount Tours

### Task 5: Add `data-tour` attributes to BriefingHeader

**Files:**
- Modify: `frontend/src/components/briefing/BriefingHeader.tsx:107`

- [ ] **Step 1: Add `data-tour` to root div**

At line 107, change the root `<div>` to:

```tsx
<div data-tour="daily-briefing-header">
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/components/briefing/BriefingHeader.tsx
git commit -m "feat(tour): add data-tour attribute to BriefingHeader"
```

### Task 6: Add `data-tour` attributes to HighlightCard

**Files:**
- Modify: `frontend/src/components/briefing/HighlightCard.tsx:46,85`

- [ ] **Step 1: Add `data-tour` to root and action buttons**

At line 46, change root div to:

```tsx
<div className="border-l-[3px] border-l-primary pl-6 md:pl-8" data-tour="daily-highlight-card">
```

At line 85, change the action buttons container to:

```tsx
<div className="flex items-center gap-2 mt-6 pt-5 border-t border-border/30" data-tour="daily-action-buttons">
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/components/briefing/HighlightCard.tsx
git commit -m "feat(tour): add data-tour attributes to HighlightCard"
```

### Task 7: Add `data-tour` attributes to DailyReport and mount tour

**Files:**
- Modify: `frontend/src/pages/DailyReport.tsx`

- [ ] **Step 1: Add `data-tour` attributes to Worth Your Attention section**

At line 441 (the `<section>` wrapping Worth Your Attention), add:

```tsx
<section
  className="animate-[fadeInUp_0.5s_ease-out_both]"
  style={{ animationDelay: "200ms" }}
  data-tour="daily-opportunity-list"
>
```

- [ ] **Step 2: Import and mount GuidedTour**

Add imports at the top of `DailyReport.tsx`:

```typescript
import GuidedTour from "@/components/guided-tour/GuidedTour";
import { dailyReportSteps } from "@/components/guided-tour/tour-configs";
```

At the end of the main content `<div>` (after the Quick Scan section, before the closing `</div>` of the `space-y-8` container), add:

```tsx
<GuidedTour
  tourId="daily-report"
  steps={dailyReportSteps}
  enabled={!!report && !!highlight}
/>
```

The `enabled` prop ensures the tour only starts when report data has loaded.

- [ ] **Step 3: Suppress existing guidance banner during active tour**

In the guidance banner condition (line 402), also check that the tour is completed. Change:

```tsx
{factCount !== null && factCount <= 2 && !guidanceDismissed && (
```

To use the `onComplete` callback from GuidedTour to reactively show the banner. Add a state:

```typescript
const [tourDone, setTourDone] = useState(
  () => !!localStorage.getItem("tour_completed_daily-report"),
);
```

Pass it to GuidedTour:

```tsx
<GuidedTour
  tourId="daily-report"
  steps={tourSteps}
  enabled={!!report && !!highlight && popupCleared}
  onComplete={() => setTourDone(true)}
/>
```

Update the banner condition:

```tsx
{factCount !== null && factCount <= 2 && !guidanceDismissed && tourDone && (
```

This ensures the banner reactively appears after tour completion/skip, without requiring a page refresh.

- [ ] **Step 4: Commit**

```bash
git add frontend/src/pages/DailyReport.tsx
git commit -m "feat(tour): integrate guided tour into DailyReport page"
```

### Task 8: Add `data-tour` to sidebar nav links

**Files:**
- Modify: `frontend/src/components/app-sidebar.tsx`

- [ ] **Step 1: Wrap only the My Opportunities + Explore nav items with `data-tour`**

The `<SidebarMenu>` contains ALL nav items (Daily Briefing + My Opportunities + Explore). We only want to highlight the latter two. Inside the `.map()` that renders `mainNavItems`, wrap the non-home items in a container. Since the nav items are mapped from an array, the simplest approach is to add a wrapper `<div>` around the last two `<SidebarMenuItem>` elements:

```tsx
<SidebarMenu>
  {/* Daily Briefing item rendered normally */}
  {mainNavItems.slice(0, 1).map((item) => (
    <SidebarMenuItem key={item.path}>
      <SidebarMenuButton ...>...</SidebarMenuButton>
    </SidebarMenuItem>
  ))}
  {/* My Opportunities + Explore wrapped for tour targeting */}
  <div data-tour="sidebar-nav-links">
    {mainNavItems.slice(1).map((item) => (
      <SidebarMenuItem key={item.path}>
        <SidebarMenuButton ...>...</SidebarMenuButton>
      </SidebarMenuItem>
    ))}
  </div>
</SidebarMenu>
```

Alternatively, if splitting the map is awkward, add `data-tour="sidebar-nav-links"` to each of the two `SidebarMenuItem` elements individually and update the GuidedTour target to use `[data-tour="sidebar-nav-links"]` which will match the first one. The highlight rect calculation will need to encompass both — use `querySelectorAll` and merge bounding rects. The simpler wrapper `<div>` approach is recommended.

- [ ] **Step 2: Commit**

```bash
git add frontend/src/components/app-sidebar.tsx
git commit -m "feat(tour): add data-tour attribute to sidebar nav links"
```

### Task 9: Add `data-tour` attributes to MyOpportunities and mount tour

**Files:**
- Modify: `frontend/src/pages/MyOpportunities.tsx`

- [ ] **Step 1: Add `data-tour` to list container**

On the `<div className="space-y-2">` wrapping the opportunity cards (line ~116), add:

```tsx
<div className="space-y-2" data-tour="my-opps-list">
```

On the first opportunity card element, add `data-tour="my-opps-first-card"`. Since cards are rendered via `.map()`, conditionally add it only to index 0. Inside the map callback, if the card is a component like `OpportunityWatchCard`, wrap it:

```tsx
{filtered.map((opp, i) => (
  <div key={opp.id} {...(i === 0 ? { "data-tour": "my-opps-first-card" } : {})}>
    <OpportunityWatchCard
      opportunity={opp}
      onClick={() => navigate(`/my-opportunities/${opp.id}`)}
    />
  </div>
))}
```

- [ ] **Step 2: Import and mount GuidedTour**

Add imports:

```typescript
import GuidedTour from "@/components/guided-tour/GuidedTour";
import { myOpportunitiesSteps } from "@/components/guided-tour/tour-configs";
```

At the end of the page component, before the closing `</div>`, add:

```tsx
<GuidedTour tourId="my-opportunities" steps={myOpportunitiesSteps} />
```

- [ ] **Step 3: Commit**

```bash
git add frontend/src/pages/MyOpportunities.tsx
git commit -m "feat(tour): integrate guided tour into MyOpportunities page"
```

### Task 10: Add `data-tour` attributes to Explore and mount tour

**Files:**
- Modify: `frontend/src/pages/Explore.tsx`

- [ ] **Step 1: Add `data-tour` to search area and results**

On the search+filters container `<div className="p-4 space-y-3 border-b border-border shrink-0">` (line ~155), add:

```tsx
<div className="p-4 space-y-3 border-b border-border shrink-0" data-tour="explore-search">
```

On the results list container `<div className="flex-1 overflow-y-auto" ref={listRef}>` (line ~213), add:

```tsx
<div className="flex-1 overflow-y-auto" ref={listRef} data-tour="explore-results">
```

- [ ] **Step 2: Import and mount GuidedTour**

Add imports:

```typescript
import GuidedTour from "@/components/guided-tour/GuidedTour";
import { exploreSteps } from "@/components/guided-tour/tour-configs";
```

At the end of the component, before the closing `</div>` of the main container, add:

```tsx
<GuidedTour tourId="explore" steps={exploreSteps} />
```

- [ ] **Step 3: Commit**

```bash
git add frontend/src/pages/Explore.tsx
git commit -m "feat(tour): integrate guided tour into Explore page"
```

---

## Chunk 3: Edge Cases and Polish

### Task 11: Handle mobile sidebar step skip

**Files:**
- Modify: `frontend/src/pages/DailyReport.tsx`

- [ ] **Step 1: Use `useIsMobile` to conditionally filter steps**

Import the hook and filter the sidebar step on mobile:

```typescript
import { useIsMobile } from "@/hooks/use-mobile";
```

In the component body:

```typescript
const isMobile = useIsMobile();
const tourSteps = isMobile
  ? dailyReportSteps.filter((s) => s.target !== "sidebar-nav-links")
  : dailyReportSteps;
```

Update the `<GuidedTour>` to use `tourSteps`:

```tsx
<GuidedTour
  tourId="daily-report"
  steps={tourSteps}
  enabled={!!report && !!highlight}
/>
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/pages/DailyReport.tsx
git commit -m "feat(tour): skip sidebar tour step on mobile"
```

### Task 12: Delay tour when ReportReadyPopup is open

**Files:**
- Modify: `frontend/src/components/ReportReadyPopup.tsx`
- Modify: `frontend/src/pages/DailyReport.tsx`

- [ ] **Step 1: Expose popup state**

The `ReportReadyPopup` currently manages its own `open` state internally. To let the tour know when the popup is dismissed, use a custom event approach.

In `ReportReadyPopup.tsx`, after the popup closes (in `handleDismiss` and `handleView`), dispatch a custom event:

```typescript
const handleDismiss = () => {
  setOpen(false);
  window.dispatchEvent(new CustomEvent("report-popup-closed"));
};

const handleView = () => {
  setOpen(false);
  window.dispatchEvent(new CustomEvent("report-popup-closed"));
  navigate("/");
};
```

- [ ] **Step 2: In DailyReport, listen for popup close**

Add a state to track whether the popup has been dealt with. Default to `false` to avoid the race condition where the tour starts before the popup has a chance to appear. Use a 1.5s timeout fallback — if no popup opens within that window, clear the flag:

```typescript
const [popupCleared, setPopupCleared] = useState(false);

useEffect(() => {
  const handler = () => setPopupCleared(true);
  window.addEventListener("report-popup-closed", handler);
  // Fallback: if no popup appears within 1.5s, assume it won't
  const timer = setTimeout(() => setPopupCleared(true), 1500);
  return () => {
    window.removeEventListener("report-popup-closed", handler);
    clearTimeout(timer);
  };
}, []);
```

Update the `enabled` prop:

```tsx
<GuidedTour
  tourId="daily-report"
  steps={tourSteps}
  enabled={!!report && !!highlight && popupCleared}
/>
```

- [ ] **Step 3: Commit**

```bash
git add frontend/src/components/ReportReadyPopup.tsx frontend/src/pages/DailyReport.tsx
git commit -m "feat(tour): delay tour start until ReportReadyPopup is dismissed"
```

### Task 13: Add "Replay guided tour" to Settings

**Files:**
- Modify: Settings page (find the appropriate settings component, likely under `frontend/src/components/settings/`)

- [ ] **Step 1: Add replay button**

Import `resetAllTours` and add a button in the settings page (e.g., in the Account or General section):

```typescript
import { resetAllTours } from "@/components/guided-tour/useTourState";
```

```tsx
<div className="flex items-center justify-between">
  <div>
    <p className="text-sm font-medium">{t("settings.replayTour")}</p>
    <p className="text-xs text-muted-foreground">{t("settings.replayTourDesc")}</p>
  </div>
  <Button
    variant="outline"
    size="sm"
    onClick={() => {
      resetAllTours();
      window.location.href = "/";
    }}
  >
    {t("settings.replayTourButton")}
  </Button>
</div>
```

Add i18n keys to both `en.ts` and `zh.ts`:

```typescript
// en.ts
settings: {
  // ... existing keys
  replayTour: "Guided Tour",
  replayTourDesc: "Replay the onboarding tour to learn about features",
  replayTourButton: "Replay Tour",
}

// zh.ts
settings: {
  // ... existing keys
  replayTour: "引导教程",
  replayTourDesc: "重新播放引导教程，了解各项功能",
  replayTourButton: "重新播放",
}
```

- [ ] **Step 2: Commit**

```bash
git add frontend/src/components/settings/ frontend/src/i18n/en.ts frontend/src/i18n/zh.ts
git commit -m "feat(tour): add replay guided tour button in Settings"
```

### Task 14: Manual test all tours

- [ ] **Step 1: Clear localStorage and test Daily Report tour**

In browser console: `localStorage.clear()` then reload. Verify:
- Tour starts with step 1 (briefing header highlighted)
- Each step transitions smoothly
- "Skip" exits the tour
- After completion, page returns to clean state
- Refreshing does not re-trigger the tour

- [ ] **Step 2: Test My Opportunities tour**

Navigate to My Opportunities. Verify:
- Tour triggers on first visit
- If list is empty, step 2 (first card) is skipped gracefully
- If list has items, step 2 highlights the first card

- [ ] **Step 3: Test Explore tour**

Navigate to Explore. Verify:
- Tour triggers on first visit
- Search bar and results are highlighted correctly

- [ ] **Step 4: Test mobile**

Resize to < 768px. Verify:
- Daily Report tour skips the sidebar step (shows 4 steps, not 5)
- Tooltip fits within viewport

- [ ] **Step 5: Test keyboard**

Press Escape during a tour. Verify tour dismisses and marks complete.

- [ ] **Step 6: Test replay from Settings**

Navigate to Settings, click "Replay Tour", verify redirect to Daily Report with tour restarted.

- [ ] **Step 7: Final commit**

```bash
git add -A
git commit -m "feat: complete guided tour system for new user onboarding"
```
