import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Activity } from "lucide-react";
import { adminPipelineApi } from "@/api/endpoints";
import type { PipelineRunSummary } from "@/api/types";
import { RunCard } from "@/components/admin/pipeline/RunCard";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";

const PAGE_SIZE = 20;

export default function AdminPipeline() {
  const { t } = useTranslation();
  const [runs, setRuns] = useState<PipelineRunSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    adminPipelineApi
      .listRuns(offset, PAGE_SIZE)
      .then((res) => {
        setRuns(res.data.runs);
        setTotal(res.data.total);
      })
      .finally(() => setLoading(false));
  }, [offset]);

  return (
    <div className="p-6 max-w-4xl mx-auto space-y-6">
      <div className="flex items-center gap-3">
        <Activity className="size-6" />
        <h1 className="text-2xl font-bold">{t("pipeline.title")}</h1>
        <span className="text-sm text-muted-foreground">({total})</span>
      </div>

      {loading ? (
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-28 rounded-xl" />
          ))}
        </div>
      ) : runs.length === 0 ? (
        <p className="text-muted-foreground">{t("pipeline.noRuns")}</p>
      ) : (
        <div className="space-y-3">
          {runs.map((run) => (
            <RunCard key={run.id} run={run} />
          ))}
        </div>
      )}

      {total > PAGE_SIZE && (
        <div className="flex justify-center gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={offset === 0}
            onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
          >
            Previous
          </Button>
          <span className="text-sm self-center text-muted-foreground">
            {Math.floor(offset / PAGE_SIZE) + 1} / {Math.ceil(total / PAGE_SIZE)}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={offset + PAGE_SIZE >= total}
            onClick={() => setOffset(offset + PAGE_SIZE)}
          >
            Next
          </Button>
        </div>
      )}
    </div>
  );
}
