import { useState, useEffect } from "react";
import { ChevronDown, ChevronRight, User } from "lucide-react";
import { adminPipelineApi } from "@/api/endpoints";
import type { PipelineUserRunDetail } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { JsonViewer } from "./JsonViewer";

interface UserRunListProps {
  runId: string;
}

const statusColors: Record<string, string> = {
  completed: "bg-green-500/15 text-green-700 dark:text-green-400",
  failed: "bg-red-500/15 text-red-700 dark:text-red-400",
  running: "bg-blue-500/15 text-blue-700 dark:text-blue-400",
  pending: "bg-muted text-muted-foreground",
};

function formatTime(iso: string | null): string {
  if (!iso) return "-";
  return new Date(iso).toLocaleTimeString();
}

function formatDuration(start: string | null, end: string | null): string {
  if (!start || !end) return "-";
  const sec = Math.round(
    (new Date(end).getTime() - new Date(start).getTime()) / 1000
  );
  if (sec < 60) return `${sec}s`;
  const min = Math.floor(sec / 60);
  const remSec = sec % 60;
  return `${min}m ${remSec}s`;
}

function UserRunCard({ userRun }: { userRun: PipelineUserRunDetail }) {
  const [open, setOpen] = useState(false);
  const truncatedUserId = userRun.user_id.slice(0, 8) + "...";
  const hasJsonData =
    userRun.stage2_5_historical !== null || userRun.stage2_7_prematch !== null;

  return (
    <Card>
      <CardContent className="p-4 space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <User className="size-4 text-muted-foreground" />
            <span className="text-sm font-mono" title={userRun.user_id}>
              {truncatedUserId}
            </span>
            <Badge className={statusColors[userRun.status] || "bg-muted text-muted-foreground"}>
              {userRun.status}
            </Badge>
            {userRun.failed_stage && (
              <Badge variant="destructive" className="text-xs">
                {userRun.failed_stage}
              </Badge>
            )}
          </div>
          <div className="text-xs text-muted-foreground font-mono">
            {formatDuration(userRun.started_at, userRun.completed_at)}
          </div>
        </div>

        {/* Stage timestamps */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
          <div>
            <span className="text-muted-foreground">Stage 2.5:</span>{" "}
            <span className="font-mono">{formatTime(userRun.stage2_5_done_at)}</span>
          </div>
          <div>
            <span className="text-muted-foreground">Stage 2.7:</span>{" "}
            <span className="font-mono">{formatTime(userRun.stage2_7_done_at)}</span>
          </div>
          <div>
            <span className="text-muted-foreground">Stage 3:</span>{" "}
            <span className="font-mono">{formatTime(userRun.stage3_done_at)}</span>
          </div>
          <div>
            <span className="text-muted-foreground">Opportunities:</span>{" "}
            <span className="font-semibold">{userRun.opportunities_created}</span>
          </div>
        </div>

        {userRun.error_message && (
          <p className="text-xs text-red-500 truncate">{userRun.error_message}</p>
        )}

        {/* Collapsible JSON data */}
        {hasJsonData && (
          <Collapsible open={open} onOpenChange={setOpen}>
            <CollapsibleTrigger className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground transition-colors">
              {open ? <ChevronDown className="size-3" /> : <ChevronRight className="size-3" />}
              <span>JSONB Data</span>
            </CollapsibleTrigger>
            <CollapsibleContent>
              <div className="mt-2 space-y-3">
                {userRun.stage2_5_historical !== null && (
                  <div>
                    <h4 className="text-xs font-medium text-muted-foreground mb-1">
                      Stage 2.5 Historical
                    </h4>
                    <JsonViewer data={userRun.stage2_5_historical} />
                  </div>
                )}
                {userRun.stage2_7_prematch !== null && (
                  <div>
                    <h4 className="text-xs font-medium text-muted-foreground mb-1">
                      Stage 2.7 Prematch
                    </h4>
                    <JsonViewer data={userRun.stage2_7_prematch} />
                  </div>
                )}
              </div>
            </CollapsibleContent>
          </Collapsible>
        )}
      </CardContent>
    </Card>
  );
}

export function UserRunList({ runId }: UserRunListProps) {
  const [userRuns, setUserRuns] = useState<PipelineUserRunDetail[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    adminPipelineApi
      .getUserRuns(runId)
      .then((res) => setUserRuns(res.data))
      .catch(() => setError("Failed to load user runs."))
      .finally(() => setLoading(false));
  }, [runId]);

  if (loading) {
    return (
      <div className="space-y-3">
        {[1, 2].map((i) => (
          <Skeleton key={i} className="h-32 rounded-xl" />
        ))}
      </div>
    );
  }

  if (error) {
    return <p className="text-sm text-red-500">{error}</p>;
  }

  if (userRuns.length === 0) {
    return (
      <p className="text-sm text-muted-foreground italic">
        No per-user runs for this pipeline execution.
      </p>
    );
  }

  return (
    <div className="space-y-3">
      <h3 className="text-sm font-semibold">
        User Runs
        <span className="text-muted-foreground font-normal ml-2">({userRuns.length})</span>
      </h3>
      {userRuns.map((ur) => (
        <UserRunCard key={ur.id} userRun={ur} />
      ))}
    </div>
  );
}
