import { useTranslation } from "react-i18next";
import type { Opportunity } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

interface HighlightCardProps {
  opportunity: Opportunity;
  onStatusUpdate: (id: string, status: string, reason?: string) => void;
  onViewDetails: () => void;
}

function scoreColor(score: number) {
  if (score >= 80) return "text-green-500";
  if (score >= 60) return "text-amber-500";
  return "text-destructive";
}

/** Render *text* as italic */
function renderHookText(text: string) {
  const parts = text.split(/(\*[^*]+\*)/g);
  return parts.map((part, i) => {
    if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
      return (
        <em key={i} className="not-italic font-medium text-foreground">
          {part.slice(1, -1)}
        </em>
      );
    }
    return <span key={i}>{part}</span>;
  });
}

export default function HighlightCard({
  opportunity: opp,
  onStatusUpdate,
  onViewDetails,
}: HighlightCardProps) {
  const { t } = useTranslation();

  const hookText = opp.signal_hook || opp.one_liner;
  const showMatchReason =
    opp.preference_match_score >= 7 && opp.preference_match_reason;

  return (
    <div className="border-l-[3px] border-l-primary pl-6 md:pl-8" data-tour="daily-highlight-card">
      {/* Title + Score */}
      <div className="flex items-start justify-between gap-6">
        <h2 className="text-xl font-bold text-foreground leading-tight">
          {opp.title}
        </h2>
        <span
          className={cn(
            "shrink-0 text-4xl font-bold tabular-nums",
            scoreColor(opp.overall_score),
          )}
        >
          {opp.overall_score}
        </span>
      </div>

      {/* Description */}
      <p className="mt-4 text-base text-foreground/80 leading-relaxed">
        {renderHookText(hookText)}
      </p>

      {/* Category + Match reason */}
      <div className="flex items-center gap-2.5 mt-4 flex-wrap">
        <Badge variant="outline" className="text-[10px] rounded-lg">
          {t(`categories.${opp.category}`, { defaultValue: opp.category })}
        </Badge>
        {showMatchReason && (
          <span
            className="text-sm text-primary/70 truncate"
            title={`${t("briefing.matchesYou")} · ${opp.preference_match_reason}`}
          >
            <span className="font-medium">{t("briefing.matchesYou")}</span>
            {" · "}
            {opp.preference_match_reason}
          </span>
        )}
      </div>

      {/* Action buttons */}
      <div className="flex items-center gap-2 mt-6 pt-5 border-t border-border/30" data-tour="daily-action-buttons">
        <Button
          size="sm"
          variant={opp.status === "starred" ? "default" : "outline"}
          onClick={() => onStatusUpdate(opp.id, "starred")}
          className="gap-1.5"
        >
          <svg
            className="size-3.5"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <polyline points="20 6 9 17 4 12" />
          </svg>
          {t("card.interested")}
        </Button>

        <Button
          size="sm"
          variant="ghost"
          onClick={() => onStatusUpdate(opp.id, "skipped")}
          className="text-muted-foreground"
        >
          {t("briefing.skip")}
        </Button>

        <div className="flex-1" />

        <Button
          size="sm"
          variant="ghost"
          onClick={onViewDetails}
          className="gap-1.5 text-muted-foreground hover:text-foreground"
        >
          {t("briefing.viewDetails")}
          <svg
            className="size-3.5"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M5 12h14M12 5l7 7-7 7" />
          </svg>
        </Button>
      </div>
    </div>
  );
}
