import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { ArrowRight, Clock, AlertTriangle } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import type { PipelineRunSummary } from "@/api/types";
import { CostBadge } from "./CostBadge";

const statusColors: Record<string, string> = {
  completed: "bg-green-500/15 text-green-700 dark:text-green-400",
  failed: "bg-red-500/15 text-red-700 dark:text-red-400",
  collecting: "bg-blue-500/15 text-blue-700 dark:text-blue-400",
  filtering: "bg-blue-500/15 text-blue-700 dark:text-blue-400",
  clustering: "bg-blue-500/15 text-blue-700 dark:text-blue-400",
  researching: "bg-blue-500/15 text-blue-700 dark:text-blue-400",
};

interface RunCardProps {
  run: PipelineRunSummary;
  costUsd?: number;
}

function formatDuration(start: string | null, end: string | null): string {
  if (!start) return "-";
  const s = new Date(start).getTime();
  const e = end ? new Date(end).getTime() : Date.now();
  const sec = Math.round((e - s) / 1000);
  if (sec < 60) return `${sec}s`;
  const min = Math.floor(sec / 60);
  const remSec = sec % 60;
  return `${min}m ${remSec}s`;
}

function formatTime(iso: string | null): string {
  if (!iso) return "-";
  return new Date(iso).toLocaleString();
}

export function RunCard({ run, costUsd }: RunCardProps) {
  const navigate = useNavigate();
  const { t } = useTranslation();

  return (
    <Card
      className="cursor-pointer hover:bg-accent/50 transition-colors"
      onClick={() => navigate(`/admin/pipeline/${run.id}`)}
    >
      <CardContent className="p-4 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Badge className={statusColors[run.status] || "bg-muted text-muted-foreground"}>
              {t(`pipeline.status.${run.status}`, run.status)}
            </Badge>
            {run.failed_stage && (
              <Badge variant="destructive" className="text-xs">
                <AlertTriangle className="size-3 mr-1" />
                {run.failed_stage}
              </Badge>
            )}
          </div>
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            {costUsd !== undefined && <CostBadge costUsd={costUsd} />}
            <Clock className="size-3" />
            {formatDuration(run.started_at, run.completed_at)}
          </div>
        </div>

        <div className="flex items-center gap-1 text-sm font-mono">
          <span className="text-muted-foreground">{t("pipeline.funnel.collected")}:</span>
          <span className="font-semibold">{run.posts_collected}</span>
          <ArrowRight className="size-3 text-muted-foreground mx-1" />
          <span className="font-semibold">{run.posts_filtered}</span>
          <ArrowRight className="size-3 text-muted-foreground mx-1" />
          <span className="font-semibold">{run.clusters_formed}</span>
        </div>

        <div className="flex items-center justify-between text-xs text-muted-foreground">
          <span>{formatTime(run.started_at)}</span>
          {run.error_message && (
            <span className="text-red-500 truncate max-w-[300px]">{run.error_message}</span>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
