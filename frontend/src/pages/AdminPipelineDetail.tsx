import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  Clock,
  AlertTriangle,
} from "lucide-react";
import { adminPipelineApi } from "@/api/endpoints";
import type { PipelineRunDetail, RunCosts, StageCost } from "@/api/types";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Card, CardContent } from "@/components/ui/card";
import { CostBadge } from "@/components/admin/pipeline/CostBadge";
import { StageTimeline } from "@/components/admin/pipeline/StageTimeline";
import { FunnelChart } from "@/components/admin/pipeline/FunnelChart";
import { SourceBreakdown } from "@/components/admin/pipeline/SourceBreakdown";
import { FilterResults } from "@/components/admin/pipeline/FilterResults";
import { ClusterList } from "@/components/admin/pipeline/ClusterList";
import { EvidenceResearch } from "@/components/admin/pipeline/EvidenceResearch";
import { UserRunList } from "@/components/admin/pipeline/UserRunList";
import { JsonViewer } from "@/components/admin/pipeline/JsonViewer";

const statusColors: Record<string, string> = {
  completed: "bg-green-500/15 text-green-700 dark:text-green-400",
  failed: "bg-red-500/15 text-red-700 dark:text-red-400",
  collecting: "bg-blue-500/15 text-blue-700 dark:text-blue-400",
  filtering: "bg-blue-500/15 text-blue-700 dark:text-blue-400",
  clustering: "bg-blue-500/15 text-blue-700 dark:text-blue-400",
  researching: "bg-blue-500/15 text-blue-700 dark:text-blue-400",
};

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

function findStageCost(costs: RunCosts | null, stagePrefix: string): StageCost | undefined {
  if (!costs) return undefined;
  return costs.stages.find(
    (s) => s.stage.toLowerCase().includes(stagePrefix.toLowerCase())
  );
}

