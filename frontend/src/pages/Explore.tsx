import { useCallback, useEffect, useRef, useState } from "react"
import { useTranslation } from "react-i18next"
import type { Opportunity } from "@/api/types"
import { opportunityApi } from "@/api/endpoints"
import { useDebounce } from "@/hooks/use-debounce"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { cn } from "@/lib/utils"
import GuidedTour from "@/components/guided-tour/GuidedTour"
import { exploreSteps } from "@/components/guided-tour/tour-configs"
import { Search, Check, Sparkles, ArrowUpDown, AlertTriangle, RefreshCw } from "lucide-react"
import { Button } from "@/components/ui/button"
import { OpportunityPreview } from "@/components/explore/OpportunityPreview"

const PAGE_SIZE = 30

type SortOption = "overall_score" | "created_at" | "trend" | "preference_match_score"

export default function Explore() {
  const { t } = useTranslation()
  const [query, setQuery] = useState("")
  const debouncedQuery = useDebounce(query, 300)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [categories, setCategories] = useState<string[]>([])
  const [activeCategory, setActiveCategory] = useState<string | null>(null)
  const [sortBy, setSortBy] = useState<SortOption>("overall_score")
  const [items, setItems] = useState<(Opportunity & { similarity_score?: number; is_recommendation?: boolean })[]>([])
  const [total, setTotal] = useState(0)
  const [hasMore, setHasMore] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(false)
  const [loadingMore, setLoadingMore] = useState(false)

  const searchRef = useRef<HTMLInputElement>(null)
  const sentinelRef = useRef<HTMLDivElement>(null)
  const listRef = useRef<HTMLDivElement>(null)

  // Load categories on mount
  useEffect(() => {
    opportunityApi.categories().then(r => setCategories(r.data)).catch(() => {})
  }, [])

  // Fetch results on search/filter change
  useEffect(() => {
    setLoading(true)
    setError(false)
    const params = {
      q: debouncedQuery || undefined,
      category: activeCategory || undefined,
      sort_by: debouncedQuery ? "relevance" : sortBy,
      limit: PAGE_SIZE,
      offset: 0,
    }
    opportunityApi.search(params).then(r => {
      setItems(r.data.items)
      setTotal(r.data.total)
      setHasMore(r.data.has_more)
      if (r.data.items.length > 0) setSelectedId(r.data.items[0].id)
      else setSelectedId(null)
    }).catch(() => setError(true)).finally(() => setLoading(false))
  }, [debouncedQuery, activeCategory, sortBy])

  // Load more (infinite scroll)
  const loadMore = useCallback(() => {
    if (loadingMore || !hasMore) return
    setLoadingMore(true)
    const params = {
      q: debouncedQuery || undefined,
      category: activeCategory || undefined,
      sort_by: debouncedQuery ? "relevance" : sortBy,
      limit: PAGE_SIZE,
      offset: items.length,
    }
    opportunityApi.search(params).then(r => {
      setItems(prev => [...prev, ...r.data.items])
      setHasMore(r.data.has_more)
    }).catch(() => {}).finally(() => setLoadingMore(false))
  }, [loadingMore, hasMore, debouncedQuery, activeCategory, sortBy, items.length])

  // IntersectionObserver for infinite scroll
  useEffect(() => {
    const sentinel = sentinelRef.current
    if (!sentinel) return
    const observer = new IntersectionObserver(
      entries => { if (entries[0].isIntersecting) loadMore() },
      { threshold: 0.1 }
    )
    observer.observe(sentinel)
    return () => observer.disconnect()
  }, [loadMore])

  // Status change handler
  const handleStatusChange = useCallback((id: string, status: string) => {
    opportunityApi.updateStatus(id, status).then(r => {
      setItems(prev => prev.map(item => item.id === id ? { ...item, ...r.data } : item))
    }).catch(() => {})
  }, [])

  // Keyboard navigation
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.key === "/" && document.activeElement?.tagName !== "INPUT") {
        e.preventDefault()
        searchRef.current?.focus()
        return
      }
      if (e.key === "Escape") {
        setQuery("")
        searchRef.current?.blur()
        return
      }
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault()
        const idx = items.findIndex(o => o.id === selectedId)
        const next = e.key === "ArrowDown"
          ? Math.min(idx + 1, items.length - 1)
          : Math.max(idx - 1, 0)
        const nextItem = items[next]
        if (nextItem) {
          setSelectedId(nextItem.id)
          document.querySelector(`[data-opp-id="${nextItem.id}"]`)
            ?.scrollIntoView({ block: "nearest" })
        }
        return
      }
      if (e.key === "Enter" && selectedId && document.activeElement?.tagName !== "INPUT") {
        const item = items.find(o => o.id === selectedId)
        if (item) {
          const newStatus = item.status === "starred" ? "new" : "starred"
          handleStatusChange(selectedId, newStatus)
        }
      }
    }
    window.addEventListener("keydown", handler)
    return () => window.removeEventListener("keydown", handler)
  }, [items, selectedId, handleStatusChange])

  const selectedItem = items.find(o => o.id === selectedId)

  // Split items into regular results and recommendations
  const regularItems = items.filter(i => !i.is_recommendation)
  const recommendedItems = items.filter(i => i.is_recommendation)

  return (
    <div className="-m-6 flex h-[calc(100vh-3rem)] overflow-hidden">
      {/* Left Panel — List */}
      <div className="w-[480px] min-w-[360px] max-w-[560px] flex flex-col border-r border-border">
        {/* Search + Filters */}
        <div className="p-4 space-y-3 border-b border-border shrink-0" data-tour="explore-search">
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              ref={searchRef}
              placeholder={t("explore.searchPlaceholder")}
              value={query}
              onChange={e => setQuery(e.target.value)}
              className="pl-9 h-9 text-sm"
            />
          </div>

          <div className="flex items-center gap-2">
            <div className="flex-1 flex items-center gap-1.5 overflow-x-auto no-scrollbar">
              <Badge
                variant={activeCategory === null ? "default" : "outline"}
                className="cursor-pointer shrink-0 text-xs"
                onClick={() => setActiveCategory(null)}
              >
                {t("explore.filters.all")}
              </Badge>
              {categories.map(cat => (
                <Badge
                  key={cat}
                  variant={activeCategory === cat ? "default" : "outline"}
                  className="cursor-pointer shrink-0 text-xs"
                  onClick={() => setActiveCategory(activeCategory === cat ? null : cat)}
                >
                  {t(`categories.${cat}`, { defaultValue: cat })}
                </Badge>
              ))}
            </div>

            <Select value={sortBy} onValueChange={v => setSortBy(v as SortOption)}>
              <SelectTrigger className="w-[140px] h-8 text-xs shrink-0">
                <ArrowUpDown className="h-3 w-3 mr-1" />
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="overall_score">{t("explore.filters.sortByScore")}</SelectItem>
                <SelectItem value="created_at">{t("explore.filters.sortByDate")}</SelectItem>
                <SelectItem value="preference_match_score">{t("explore.filters.sortByMatch")}</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>

        {/* Result count */}
        {!loading && (
          <div className="px-4 py-2 text-xs text-muted-foreground border-b border-border shrink-0">
            {debouncedQuery
              ? t("explore.results", { count: total })
              : t("explore.resultCount", { count: total })
            }
          </div>
        )}

        {/* List */}
        <div className="flex-1 overflow-y-auto" ref={listRef} data-tour="explore-results">
          {error ? (
            <div className="flex flex-col items-center justify-center py-16 px-6 text-center">
              <AlertTriangle className="h-8 w-8 text-destructive mb-3" />
              <p className="text-sm text-muted-foreground mb-4">{t("common.somethingWentWrong")}</p>
              <Button variant="outline" size="sm" onClick={() => { setError(false); setLoading(true); opportunityApi.search({ limit: PAGE_SIZE, offset: 0 }).then(r => { setItems(r.data.items); setTotal(r.data.total); setHasMore(r.data.has_more); if (r.data.items.length > 0) setSelectedId(r.data.items[0].id) }).catch(() => setError(true)).finally(() => setLoading(false)) }}>
                <RefreshCw className="h-3.5 w-3.5 mr-1.5" />
                {t("common.tryAgain")}
              </Button>
            </div>
          ) : loading ? (
            <div className="p-3 space-y-1">
              {Array.from({ length: 8 }).map((_, i) => (
                <div key={i} className="flex items-center gap-3 px-3 py-2.5">
                  <Skeleton className="h-8 w-8 rounded" />
                  <div className="flex-1 space-y-1.5">
                    <Skeleton className="h-4 w-3/4" />
                    <Skeleton className="h-3 w-1/2" />
                  </div>
                </div>
              ))}
            </div>
          ) : items.length === 0 ? (
            <div className="text-center py-16 px-6">
              <Search className="mx-auto h-10 w-10 text-muted-foreground/40 mb-3" />
              <p className="text-sm text-muted-foreground">
                {debouncedQuery
                  ? t("explore.empty.noResults", { query: debouncedQuery })
                  : t("explore.empty.noOpportunities")
                }
              </p>
            </div>
          ) : (
            <div className="p-1">
              {regularItems.map(opp => (
                <OpportunityRow
                  key={opp.id}
                  opportunity={opp}
                  isSelected={opp.id === selectedId}
                  onClick={() => setSelectedId(opp.id)}
                />
              ))}

              {recommendedItems.length > 0 && (
                <div className="flex items-center gap-2 px-4 py-3 text-xs text-muted-foreground">
                  <Sparkles className="h-3 w-3" />
                  <span>{t("explore.recommendations")}</span>
                  <div className="flex-1 h-px bg-border" />
                </div>
              )}

              {recommendedItems.map(opp => (
                <OpportunityRow
                  key={opp.id}
                  opportunity={opp}
                  isSelected={opp.id === selectedId}
                  onClick={() => setSelectedId(opp.id)}
                />
              ))}

              <div ref={sentinelRef} className="h-4" />
              {loadingMore && (
                <div className="flex justify-center py-3">
                  <span className="text-xs text-muted-foreground">{t("explore.loading")}</span>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Right Panel — Detail */}
      <div className="flex-1 min-w-0 overflow-hidden">
        {selectedItem ? (
          <OpportunityPreview
            key={selectedItem.id}
            opportunity={selectedItem}
            onStatusChange={handleStatusChange}
          />
        ) : (
          <div className="flex flex-col items-center justify-center h-full text-muted-foreground">
            <Search className="h-12 w-12 mb-4 opacity-30" />
            <p className="text-sm">{t("explore.detail.empty")}</p>
            <p className="text-xs mt-1 opacity-60">{t("explore.detail.emptyHint")}</p>
          </div>
        )}
      </div>

      <GuidedTour tourId="explore" steps={exploreSteps} />
    </div>
  )
}

// --- Compact opportunity row ---
function OpportunityRow({
  opportunity: opp,
  isSelected,
  onClick,
}: {
  opportunity: Opportunity & { similarity_score?: number }
  isSelected: boolean
  onClick: () => void
}) {
  const scoreColor = opp.overall_score >= 70
    ? "text-green-500"
    : opp.overall_score >= 40
      ? "text-amber-500"
      : "text-red-400"

  const statusBadge = opp.status === "starred"
    ? <Check className="h-3 w-3 text-green-500 shrink-0" />
    : null

  const trendIcon = opp.trend_direction === "rising"
    ? "↑"
    : opp.trend_direction === "declining"
      ? "↓"
      : null

  return (
    <div
      data-opp-id={opp.id}
      onClick={onClick}
      title={opp.title}
      className={cn(
        "flex gap-3 px-3 py-2.5 mx-1 rounded-lg cursor-pointer transition-all duration-150",
        "border border-transparent",
        isSelected
          ? "bg-accent border-border shadow-sm border-l-2 border-l-primary"
          : "hover:bg-accent/60 hover:border-border/60 hover:shadow-xs",
      )}
    >
      <span className={cn("text-sm font-bold tabular-nums w-8 text-center shrink-0 pt-0.5", scoreColor)}>
        {opp.overall_score}
      </span>

      <div className="flex-1 min-w-0">
        <div className="flex items-start gap-1.5">
          {statusBadge && <span className="pt-0.5">{statusBadge}</span>}
          <span className="text-sm font-medium text-foreground line-clamp-2 leading-snug">{opp.title}</span>
          {trendIcon && (
            <span className={cn(
              "text-xs shrink-0 pt-0.5",
              opp.trend_direction === "rising" ? "text-green-500" : "text-red-400"
            )}>
              {trendIcon}
            </span>
          )}
        </div>
        <span className="text-xs text-muted-foreground line-clamp-1 mt-1">{opp.one_liner}</span>
      </div>
    </div>
  )
}
