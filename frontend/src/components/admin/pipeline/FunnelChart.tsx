import type { PipelineRunDetail } from "@/api/types";

interface FunnelChartProps {
  run: PipelineRunDetail;
}

interface FunnelStep {
  label: string;
  value: number;
  color: string;
}

export function FunnelChart({ run }: FunnelChartProps) {
  const steps: FunnelStep[] = [
    { label: "Collected", value: run.posts_collected, color: "bg-blue-500" },
    { label: "Filtered (Stage 1)", value: run.posts_filtered, color: "bg-emerald-500" },
    { label: "Clusters (Stage 2)", value: run.clusters_formed, color: "bg-purple-500" },
  ];

  const maxValue = Math.max(...steps.map((s) => s.value), 1);

  return (
    <div className="space-y-1">
      <h3 className="text-sm font-semibold mb-3">Data Funnel</h3>
      <div className="space-y-3">
        {steps.map((step, idx) => {
          const widthPercent = Math.max((step.value / maxValue) * 100, 2);
          const prevValue = idx > 0 ? steps[idx - 1].value : null;
          const passRate =
            prevValue && prevValue > 0
              ? ((step.value / prevValue) * 100).toFixed(1)
              : null;

          return (
            <div key={step.label} className="space-y-1">
              <div className="flex items-center justify-between text-sm">
                <span className="text-muted-foreground">{step.label}</span>
                <div className="flex items-center gap-2">
                  <span className="font-semibold font-mono">{step.value.toLocaleString()}</span>
                  {passRate && (
                    <span className="text-xs text-muted-foreground">({passRate}%)</span>
                  )}
                </div>
              </div>
              <div className="h-5 bg-muted rounded-full overflow-hidden">
                <div
                  className={`h-full ${step.color} rounded-full transition-all duration-500`}
                  style={{ width: `${widthPercent}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