function StageCostInfo({ costs, stagePrefix }: { costs: RunCosts | null; stagePrefix: string }) {
  const sc = findStageCost(costs, stagePrefix);
  if (!sc) return null;

  return (
    <Card>
      <CardContent className="p-3">
        <div className="flex items-center justify-between text-sm">
          <span className="text-muted-foreground">LLM Cost</span>
          <CostBadge costUsd={sc.cost_usd} />
        </div>
        <div className="grid grid-cols-3 gap-2 mt-2 text-xs text-muted-foreground">
          <div>
            <span className="block font-medium text-foreground">
              {sc.total_tokens.toLocaleString()}
            </span>
            tokens
          </div>
          <div>
            <span className="block font-medium text-foreground">{sc.call_count}</span>
            calls
          </div>
          <div>
            <span className="block font-medium text-foreground">{sc.model}</span>
            model
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

export default function AdminPipelineDetail() {
  const { runId } = useParams<{ runId: string }>();
  const navigate = useNavigate();
  const [run, setRun] = useState<PipelineRunDetail | null>(null);
  const [costs, setCosts] = useState<RunCosts | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!runId) return;
    setLoading(true);
    setError(null);

    Promise.all([
      adminPipelineApi.getRun(runId),
      adminPipelineApi.getCosts(runId).catch(() => null),
    ])
      .then(([runRes, costsRes]) => {
        setRun(runRes.data);
        if (costsRes) setCosts(costsRes.data);
      })
      .catch(() => setError("Failed to load pipeline run details."))
      .finally(() => setLoading(false));
  }, [runId]);

  if (loading) {
    return (
      <div className="p-6 max-w-5xl mx-auto space-y-6">
        <Skeleton className="h-10 w-64 rounded-xl" />
        <Skeleton className="h-8 w-full rounded-xl" />
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <Skeleton className="h-48 rounded-xl" />
          <Skeleton className="h-48 rounded-xl" />
        </div>
      </div>
    );
  }

  if (error || !run) {
    return (
      <div className="p-6 max-w-5xl mx-auto space-y-4">
        <Button variant="ghost" size="sm" onClick={() => navigate("/admin/pipeline")}>
          <ArrowLeft className="size-4 mr-1" />
          Back
        </Button>
        <p className="text-red-500">{error || "Run not found."}</p>
      </div>
    );
  }

  const shortId = run.id.slice(0, 8);

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-6">
      {/* Header */}
      <div className="space-y-3">
        <Button variant="ghost" size="sm" onClick={() => navigate("/admin/pipeline")}>
          <ArrowLeft className="size-4 mr-1" />
          Back to Runs
        </Button>

        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-xl font-bold font-mono">Run {shortId}</h1>
          <Badge className={statusColors[run.status] || "bg-muted text-muted-foreground"}>
            {run.status}
          </Badge>
          {run.failed_stage && (
            <Badge variant="destructive" className="text-xs">
              <AlertTriangle className="size-3 mr-1" />
              {run.failed_stage}
            </Badge>
          )}
          <div className="flex items-center gap-1 text-sm text-muted-foreground ml-auto">
            <Clock className="size-3.5" />
            {formatDuration(run.started_at, run.completed_at)}
          </div>
          {costs && <CostBadge costUsd={costs.total_cost_usd} />}
        </div>

        {run.error_message && (
          <p className="text-sm text-red-500 bg-red-500/10 rounded-lg px-3 py-2">
            {run.error_message}
          </p>
        )}
      </div>

      {/* Tabs */}
      <Tabs defaultValue="overview">
        <TabsList className="w-full flex-wrap h-auto">
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="collection">Collection</TabsTrigger>
          <TabsTrigger value="stage1">Stage 1</TabsTrigger>
          <TabsTrigger value="stage2">Stage 2</TabsTrigger>
          <TabsTrigger value="evidence">Evidence & Research</TabsTrigger>
          <TabsTrigger value="users">User Runs</TabsTrigger>
          <TabsTrigger value="raw">Raw Data</TabsTrigger>
        </TabsList>

        {/* Overview Tab */}
        <TabsContent value="overview" className="mt-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <Card>
              <CardContent className="p-4">
                <StageTimeline run={run} />
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <FunnelChart run={run} />
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        {/* Collection Tab */}
        <TabsContent value="collection" className="mt-4 space-y-4">
          <Card>
            <CardContent className="p-4">
              <SourceBreakdown sourceBreakdown={run.source_breakdown} />
            </CardContent>
          </Card>
          <StageCostInfo costs={costs} stagePrefix="collect" />
        </TabsContent>

        {/* Stage 1 Tab */}
        <TabsContent value="stage1" className="mt-4 space-y-4">
          {run.stage1_stats && (
            <Card>
              <CardContent className="p-4">
                <h3 className="text-sm font-semibold mb-3">Stage 1 Summary</h3>
                <div className="grid grid-cols-3 gap-4 text-center">
                  <div>
                    <span className="text-2xl font-bold">
                      {run.stage1_stats.total_evaluated.toLocaleString()}
                    </span>
                    <p className="text-xs text-muted-foreground">Evaluated</p>
                  </div>
                  <div>
                    <span className="text-2xl font-bold text-green-600 dark:text-green-400">
                      {run.stage1_stats.passed.toLocaleString()}
                    </span>
                    <p className="text-xs text-muted-foreground">Passed</p>
                  </div>
                  <div>
                    <span className="text-2xl font-bold text-red-600 dark:text-red-400">
                      {run.stage1_stats.rejected.toLocaleString()}
                    </span>
                    <p className="text-xs text-muted-foreground">Rejected</p>
                  </div>
                </div>
              </CardContent>
            </Card>
          )}
          <StageCostInfo costs={costs} stagePrefix="filter" />
          {runId && (
            <Card>
              <CardContent className="p-4">
                <h3 className="text-sm font-semibold mb-3">Filter Results</h3>
                <FilterResults runId={runId} />
              </CardContent>
            </Card>
          )}
        </TabsContent>

        {/* Stage 2 Tab */}
        <TabsContent value="stage2" className="mt-4 space-y-4">
          <StageCostInfo costs={costs} stagePrefix="cluster" />
          <Card>
            <CardContent className="p-4">
              <ClusterList clusters={run.stage2_clusters} />
            </CardContent>
          </Card>
        </TabsContent>

        {/* Evidence & Research Tab */}
        <TabsContent value="evidence" className="mt-4 space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <StageCostInfo costs={costs} stagePrefix="evidence" />
            <StageCostInfo costs={costs} stagePrefix="research" />
          </div>
          <EvidenceResearch evidence={run.shared_evidence} research={run.shared_research} />
        </TabsContent>

        {/* User Runs Tab */}
        <TabsContent value="users" className="mt-4">
          {runId && <UserRunList runId={runId} />}
        </TabsContent>

        {/* Raw Data Tab */}
        <TabsContent value="raw" className="mt-4 space-y-6">
          <Card>
            <CardContent className="p-4 space-y-2">
              <h3 className="text-sm font-semibold">Stage 2 Clusters</h3>
              <JsonViewer data={run.stage2_clusters} label="stage2_clusters" />
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4 space-y-2">
              <h3 className="text-sm font-semibold">Shared Evidence</h3>
              <JsonViewer data={run.shared_evidence} label="shared_evidence" />
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4 space-y-2">
              <h3 className="text-sm font-semibold">Shared Research</h3>
              <JsonViewer data={run.shared_research} label="shared_research" />
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4 space-y-2">
              <h3 className="text-sm font-semibold">Source Breakdown</h3>
              <JsonViewer data={run.source_breakdown} label="source_breakdown" />
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
