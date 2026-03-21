import { useEffect, useState, useMemo } from "react"
import { useTranslation } from "react-i18next"
import { useNavigate } from "react-router-dom"
import type { OpportunityWithSnapshots } from "@/api/types"
import { trackingApi } from "@/api/endpoints"
import OpportunityWatchCard from "@/components/tracking/OpportunityWatchCard"
import { Radar, AlertTriangle, RefreshCw } from "lucide-react"
import { Skeleton } from "@/components/ui/skeleton"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"
import GuidedTour from "@/components/guided-tour/GuidedTour"
import { myOpportunitiesSteps } from "@/components/guided-tour/tour-configs"

type TrendFilter = "all" | "rising" | "stable" | "declining"

const FILTERS: TrendFilter[] = ["all", "rising", "stable", "declining"]

export default function MyOpportunities() {
  const { t } = useTranslation()
  const [opportunities, setOpportunities] = useState<OpportunityWithSnapshots[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)
  const [filter, setFilter] = useState<TrendFilter>("all")
  const navigate = useNavigate()

  const fetchData = () => {
    setLoading(true)
    setError(false)
    trackingApi
      .signals(100)
      .then(res => setOpportunities(res.data))
      .catch(() => setError(true))
      .finally(() => setLoading(false))
  }

  useEffect(() => { fetchData() }, [])

  const filtered = useMemo(() => {
    if (filter === "all") return opportunities
    return opportunities.filter(o => o.trend_direction === filter)
  }, [opportunities, filter])

  const trendCounts = useMemo(() => {
    const counts: Record<string, number> = { all: opportunities.length, rising: 0, stable: 0, declining: 0 }
    for (const o of opportunities) {
      const td = o.trend_direction || "new"
      if (td in counts) counts[td]++
    }
    return counts
  }, [opportunities])

  const risingCount = trendCounts.rising
  const newSignalCount = opportunities.filter(o => {
    if (!o.last_seen_at) return false
    return (Date.now() - new Date(o.last_seen_at).getTime()) / (1000 * 60 * 60 * 24) <= 3
  }).length

  if (loading) {
    return (
      <div className="space-y-4 p-6">
        <Skeleton className="h-8 w-80 rounded-xl" />
        <div className="space-y-3">
          {[1, 2, 3].map(i => <Skeleton key={i} className="h-32 rounded-2xl" />)}
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="flex flex-col items-center justify-center py-24 px-6 text-center">
        <AlertTriangle className="h-10 w-10 text-destructive mb-3" />
        <p className="text-sm text-muted-foreground mb-4">{t("common.somethingWentWrong")}</p>
        <Button variant="outline" size="sm" onClick={fetchData}>
          <RefreshCw className="h-3.5 w-3.5 mr-1.5" />
          {t("common.tryAgain")}
        </Button>
      </div>
    )
  }

  return (
    <div className="space-y-5 p-6">
      <div>
        <h1 className="text-xl font-bold text-foreground">{t("myOpportunities.title", "My Opportunities")}</h1>
        {opportunities.length > 0 && (
          <p className="text-sm text-muted-foreground mt-1">
            {t("myOpportunities.summary", {
              total: opportunities.length,
              rising: risingCount,
              new: newSignalCount,
              defaultValue: `Tracking ${opportunities.length} opportunities`,
            })}
          </p>
        )}
        {opportunities.length > 0 && (
          <div className="flex items-center gap-2 mt-3">
            {FILTERS.map(f => (
              <button
                key={f}
                type="button"
                onClick={() => setFilter(f)}
                className={cn(
                  "px-3 py-1 rounded-full text-xs font-medium transition-colors",
                  filter === f
                    ? "bg-primary text-primary-foreground"
                    : "bg-muted text-muted-foreground hover:bg-accent",
                )}
              >
                {t(`myOpportunities.filter.${f}`, f)} {trendCounts[f] ?? 0}
              </button>
            ))}
          </div>
        )}
      </div>

      {filtered.length > 0 ? (
        <div className="space-y-2" data-tour="my-opps-list">
          {filtered.map((opp, i) => (
            <div key={opp.id} {...(i === 0 ? { "data-tour": "my-opps-first-card" } : {})}>
              <OpportunityWatchCard
                opportunity={opp}
                onClick={() => navigate(`/my-opportunities/${opp.id}`)}
              />
            </div>
          ))}
        </div>
      ) : opportunities.length > 0 ? (
        <div className="text-center py-12 text-sm text-muted-foreground">
          {t("myOpportunities.noFilterResults", "No opportunities match this filter")}
        </div>
      ) : (
        <div className="text-center py-16" data-tour="my-opps-list">
          <Radar className="mx-auto h-16 w-16 text-muted-foreground/50 mb-4" />
          <h3 className="text-lg font-semibold text-foreground mb-1">{t("myOpportunities.empty.title", "No tracked opportunities yet")}</h3>
          <p className="text-sm text-muted-foreground max-w-sm mx-auto">{t("myOpportunities.empty.description", "Star opportunities in your daily briefing to track them here.")}</p>
        </div>
      )}

      <GuidedTour tourId="my-opportunities" steps={myOpportunitiesSteps} />
    </div>
  )
}
