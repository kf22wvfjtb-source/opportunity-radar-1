import type { Opportunity } from "@/api/types";
import { cn } from "@/lib/utils";

interface EnhancedCardProps {
  opportunity: Opportunity;
  onClick: () => void;
  index?: number;
}

function scoreColor(score: number) {
  if (score >= 80) return "text-green-500/70";
  if (score >= 60) return "text-amber-500/70";
  return "text-destructive/70";
}

export default function EnhancedCard({
  opportunity: opp,
  onClick,
  index = 0,
}: EnhancedCardProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "group w-full text-left rounded-2xl overflow-hidden",
        "border border-border/60 bg-card",
        "shadow-sm shadow-black/5 dark:shadow-black/15",
        "transition-all duration-200 ease-out",
        "hover:border-border hover:bg-accent/30",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        "animate-[fadeInUp_0.5s_ease-out_both]",
      )}
      style={{
        animationDelay: `${index * 80}ms`,
      }}
    >
      <div className="p-5">
        {/* Title + Score */}
        <div className="flex items-start justify-between gap-4">
          <h3 className="text-base font-semibold text-foreground leading-tight line-clamp-2" title={opp.title}>
            {opp.title}
          </h3>
          <span
            className={cn(
              "shrink-0 text-xl font-bold tabular-nums",
              scoreColor(opp.overall_score),
            )}
          >
            {opp.overall_score}
          </span>
        </div>

        {/* One-liner */}
        <p
          className="text-sm text-muted-foreground mt-3 line-clamp-2 leading-relaxed"
          title={opp.one_liner}
        >
          {opp.one_liner}
        </p>
      </div>
    </button>
  );
}
