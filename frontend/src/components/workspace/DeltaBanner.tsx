import { Info, MessageSquare, TrendingUp, TrendingDown } from "lucide-react";
import type { OpportunityDelta } from "@/api/types";

interface DeltaBannerProps {
  delta: OpportunityDelta;
}

export function DeltaBanner({ delta }: DeltaBannerProps) {
  if (!delta.last_viewed_at) {
    return (
      <div className="flex items-center gap-2 bg-muted/50 border border-border rounded-lg p-3">
        <Info className="h-4 w-4 text-muted-foreground shrink-0" />
        <span className="text-sm text-muted-foreground">首次查看此机会</span>
      </div>
    );
  }

  const items: React.ReactNode[] = [];

  if (delta.new_posts != null && delta.new_posts > 0) {
    items.push(
      <div key="new_posts" className="flex items-center gap-1.5 whitespace-nowrap">
        <MessageSquare className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
        <span className="text-sm">
          <span className="text-emerald-400 font-mono font-medium">+{delta.new_posts}</span>
          <span className="text-muted-foreground ml-1">条新讨论</span>
        </span>
      </div>
    );
  }

  if (delta.heat_change_pct != null && delta.heat_change_pct !== 0) {
    const isPositive = delta.heat_change_pct > 0;
    const Icon = isPositive ? TrendingUp : TrendingDown;
    const colorClass = isPositive ? "text-emerald-400" : "text-red-400";
    const arrow = isPositive ? "↑" : "↓";

    items.push(
      <div key="heat" className="flex items-center gap-1.5 whitespace-nowrap">
        <Icon className={`h-3.5 w-3.5 ${colorClass} shrink-0`} />
        <span className="text-sm text-muted-foreground">
          热度{" "}
          <span className={`${colorClass} font-mono font-medium`}>
            {arrow} {Math.abs(delta.heat_change_pct)}%
          </span>
        </span>
      </div>
    );
  }

  if (delta.new_platforms != null && delta.new_platforms.length > 0) {
    items.push(
      <div key="platforms" className="flex items-center gap-1.5 whitespace-nowrap">
        <span className="text-sm">
          <span className="text-muted-foreground">新增 </span>
          <span className="text-emerald-400">{delta.new_platforms.join(", ")}</span>
        </span>
      </div>
    );
  }

  if (delta.score_change != null && delta.score_change !== 0) {
    const isPositive = delta.score_change > 0;
    const colorClass = isPositive ? "text-emerald-400" : "text-red-400";
    const sign = isPositive ? "+" : "";

    items.push(
      <div key="score" className="flex items-center gap-1.5 whitespace-nowrap">
        <span className="text-sm text-muted-foreground">
          得分{" "}
          <span className={`${colorClass} font-mono font-medium`}>
            {sign}{delta.score_change}
          </span>
        </span>
      </div>
    );
  }

  if (items.length === 0) {
    return null;
  }

  return (
    <div className="flex items-center gap-4 bg-muted/50 border border-border rounded-lg px-4 py-3 overflow-x-auto">
      <span className="text-xs text-muted-foreground uppercase tracking-wider font-semibold whitespace-nowrap">
        自上次查看
      </span>
      <div className="w-px h-5 bg-border shrink-0" />
      {items.map((item, i) => (
        <div key={i} className="flex items-center gap-4">
          {item}
          {i < items.length - 1 && <div className="w-px h-5 bg-border shrink-0" />}
        </div>
      ))}
    </div>
  );
}
