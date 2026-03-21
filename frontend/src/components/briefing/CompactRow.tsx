import { useTranslation } from "react-i18next";
import type { Opportunity } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

interface CompactRowProps {
  opportunity: Opportunity;
  onClick: () => void;
}

function scoreColor(score: number) {
  if (score >= 80) return "text-green-500";
  if (score >= 60) return "text-amber-500";
  return "text-destructive";
}

const TREND_ICONS: Record<string, string> = {
  new: "+",
  rising: "\u2191",
  stable: "\u2192",
  declining: "\u2193",
};

const TREND_COLORS: Record<string, string> = {
  new: "text-primary",
  rising: "text-green-500",
  stable: "text-muted-foreground",
  declining: "text-destructive",
};

export default function CompactRow({ opportunity: opp, onClick }: CompactRowProps) {
  const { t } = useTranslation();

  const trendIcon = opp.trend_direction
    ? TREND_ICONS[opp.trend_direction] ?? null
    : null;
  const trendColor = opp.trend_direction
    ? TREND_COLORS[opp.trend_direction] ?? "text-muted-foreground"
    : "";

  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "group w-full flex items-center gap-3 px-4 py-2.5 text-left",
        "rounded-lg",
        "transition-colors duration-150",
        "hover:bg-accent/50",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
      )}
    >
      {/* Score */}
      <span
        className={cn(
          "w-8 text-right text-sm font-semibold tabular-nums shrink-0",
          scoreColor(opp.overall_score),
        )}
      >
        {opp.overall_score}
      </span>

      {/* Title */}
      <span className="flex-1 min-w-0 text-sm text-foreground truncate" title={opp.title}>
        {opp.title}
      </span>

      {/* Category badge */}
      <Badge
        variant="outline"
        className="text-[10px] rounded-lg shrink-0 hidden sm:inline-flex"
      >
        {t(`categories.${opp.category}`, { defaultValue: opp.category })}
      </Badge>

      {/* Trend icon */}
      {trendIcon && (
        <span
          className={cn(
            "text-xs font-medium shrink-0 w-4 text-center",
            trendColor,
          )}
          title={opp.trend_direction ?? undefined}
        >
          {trendIcon}
        </span>
      )}
    </button>
  );
}
