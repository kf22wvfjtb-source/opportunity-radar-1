import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { Opportunity } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import PainTypeBadge from "@/components/PainTypeBadge";
import TrendBadge from "@/components/TrendBadge";
import { Star, Sparkles } from "lucide-react";

interface OpportunityCardProps {
  opportunity: Opportunity;
  onClick: () => void;
  onStatusUpdate?: (id: string, status: string) => void;
}

function scoreColor(score: number) {
  return score >= 70
    ? "text-green-500"
    : score >= 40
      ? "text-amber-500"
      : "text-destructive";
}

function scoreBg(score: number) {
  return score >= 70
    ? "bg-green-500/10"
    : score >= 40
      ? "bg-amber-500/10"
      : "bg-destructive/10";
}

export default function OpportunityCard({
  opportunity: opp,
  onClick,
  onStatusUpdate,
}: OpportunityCardProps) {
  const { t } = useTranslation();
  const [optimisticStatus, setOptimisticStatus] = useState<string | null>(null);

  const displayStatus = optimisticStatus ?? opp.status;
  const isStarred = displayStatus === "starred";
  const isSkipped = displayStatus === "skipped";
  const isActioned = displayStatus === "interested" || displayStatus === "dismissed";

  function handleStar(e: React.MouseEvent) {
    e.stopPropagation();
    if (!onStatusUpdate) return;
    const newStatus = isStarred ? "new" : "starred";
    setOptimisticStatus(newStatus);
    try {
      onStatusUpdate(opp.id, newStatus);
    } catch {
      setOptimisticStatus(null);
    }
  }

  function handleSkip(e: React.MouseEvent) {
    e.stopPropagation();
    if (!onStatusUpdate) return;
    const newStatus = isSkipped ? "new" : "skipped";
    setOptimisticStatus(newStatus);
    try {
      onStatusUpdate(opp.id, newStatus);
    } catch {
      setOptimisticStatus(null);
    }
  }

  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "w-full text-left rounded-2xl border bg-card p-5 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring transition-all duration-200",
        isStarred
          ? "border-amber-500/40 border-l-2 border-l-amber-500 hover:bg-accent/50 hover:shadow-sm"
          : isSkipped
            ? "border-border opacity-55 hover:opacity-75"
            : "border-border hover:bg-accent/50 hover:border-border/80 hover:shadow-sm",
      )}
    >
      {/* Top row: score + title */}
      <div className="flex items-start gap-4">
        <div
          className={cn(
            "flex items-center justify-center w-12 h-12 rounded-xl shrink-0",
            scoreBg(opp.overall_score),
          )}
        >
          <span
            className={cn(
              "text-base font-bold tabular-nums",
              scoreColor(opp.overall_score),
            )}
          >
            {opp.overall_score}
          </span>
        </div>

        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <h3 className="text-base font-semibold text-foreground leading-tight">
              {opp.title}
            </h3>
            {isActioned && (
              <Badge
                variant={displayStatus === "interested" ? "default" : "secondary"}
                className="text-[10px] px-1.5 py-0"
              >
                {displayStatus === "interested"
                  ? t("card.interested")
                  : t("card.dismissed")}
              </Badge>
            )}
          </div>
          <p className="text-sm text-muted-foreground mt-1 line-clamp-2 leading-relaxed">
            {opp.one_liner}
          </p>
        </div>
      </div>

      {/* Bottom row: badges */}
      <div className="flex items-center gap-1.5 mt-3 flex-wrap">
        <Badge variant="outline" className="text-[10px] rounded-lg">
          {t(`categories.${opp.category}`, { defaultValue: opp.category })}
        </Badge>
        <PainTypeBadge painType={opp.pain_type} />
        <TrendBadge direction={opp.trend_direction} />
        {opp.cross_platform_count > 1 && (
          <Badge variant="secondary" className="text-[10px] rounded-lg">
            {opp.cross_platform_count} {t("card.platforms")}
          </Badge>
        )}
      </div>

      {/* Preference match reason */}
      {opp.preference_match_reason && (
        <div className="flex items-center gap-1.5 mt-2 text-xs text-amber-500/80">
          <Sparkles className="size-3 shrink-0" />
          <span className="line-clamp-1">{opp.preference_match_reason}</span>
        </div>
      )}


      {/* Star / Skip action row */}
      {onStatusUpdate && (
        <div className="flex items-center gap-2 mt-3 pt-3 border-t border-border/50">
          <button
            type="button"
            onClick={handleStar}
            className={cn(
              "flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium transition-all duration-200",
              isStarred
                ? "text-amber-600 dark:text-amber-400 bg-amber-500/10"
                : "text-muted-foreground hover:text-foreground hover:bg-accent",
            )}
          >
            <Star
              className={cn(
                "w-3.5 h-3.5 transition-all duration-200",
                isStarred ? "fill-amber-500 text-amber-500" : "",
              )}
            />
            <span>{isStarred ? t("briefing.starred") : t("briefing.star")}</span>
          </button>
          <button
            type="button"
            onClick={handleSkip}
            className={cn(
              "flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-medium transition-all duration-200",
              isSkipped
                ? "text-muted-foreground bg-muted"
                : "text-muted-foreground hover:text-foreground hover:bg-accent",
            )}
          >
            <span>{isSkipped ? t("briefing.skipped") : t("briefing.skip")}</span>
          </button>
        </div>
      )}
    </button>
  );
}
