import { useEffect, useState, useRef } from "react";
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

  // Block all scroll while tour is active, reposition on resize/scroll
  useEffect(() => {
    if (!isActive || !enabled) return;
    const mainEl = document.querySelector("main.overflow-auto, main[class*='overflow-auto']") as HTMLElement | null;
    if (mainEl) mainEl.style.overflow = "hidden";

    // Aggressively block wheel and touch scroll at document level
    const preventScroll = (e: Event) => {
      e.preventDefault();
    };
    document.addEventListener("wheel", preventScroll, { passive: false, capture: true });
    document.addEventListener("touchmove", preventScroll, { passive: false, capture: true });

    const recalc = () => {
      const step = steps[currentStep];
      if (step) setTargetRect(getTargetRect(step.target));
    };
    window.addEventListener("resize", recalc);

    // Fallback: if scroll still sneaks through, keep highlight in sync
    window.addEventListener("scroll", recalc, true);

    return () => {
      document.removeEventListener("wheel", preventScroll, true);
      document.removeEventListener("touchmove", preventScroll, true);
      window.removeEventListener("resize", recalc);
      window.removeEventListener("scroll", recalc, true);
      if (mainEl) mainEl.style.overflow = "";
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
    case "bottom": {
      const bottomPos = targetRect.top + targetRect.height + TOOLTIP_GAP;
      // If tooltip would start in bottom 30% of viewport, flip to top
      if (bottomPos > window.innerHeight * 0.7) {
        tooltipStyle.bottom = window.innerHeight - targetRect.top + TOOLTIP_GAP;
      } else {
        tooltipStyle.top = bottomPos;
      }
      tooltipStyle.left = targetRect.left + targetRect.width / 2;
      tooltipStyle.transform = "translateX(-50%)";
      arrowStyle.top = -7;
      arrowStyle.left = "50%";
      arrowStyle.marginLeft = -6;
      arrowStyle.borderLeft = "1px solid rgba(255,255,255,0.12)";
      arrowStyle.borderTop = "1px solid rgba(255,255,255,0.12)";
      break;
    }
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
          boxShadow: "0 0 0 3px rgba(255,255,255,0.05), 0 0 0 9999px rgba(0,0,0,0.65)",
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
          // Safe: HTML comes from static i18n translation files only (en.ts/zh.ts)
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
                type="button"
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
              type="button"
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
