interface SourceBreakdownProps {
  sourceBreakdown: Record<string, number> | null;
}

export function SourceBreakdown({ sourceBreakdown }: SourceBreakdownProps) {
  if (!sourceBreakdown || Object.keys(sourceBreakdown).length === 0) {
    return (
      <div className="text-sm text-muted-foreground italic">
        No source breakdown data available.
      </div>
    );
  }

  const entries = Object.entries(sourceBreakdown).sort(([, a], [, b]) => b - a);
  const maxCount = Math.max(...entries.map(([, v]) => v), 1);
  const totalPosts = entries.reduce((sum, [, v]) => sum + v, 0);

  return (
    <div className="space-y-1">
      <h3 className="text-sm font-semibold mb-3">
        Source Breakdown
        <span className="text-muted-foreground font-normal ml-2">
          ({entries.length} platforms, {totalPosts.toLocaleString()} posts)
        </span>
      </h3>
      <div className="space-y-2">
        {entries.map(([platform, count]) => {
          const widthPercent = Math.max((count / maxCount) * 100, 3);
          const sharePercent = ((count / totalPosts) * 100).toFixed(1);

          return (
            <div key={platform} className="space-y-0.5">
              <div className="flex items-center justify-between text-sm">
                <span className="font-medium capitalize">{platform}</span>
                <span className="text-muted-foreground font-mono text-xs">
                  {count.toLocaleString()} ({sharePercent}%)
                </span>
              </div>
              <div className="h-3 bg-muted rounded-full overflow-hidden">
                <div
                  className="h-full bg-blue-500/70 rounded-full transition-all duration-500"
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
