import { useTranslation } from "react-i18next"
import type { OpportunityWithSnapshots } from "@/api/types"
import MiniSparkline from "./MiniSparkline"
import { cn } from "@/lib/utils"

interface OpportunityWatchCardProps {
  opportunity: OpportunityWithSnapshots
  onClick: () => void
}

function TrendIcon({ trend }: { trend: string }) {
  switch (trend) {
    case "rising":
      return <svg width="12" height="10" viewBox="0 0 12 10" className="shrink-0"><polyline points="1,8 6,3 8,5 11,1" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" /></svg>
    case "declining":
      return <svg width="12" height="10" viewBox="0 0 12 10" className="shrink-0"><polyline points="1,1 4,5 7,3 11,8" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" /></svg>
    case "stable":
      return <svg width="12" height="8" viewBox="0 0 12 8" className="shrink-0"><line x1="1" y1="4" x2="11" y2="4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" /></svg>
    default:
      return <svg width="8" height="8" viewBox="0 0 8 8" className="shrink-0"><circle cx="4" cy="4" r="2.5" fill="currentColor" /></svg>
  }
}

function formatFirstSeen(firstSeenAt: string | null, t: (key: string, opts?: Record<string, unknown>) => string): string | null {
  if (!firstSeenAt) return null
  const days = Math.floor((Date.now() - new Date(firstSeenAt).getTime()) / (1000 * 60 * 60 * 24))
  if (days === 0) return t("tracking.today", { defaultValue: "今天" })
  return t("tracking.daysAgo", { days, defaultValue: `${days} 天前` })
}

function relevanceLabel(type: string | null | undefined, t: (key: string, opts?: Record<string, unknown>) => string): string | null {
  switch (type) {
    case "core_match": return t("tracking.relevance.coreMatch", { defaultValue: "核心匹配" })
    case "adjacent": return t("tracking.relevance.adjacent", { defaultValue: "相邻领域" })
    case "discovery": return t("tracking.relevance.discovery", { defaultValue: "探索发现" })
    default: return null
  }
}

export default function OpportunityWatchCard({ opportunity: opp, onClick }: OpportunityWatchCardProps) {
  const { t } = useTranslation()
  const trend = opp.trend_direction || "new"
  const score = Math.round(opp.overall_score ?? 0)
  const firstSeen = formatFirstSeen(opp.first_seen_at, t)
  const hasSparkline = (opp.recent_snapshots || []).length >= 2
  const matchLabel = relevanceLabel(opp.relevance_type, t)

  return (
    <button
      type="button"
      onClick={onClick}
      className="w-full text-left rounded-xl border border-border/60 bg-card/80 px-4 py-3 cursor-pointer hover:bg-accent/50 hover:border-border hover:shadow-sm transition-all duration-150"
    >
      <div className="flex items-start gap-3">
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <h3 className="text-[13px] font-semibold text-foreground truncate">{opp.title}</h3>
            <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-muted text-muted-foreground text-[10px] font-medium shrink-0 leading-none">
              <TrendIcon trend={trend} />
              {t(`myOpportunities.filter.${trend}`, trend)}
            </span>
          </div>
          <p className="text-xs text-muted-foreground truncate mt-1">{opp.one_liner}</p>
          <div className="flex items-center justify-between mt-2">
            <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground/60 min-w-0 overflow-hidden">
              {matchLabel && (
                <>
                  <span className="text-muted-foreground/80 shrink-0">{matchLabel}</span>
                  <span className="shrink-0">&middot;</span>
                </>
              )}
              {opp.category && (
                <>
                  <span className="shrink-0">{t(`categories.${opp.category}`, { defaultValue: opp.category })}</span>
                  <span className="shrink-0">&middot;</span>
                </>
              )}
              <span className="shrink-0">{opp.occurrence_count} {t("tracking.occurrenceUnit", { defaultValue: "次" })} / {opp.cross_platform_count} {t("tracking.platformUnit", { defaultValue: "平台" })}</span>
              {firstSeen && (
                <>
                  <span className="shrink-0">&middot;</span>
                  <span className="shrink-0">{firstSeen}</span>
                </>
              )}
            </div>
            {hasSparkline && <MiniSparkline snapshots={opp.recent_snapshots || []} />}
          </div>
        </div>
        <div className="flex items-center justify-center w-10 h-10 rounded-lg bg-muted shrink-0">
          <span className={cn(
            "text-sm font-bold tabular-nums",
            score >= 70 ? "text-green-500" : score >= 50 ? "text-amber-500" : "text-destructive",
          )}>
            {score}
          </span>
        </div>
      </div>
    </button>
  )
}
