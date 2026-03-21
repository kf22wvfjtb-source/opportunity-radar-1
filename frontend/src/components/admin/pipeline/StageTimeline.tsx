import { CheckCircle2, Circle, XCircle } from "lucide-react";
import type { PipelineRunDetail } from "@/api/types";

interface StageTimelineProps {
  run: PipelineRunDetail;
}

interface StageInfo {
  name: string;
  doneAt: string | null;
  prevDoneAt: string | null;
}

function formatDuration(startIso: string | null, endIso: string | null): string {
  if (!startIso || !endIso) return "-";
  const ms = new Date(endIso).getTime() - new Date(startIso).getTime();
  if (ms < 0) return "-";
  const sec = Math.round(ms / 1000);
  if (sec < 60) return `${sec}s`;
  const min = Math.floor(sec / 60);
  const remSec = sec % 60;
  return `${min}m ${remSec}s`;
}

function formatTime(iso: string | null): string {
  if (!iso) return "";
  return new Date(iso).toLocaleTimeString();
}

export function StageTimeline({ run }: StageTimelineProps) {
  const stages: StageInfo[] = [
    { name: "Collection", doneAt: run.collection_done_at, prevDoneAt: run.started_at },
    { name: "Stage 1 - Filter", doneAt: run.stage1_done_at, prevDoneAt: run.collection_done_at },
    { name: "Stage 2 - Cluster", doneAt: run.stage2_done_at, prevDoneAt: run.stage1_done_at },
    { name: "Evidence Extraction", doneAt: run.evidence_done_at, prevDoneAt: run.stage2_done_at },
    { name: "Research", doneAt: run.research_done_at, prevDoneAt: run.evidence_done_at },
  ];

  return (
    <div className="space-y-1">
      <h3 className="text-sm font-semibold mb-3">Stage Timeline</h3>
      <div className="relative">
        {stages.map((stage, idx) => {
          const isCompleted = stage.doneAt !== null;
          const isFailed = run.failed_stage && run.status === "failed" && !isCompleted &&
            stages.slice(0, idx).every((s) => s.doneAt !== null);

          return (
            <div key={stage.name} className="flex items-start gap-3 pb-4 last:pb-0">
              {/* Vertical line + dot */}
              <div className="relative flex flex-col items-center">
                {isCompleted ? (
                  <CheckCircle2 className="size-5 text-green-500 shrink-0" />
                ) : isFailed ? (
                  <XCircle className="size-5 text-red-500 shrink-0" />
                ) : (
                  <Circle className="size-5 text-muted-foreground/40 shrink-0" />
                )}
                {idx < stages.length - 1 && (
                  <div
                    className={`w-px flex-1 min-h-4 mt-1 ${
                      isCompleted ? "bg-green-500/50" : "bg-border"
                    }`}
                  />
                )}
              </div>

              {/* Stage info */}
              <div className="flex-1 min-w-0 -mt-0.5">
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`text-sm font-medium ${
                      isCompleted
                        ? "text-foreground"
                        : isFailed
                          ? "text-red-500"
                          : "text-muted-foreground"
                    }`}
                  >
                    {stage.name}
                  </span>
                  {isCompleted && (
                    <span className="text-xs text-muted-foreground font-mono">
                      {formatDuration(stage.prevDoneAt, stage.doneAt)}
                    </span>
                  )}
                </div>
                {isCompleted ? (
                  <span className="text-xs text-muted-foreground">
                    {formatTime(stage.doneAt)}
                  </span>
                ) : isFailed ? (
                  <span className="text-xs text-red-400">Failed</span>
                ) : (
                  <span className="text-xs text-muted-foreground/60">Not executed</span>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
