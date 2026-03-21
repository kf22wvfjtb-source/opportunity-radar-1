import { useState, useRef, useCallback } from "react";
import { useTranslation } from "react-i18next";
import { cn } from "@/lib/utils";
import { Check, Loader2, Circle, ChevronRight, Radar } from "lucide-react";

export interface ProgressItem {
  status: "done" | "active" | "pending";
  label: string;
  meta?: string;
}

export interface ProgressInfo {
  stage: string;
  detail: string;
  current: number;
  total: number;
  items?: ProgressItem[];
}

interface StageState {
  key: string;
  status: "pending" | "active" | "done";
  summary?: string;
  items: ProgressItem[];
  current: number;
  total: number;
  startedAt?: number;
  completedAt?: number;
}

const STAGE_ORDER = ["collecting", "filtering", "clustering", "researching", "analyzing", "report"];

function makeEmptyStages(): StageState[] {
  return STAGE_ORDER.map((key) => ({
    key,
    status: "pending",
    items: [],
    current: 0,
    total: 0,
  }));
}

/**
 * Hook that accumulates SSE progress events into stage state.
 *
 * The key insight: we store ALL state in a ref and process each SSE event
 * synchronously via `pushProgress()`. This avoids React 18 batching issues
 * where rapid `setState` calls cause intermediate events to be skipped.
 * We only call `setStages()` at the end to trigger a render.
 */
export function useAnalysisStages() {
  const [stages, setStages] = useState<StageState[]>(makeEmptyStages);
  const [expandedStage, setExpandedStage] = useState<string | null>(null);

  // The authoritative state lives in the ref — setState just triggers renders
  const stagesRef = useRef<StageState[]>(makeEmptyStages());
  const prevStageRef = useRef<string | null>(null);
  // Items accumulated per stage — never lost to batching
  const itemsCacheRef = useRef<Record<string, ProgressItem[]>>({});

  const reset = useCallback(() => {
    stagesRef.current = makeEmptyStages();
    itemsCacheRef.current = {};
    prevStageRef.current = null;
    setStages(makeEmptyStages());
    setExpandedStage(null);
  }, []);

  /**
   * Call this synchronously from the SSE event handler.
   * It updates the ref-based state and triggers a React render.
   */
  const pushProgress = useCallback((progress: ProgressInfo) => {
    const { stage, detail, current, total, items } = progress;

    // 1. Cache items immediately (ref = synchronous, survives batching)
    if (items && items.length > 0) {
      itemsCacheRef.current[stage] = items;
    }

    // 2. Update the authoritative stage state in the ref
    const next = stagesRef.current.map((s) => ({ ...s }));
    const activeIdx = STAGE_ORDER.indexOf(stage);

    for (let i = 0; i < next.length; i++) {
      if (i < activeIdx) {
        if (next[i].status !== "done") {
          next[i].status = "done";
          next[i].completedAt = Date.now();
        }
        // Restore items from cache for stages that completed too fast
        const cached = itemsCacheRef.current[next[i].key];
        if (cached && cached.length > 0 && next[i].items.length === 0) {
          next[i].items = cached;
        }
      } else if (i === activeIdx) {
        if (next[i].status === "pending") {
          next[i].startedAt = Date.now();
        }
        next[i].status = "active";
        next[i].current = current;
        next[i].total = total;
        if (items) {
          next[i].items = items;
        } else {
          // Fall back to cached items
          const cached = itemsCacheRef.current[stage];
          if (cached && cached.length > 0 && next[i].items.length === 0) {
            next[i].items = cached;
          }
        }
        next[i].summary = detail;
      }
      // stages after activeIdx stay as-is
    }

    stagesRef.current = next;

    // 3. Auto-expand current stage
    if (stage !== prevStageRef.current) {
      prevStageRef.current = stage;
      setExpandedStage(stage);
    }

    // 4. Trigger render with the latest state
    setStages(next);
  }, []);

  return { stages, expandedStage, setExpandedStage, pushProgress, reset };
}

interface Props {
  stages: StageState[];
  expandedStage: string | null;
  onToggleExpand: (key: string) => void;
  triggering: boolean;
}

export default function AnalysisProgress({ stages, expandedStage, onToggleExpand, triggering }: Props) {
  const { t } = useTranslation();

  if (!triggering) return null;

  function formatDuration(start?: number, end?: number): string {
    if (!start) return "";
    const ms = (end ?? Date.now()) - start;
    const s = Math.round(ms / 1000);
    return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m${s % 60}s`;
  }

  return (
    <div className="rounded-2xl border border-border bg-card overflow-hidden">
      {/* Radar pulse animation */}
      <div className="relative flex items-center justify-center py-6">
        <div className="absolute w-24 h-24 rounded-full border border-primary/20 animate-ping" style={{ animationDuration: "2s" }} />
        <div className="absolute w-16 h-16 rounded-full border border-primary/30 animate-ping" style={{ animationDuration: "1.5s", animationDelay: "0.5s" }} />
        <Radar className="w-8 h-8 text-primary relative z-10" />
      </div>

      {stages.map((stage, idx) => {
        const isExpanded = expandedStage === stage.key;
        const isLast = idx === stages.length - 1;

        return (
          <div key={stage.key}>
            {/* Stage header row */}
            <button
              onClick={() => stage.status !== "pending" && onToggleExpand(stage.key)}
              disabled={stage.status === "pending"}
              className={cn(
                "w-full flex items-center gap-3 px-4 py-3 text-left transition-colors",
                stage.status === "pending"
                  ? "opacity-40 cursor-default"
                  : "hover:bg-muted/50 cursor-pointer",
              )}
            >
              {/* Status icon */}
              <div className="shrink-0 w-5 h-5 flex items-center justify-center">
                {stage.status === "done" && (
                  <div className="w-5 h-5 rounded-full bg-emerald-500/15 flex items-center justify-center">
                    <Check className="w-3 h-3 text-emerald-500" />
                  </div>
                )}
                {stage.status === "active" && (
                  <Loader2 className="w-4 h-4 text-primary animate-spin" />
                )}
                {stage.status === "pending" && (
                  <Circle className="w-4 h-4 text-muted-foreground/40" />
                )}
              </div>

              {/* Stage name */}
              <span
                className={cn(
                  "text-sm font-medium",
                  stage.status === "done" && "text-foreground",
                  stage.status === "active" && "text-primary",
                  stage.status === "pending" && "text-muted-foreground",
                )}
              >
                {t(`dailyReport.stages.${stage.key}`, { defaultValue: stage.key })}
              </span>

              {/* Summary for done stages */}
              {stage.status === "done" && stage.summary && (
                <span className="text-xs text-muted-foreground truncate">
                  {stage.summary}
                </span>
              )}

              {/* Spacer */}
              <div className="flex-1" />

              {/* Counter for active stage */}
              {stage.status === "active" && stage.total > 0 && (
                <span className="text-xs text-muted-foreground tabular-nums">
                  {stage.current}/{stage.total}
                </span>
              )}

              {/* Duration */}
              {stage.status === "done" && stage.startedAt && (
                <span className="text-xs text-muted-foreground tabular-nums">
                  {formatDuration(stage.startedAt, stage.completedAt)}
                </span>
              )}

              {/* Expand chevron */}
              {stage.status !== "pending" && stage.items.length > 0 && (
                <ChevronRight
                  className={cn(
                    "w-3.5 h-3.5 text-muted-foreground transition-transform",
                    isExpanded && "rotate-90",
                  )}
                />
              )}
            </button>

            {/* Expanded items */}
            {isExpanded && stage.items.length > 0 && (
              <div className="px-4 pb-3">
                {/* Progress bar for active stage */}
                {stage.status === "active" && stage.total > 0 && (
                  <div className="w-full bg-muted rounded-full h-1.5 overflow-hidden mb-2 ml-8">
                    <div
                      className="bg-gradient-to-r from-primary to-primary/60 h-1.5 rounded-full transition-all duration-500 ease-out"
                      style={{
                        width: `${Math.round((stage.current / stage.total) * 100)}%`,
                      }}
                    />
                  </div>
                )}

                {/* Items list */}
                <div className="ml-8 space-y-1 max-h-48 overflow-y-auto font-mono">
                  {stage.items.map((item, i) => (
                    <div
                      key={`${item.label}-${i}`}
                      className={cn(
                        "flex items-center gap-2 text-xs animate-in fade-in slide-in-from-bottom-1 duration-300",
                      )}
                      style={{ animationDelay: `${i * 50}ms` }}
                    >
                      {item.status === "done" && (
                        <span className="text-emerald-500 shrink-0">✓</span>
                      )}
                      {item.status === "active" && (
                        <Loader2 className="w-3 h-3 text-primary animate-spin shrink-0" />
                      )}
                      <span
                        className={cn(
                          "truncate",
                          item.status === "active"
                            ? "text-foreground"
                            : "text-muted-foreground",
                        )}
                      >
                        {item.label}
                      </span>
                      {item.meta && (
                        <span className="text-muted-foreground/60 shrink-0">
                          {item.meta}
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Indeterminate pulse for active stage with no total */}
            {isExpanded && stage.status === "active" && stage.total === 0 && (
              <div className="px-4 pb-3">
                <div className="w-full bg-muted rounded-full h-1.5 overflow-hidden ml-8">
                  <div
                    className="bg-gradient-to-r from-primary to-primary/60 h-1.5 rounded-full w-1/3"
                    style={{ animation: "pulse 2s ease-in-out infinite" }}
                  />
                </div>
              </div>
            )}

            {/* Divider */}
            {!isLast && <div className="border-t border-border" />}
          </div>
        );
      })}
    </div>
  );
}
