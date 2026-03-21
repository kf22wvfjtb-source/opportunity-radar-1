import { useState, useRef, useEffect, useCallback } from "react"
import { useTranslation } from "react-i18next"
import type { Opportunity } from "@/api/types"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"
import {
  Check, ExternalLink, Shield, Zap, Target,
  DollarSign, ChevronRight,
  AlertTriangle, BarChart3, Rocket,
} from "lucide-react"

interface Props {
  opportunity: Opportunity
  onStatusChange: (id: string, status: string) => void
}

const TLDR_EMOJI: Record<string, string> = {
  PAIN: "⚡",
  ACTION: "🎯",
  TIMING: "⏱",
  COMPETITION: "🛡",
  FEASIBILITY: "⚙️",
  MONETIZATION: "💰",
}

const VERDICT_LABELS: Record<string, string> = {
  strongly_recommended: "强烈推荐",
  recommended: "推荐",
  worth_exploring: "值得探索",
  cautiously_optimistic: "谨慎乐观",
  neutral: "中性",
  not_recommended: "不推荐",
  pass: "跳过",
}

const DIMENSION_CONFIG = [
  { key: "pain_score", label: "Pain", max: 25 },
  { key: "market_score", label: "Market", max: 15 },
  { key: "competition_score", label: "Competition", max: 10 },
  { key: "feasibility_score", label: "Feasibility", max: 15 },
  { key: "timing_score", label: "Timing", max: 10 },
  { key: "monetization_score", label: "Monetization", max: 10 },
  { key: "preference_match_score", label: "Fit", max: 15 },
] as const

export function OpportunityPreview({ opportunity: opp, onStatusChange }: Props) {
  const { t } = useTranslation()
  const isStarred = opp.status === "starred"

  return (
    <div className="h-full overflow-y-auto">
      <div className="p-8 space-y-8">

        {/* ===== HEADER ===== */}
        <div className="flex flex-col gap-3.5">
          <div className="flex items-start gap-4">
            <div className={cn(
              "w-14 h-14 rounded-lg border flex items-center justify-center text-2xl font-bold shrink-0",
              opp.overall_score >= 70
                ? "bg-green-500/12 border-green-500/25 text-green-500"
                : opp.overall_score >= 40
                  ? "bg-amber-500/10 border-amber-500/25 text-amber-500"
                  : "bg-red-400/10 border-red-400/25 text-red-400"
            )}>
              {opp.overall_score}
            </div>
            <div className="flex flex-col gap-1 flex-1">
              <div className="text-[11px] text-muted-foreground uppercase tracking-wide flex items-center gap-1.5">
                <span>{t(`categories.${opp.category}`, { defaultValue: opp.category })}</span>
                {opp.trend_direction && (
                  <>
                    <span>·</span>
                    <span>{opp.trend_direction === "rising" ? "↑ Rising" : opp.trend_direction === "declining" ? "↓ Declining" : "→ Stable"}</span>
                  </>
                )}
                {opp.confidence_level && (
                  <>
                    <span>·</span>
                    <span className="capitalize">{opp.confidence_level}</span>
                  </>
                )}
              </div>
              <h2 className="text-lg font-semibold text-foreground leading-snug">{opp.title}</h2>
            </div>
          </div>
          <p className="text-sm text-muted-foreground leading-relaxed">{opp.one_liner}</p>
          {opp.signal_hook && (
            <div className="rounded-r-lg bg-card border-l-2 border-border px-3.5 py-2.5">
              <p className="text-[13px] text-muted-foreground italic leading-relaxed">{opp.signal_hook}</p>
            </div>
          )}

          <div>
            <Button
              size="sm"
              variant={isStarred ? "secondary" : "outline"}
              onClick={() => onStatusChange(opp.id, isStarred ? "new" : "starred")}
              className={cn("gap-1.5", isStarred && "bg-green-500/15 text-green-400 hover:bg-green-500/25 border-green-500/30")}
            >
              <Check className={cn("h-3.5 w-3.5", isStarred && "text-green-400")} />
              {isStarred ? t("explore.detail.starred") : t("explore.detail.star")}
            </Button>
          </div>
        </div>

        {/* ===== PERSONAL MATCH (always visible if present) ===== */}
        {opp.preference_match_reason && (
          <div className="rounded-lg bg-card border border-border p-3.5">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground mb-1.5">{t("explore.detail.personalMatch")}</div>
            <p className="text-[13px] text-muted-foreground leading-relaxed">{opp.preference_match_reason}</p>
          </div>
        )}

        {/* ===== TLDR QUICK VIEW (always visible) ===== */}
        {opp.tldr && (
          <div className="space-y-2.5">
            {Object.entries(opp.tldr).filter(([, v]) => v).map(([key, value]) => (
              <div key={key}>
                <div className="text-[13px] font-medium text-foreground mb-0.5 flex items-center gap-1.5">
                  <span>{TLDR_EMOJI[key.toUpperCase()] ?? ""}</span>
                  <span className="uppercase">{key}</span>
                </div>
                <ClampText lines={2} className="text-[13px] text-muted-foreground leading-relaxed">{value}</ClampText>
              </div>
            ))}
          </div>
        )}

        {/* ===== SCORE DIMENSIONS (always visible) ===== */}
        <div className="space-y-2">
          {DIMENSION_CONFIG.map(({ key, label, max }) => {
            const score = opp[key as keyof Opportunity] as number
            if (score == null) return null
            const pct = Math.min((score / max) * 100, 100)
            const ratio = score / max
            const barColor = ratio >= 0.7 ? "bg-green-500" : ratio >= 0.4 ? "bg-amber-500" : "bg-red-400"
            const textColor = ratio >= 0.7 ? "text-green-500" : ratio >= 0.4 ? "text-amber-500" : "text-red-400"
            return (
              <div key={key} className="flex items-center gap-2.5">
                <span className="text-xs text-muted-foreground w-20 shrink-0">{label}</span>
                <div className="flex-1 h-1 bg-muted rounded-full overflow-hidden">
                  <div
                    className={cn("h-full rounded-full", barColor)}
                    style={{ width: `${pct}%` }}
                  />
                </div>
                <span className={cn("text-[11px] font-medium tabular-nums w-9 text-right", textColor)}>
                  {score}/{max}
                </span>
              </div>
            )
          })}
        </div>

        {/* ===== DIVIDER ===== */}
        <div className="h-px bg-border" />

        {/* ===== COLLAPSIBLE DEEP-DIVE SECTIONS ===== */}

        {/* Pain Analysis */}
        <Collapsible
          title={t("explore.detail.painAnalysis")}
          icon={Zap}
        >
          <ClampText className="text-sm text-muted-foreground leading-[1.7]">{opp.pain_description}</ClampText>
          <div className="flex flex-wrap gap-1.5">
            {opp.pain_type && <Badge variant="outline" className="text-[11px]">{opp.pain_type}</Badge>}
            {opp.pain_frequency && <Badge variant="outline" className="text-[11px]">{opp.pain_frequency}</Badge>}
            {opp.pain_severity && <Badge variant="outline" className="text-[11px]">{opp.pain_severity}</Badge>}
          </div>
          {/* User Voices inline */}
          {opp.user_voices && opp.user_voices.length > 0 && (
            <div className="space-y-2.5">
              {opp.user_voices.slice(0, 3).map((voice, i) => (
                <div key={i} className="border-l-2 border-border pl-3.5 py-1">
                  <p className="text-sm text-muted-foreground leading-relaxed italic">{voice.quote}</p>
                  {voice.source_url && (
                    <a href={voice.source_url} target="_blank" rel="noopener noreferrer" className="text-[11px] text-blue-400 hover:underline mt-1 inline-flex items-center gap-0.5">
                      <ExternalLink className="h-2.5 w-2.5" /> source
                    </a>
                  )}
                </div>
              ))}
            </div>
          )}
        </Collapsible>

        {/* Market */}
        {(opp.target_user || opp.market_size_hint || opp.market_assessment || opp.demand_evidence) && (
          <Collapsible
            title={t("explore.detail.marketAnalysis")}
            icon={BarChart3}
          >
            <div className="space-y-4">
              {(opp.target_user || opp.market_size_hint) && (
                <div className="flex flex-wrap gap-x-4 gap-y-1 text-[13px]">
                  {opp.target_user && <span><span className="text-foreground font-medium">{t("explore.detail.targetUser")}:</span> <span className="text-muted-foreground">{opp.target_user}</span></span>}
                  {opp.market_size_hint && <span><span className="text-foreground font-medium">{t("explore.detail.marketSize")}:</span> <span className="text-muted-foreground">{opp.market_size_hint}</span></span>}
                </div>
              )}
              {opp.market_assessment && <ClampText className="text-sm text-muted-foreground leading-[1.7]">{opp.market_assessment}</ClampText>}
              {opp.demand_evidence && (
                <div className="flex gap-2.5">
                  <MiniStat label={t("explore.detail.posts")} value={opp.demand_evidence.post_count} />
                  <MiniStat label={t("explore.detail.upvotes")} value={opp.demand_evidence.total_upvotes} />
                  <MiniStat label={t("explore.detail.comments")} value={opp.demand_evidence.total_comments} />
                </div>
              )}
            </div>
          </Collapsible>
        )}

        {/* Competitors */}
        {(opp.competitors?.length > 0 || opp.competitive_landscape) && (
          <Collapsible
            title={t("explore.detail.competitors")}
            icon={Shield}
          >
            {opp.competitive_landscape && (
              <ClampText className="text-sm text-muted-foreground leading-[1.7]">{t(`card.landscapeValues.${opp.competitive_landscape}`, { defaultValue: opp.competitive_landscape })}</ClampText>
            )}
            {opp.competitors && opp.competitors.length > 0 && (
              <div className="divide-y divide-border">
                {opp.competitors.slice(0, 5).map((comp, i) => (
                  <div key={i} className="py-3 first:pt-0 last:pb-0 space-y-1">
                    <div className="flex items-center gap-1.5">
                      {comp.url ? (
                        <a href={comp.url} target="_blank" rel="noopener noreferrer" className="text-sm font-semibold text-blue-400 hover:underline inline-flex items-center gap-1">
                          {comp.name}
                          <ExternalLink className="h-3 w-3" />
                        </a>
                      ) : (
                        <span className="text-sm font-semibold text-foreground">{comp.name}</span>
                      )}
                    </div>
                    {comp.what_they_do && <ClampText lines={2} className="text-[13px] text-muted-foreground leading-relaxed">{comp.what_they_do}</ClampText>}
                    {comp.gap && (
                      <div className="text-[13px] text-muted-foreground leading-relaxed">
                        <span className="text-foreground/70 font-medium">{t("explore.detail.gap")}: </span>{comp.gap}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
            {opp.differentiation_angle && (
              <div className="mt-2">
                <div className="text-[13px] text-foreground font-medium mb-0.5">{t("explore.detail.differentiationAngle")}</div>
                <ClampText lines={2} className="text-[13px] text-muted-foreground leading-relaxed">{opp.differentiation_angle}</ClampText>
              </div>
            )}
            {opp.moat_possibility && (
              <div className="mt-2">
                <div className="text-[13px] text-foreground font-medium mb-0.5">{t("explore.detail.moat")}</div>
                <ClampText lines={2} className="text-[13px] text-muted-foreground leading-relaxed">{opp.moat_possibility}</ClampText>
              </div>
            )}
          </Collapsible>
        )}

        {/* Feasibility */}
        {(opp.technical_complexity || opp.suggested_approach || opp.mvp_scope || opp.estimated_effort) && (
          <Collapsible
            title={t("explore.detail.feasibility")}
            icon={Target}
          >
            {(opp.technical_complexity || opp.estimated_effort) && (
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-[13px]">
                {opp.technical_complexity && <span><span className="text-foreground font-medium">{t("explore.detail.techComplexity")}:</span> <span className="text-muted-foreground">{opp.technical_complexity}</span></span>}
                {opp.estimated_effort && <span><span className="text-foreground font-medium">{t("explore.detail.estimatedEffort")}:</span> <span className="text-muted-foreground">{opp.estimated_effort}</span></span>}
              </div>
            )}
            {opp.suggested_approach && <ClampText className="text-sm text-muted-foreground leading-[1.7]">{opp.suggested_approach}</ClampText>}
            {opp.mvp_scope && <ClampText className="text-sm text-muted-foreground leading-[1.7]">{opp.mvp_scope}</ClampText>}
          </Collapsible>
        )}

        {/* Monetization */}
        {(opp.monetization_model || opp.monetization_strategy) && (
          <Collapsible
            title={t("explore.detail.monetization")}
            icon={DollarSign}
          >
            <div className="space-y-4">
              {opp.monetization_strategy ? (
                <>
                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-[13px]">
                    {opp.monetization_model && <span><span className="text-foreground font-medium">{t("explore.detail.monetizationModel")}:</span> <span className="text-muted-foreground">{opp.monetization_model}</span></span>}
                    {opp.monetization_strategy.pricing && <span><span className="text-foreground font-medium">{t("workspace.monetization.pricing")}:</span> <span className="text-muted-foreground">{opp.monetization_strategy.pricing}</span></span>}
                    {opp.monetization_strategy.revenue && <span><span className="text-foreground font-medium">{t("workspace.monetization.revenue")}:</span> <span className="text-muted-foreground">{opp.monetization_strategy.revenue}</span></span>}
                  </div>
                  {opp.monetization_strategy.why && (
                    <div className="border-l-2 border-border pl-3.5">
                      <div className="text-[13px] font-semibold text-foreground mb-1">{t("workspace.monetization.why")}</div>
                      <ClampText className="text-sm text-muted-foreground leading-[1.7]">{opp.monetization_strategy.why}</ClampText>
                      {opp.monetization_strategy.conversion && (
                        <ClampText className="text-sm text-muted-foreground leading-[1.7] mt-2">{opp.monetization_strategy.conversion}</ClampText>
                      )}
                    </div>
                  )}
                </>
              ) : (
                <>
                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-[13px]">
                    {opp.monetization_model && <span><span className="text-foreground font-medium">{t("explore.detail.monetizationModel")}:</span> <span className="text-muted-foreground">{opp.monetization_model}</span></span>}
                    {opp.pricing_reference && <span><span className="text-foreground font-medium">{t("explore.detail.pricingReference")}:</span> <span className="text-muted-foreground">{opp.pricing_reference}</span></span>}
                    {opp.revenue_potential && <span><span className="text-foreground font-medium">{t("explore.detail.revenuePotential")}:</span> <span className="text-muted-foreground">{opp.revenue_potential}</span></span>}
                  </div>
                  {(opp as unknown as Record<string, unknown>).willingness_to_pay && (
                    <ClampText className="text-sm text-muted-foreground leading-[1.7]">{String((opp as unknown as Record<string, unknown>).willingness_to_pay)}</ClampText>
                  )}
                </>
              )}
            </div>
          </Collapsible>
        )}

        {/* Action Plan */}
        {opp.action_plan && (
          <Collapsible
            title={t("explore.detail.actionPlan")}
            icon={Rocket}
          >
            <div className="space-y-3">
              {[
                { key: "first_move", label: t("explore.detail.firstMove"), num: "1" },
                { key: "validation_experiment", label: t("explore.detail.validationExperiment"), num: "2" },
                { key: "bird_in_hand", label: t("explore.detail.birdInHand"), num: "3" },
                { key: "affordable_loss", label: t("explore.detail.affordableLoss"), num: "4" },
              ].filter(({ key }) => opp.action_plan![key as keyof typeof opp.action_plan]).map(({ key, label, num }) => (
                <div key={key} className="flex gap-3 border-l-2 border-border pl-3.5">
                  <div className="text-sm font-bold text-muted-foreground/60 shrink-0 w-4">{num}</div>
                  <div className="flex-1 min-w-0">
                    <div className="text-sm font-semibold text-foreground mb-0.5">{label}</div>
                    <ClampText lines={2} className="text-[13px] text-muted-foreground leading-relaxed">
                      {opp.action_plan![key as keyof typeof opp.action_plan]}
                    </ClampText>
                  </div>
                </div>
              ))}
            </div>
          </Collapsible>
        )}

        {/* Risks & Barriers */}
        {(opp.key_risks || opp.barriers) && (
          <Collapsible title={t("explore.detail.risksBarriers")} icon={AlertTriangle}>
            <div className={cn(opp.key_risks && opp.barriers ? "grid grid-cols-2 gap-4" : "space-y-4")}>
              {opp.key_risks && (
                <div className="space-y-2">
                  <div className="text-[13px] font-semibold text-foreground">⚠ Key Risks</div>
                  <div className="border-l-2 border-border pl-3.5">
                    <ClampText lines={3} className="text-[13px] text-muted-foreground leading-relaxed">{opp.key_risks}</ClampText>
                  </div>
                </div>
              )}
              {opp.barriers && (
                <div className="space-y-2">
                  <div className="text-[13px] font-semibold text-foreground">🛡 Defensive Barriers</div>
                  <div className="border-l-2 border-border pl-3.5">
                    <ClampText lines={3} className="text-[13px] text-muted-foreground leading-relaxed">{opp.barriers}</ClampText>
                  </div>
                </div>
              )}
            </div>
          </Collapsible>
        )}

        {/* Scoring Reasoning */}
        {opp.scoring_reasoning && Object.keys(opp.scoring_reasoning).length > 0 && (
          <Collapsible title={t("explore.detail.scoringReasoning")}>
            <div className="space-y-3">
              {Object.entries(opp.scoring_reasoning).map(([dim, reason]) => (
                <div key={dim} className="border-l-2 border-border pl-3.5">
                  <div className="text-[13px] font-medium text-foreground mb-1">{dim}</div>
                  <ClampText lines={3} className="text-[13px] text-muted-foreground leading-relaxed">{reason}</ClampText>
                </div>
              ))}
            </div>
          </Collapsible>
        )}

        {/* Data & Tracking footer */}
        {(opp.data_signals || opp.source_platforms || opp.first_seen_at || opp.occurrence_count > 1) && (
          <div className="space-y-1.5 text-xs text-muted-foreground">
            {opp.source_platforms && Object.keys(opp.source_platforms).length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5">
                {Object.entries(opp.source_platforms).map(([platform, count]) => (
                  <span key={platform} className="inline-flex items-center px-2 py-0.5 rounded border border-border text-muted-foreground text-[11px]">
                    {platform} <span className="ml-1 text-foreground/50">{count}</span>
                  </span>
                ))}
              </div>
            )}
            <div className="flex flex-wrap items-center gap-x-3">
              {opp.data_signals && (
                <>
                  <span>{opp.data_signals.post_count} {t("explore.detail.posts").toLowerCase()} · {opp.data_signals.total_upvotes} {t("explore.detail.upvotes").toLowerCase()}</span>
                  {opp.data_signals.has_willingness_to_pay && <span className="text-green-500">💰 {t("explore.detail.paySignal")}</span>}
                </>
              )}
              {opp.first_seen_at && <span>{t("explore.detail.firstSeen")} {new Date(opp.first_seen_at).toLocaleDateString()}</span>}
              {opp.occurrence_count > 1 && <span>{opp.occurrence_count}× {t("explore.detail.occurrences").toLowerCase()}</span>}
            </div>
          </div>
        )}

        {/* Verdict */}
        {opp.verdict && (() => {
          const parts = opp.verdict.split(" — ")
          const raw = parts.length > 1 ? parts[0].trim() : null
          const body = parts.length > 1 ? parts.slice(1).join(" — ") : opp.verdict
          const label = raw ? (VERDICT_LABELS[raw] ?? raw.replace(/_/g, " ")) : null
          return (
            <div className="rounded-lg bg-muted p-4">
              {label && <div className="text-[13px] font-semibold text-foreground mb-1">{label}</div>}
              <p className="text-sm text-muted-foreground leading-relaxed">{body}</p>
            </div>
          )
        })()}
      </div>
    </div>
  )
}

// --- Sub-components ---

function Collapsible({
  title, icon: Icon, children,
}: {
  title: string
  icon?: React.ComponentType<{ className?: string }>
  children: React.ReactNode
}) {
  const [open, setOpen] = useState(false)
  return (
    <div>
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-center gap-2.5 pb-2.5 border-b border-border text-left"
      >
        <ChevronRight className={cn("h-3.5 w-3.5 text-muted-foreground transition-transform", open && "rotate-90")} />
        {Icon && <Icon className="h-4 w-4 text-muted-foreground" />}
        <span className="text-sm font-semibold text-foreground">{title}</span>
      </button>
      {open && <div className="pt-4 space-y-4">{children}</div>}
    </div>
  )
}

function MiniStat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="flex-1 rounded-lg bg-card border border-border p-3.5 text-center">
      <div className="text-lg font-bold text-foreground">{value}</div>
      <div className="text-[10px] text-muted-foreground mt-0.5">{label}</div>
    </div>
  )
}

function ClampText({
  lines = 3, className, children,
}: {
  lines?: number
  className?: string
  children: React.ReactNode
}) {
  const ref = useRef<HTMLDivElement>(null)
  const [clamped, setClamped] = useState(true)
  const [overflows, setOverflows] = useState(false)

  const checkOverflow = useCallback(() => {
    const el = ref.current
    if (!el) return
    setOverflows(el.scrollHeight > el.clientHeight + 2)
  }, [])

  useEffect(() => {
    checkOverflow()
  }, [checkOverflow, children])

  return (
    <div>
      <div
        ref={ref}
        className={cn(className)}
        style={clamped ? {
          display: "-webkit-box",
          WebkitBoxOrient: "vertical" as const,
          WebkitLineClamp: lines,
          overflow: "hidden",
        } : undefined}
      >
        {children}
      </div>
      {overflows && (
        <button
          onClick={() => {
            setClamped(v => !v)
            // re-check overflow after expanding won't matter; after collapsing, re-measure
            if (!clamped) {
              requestAnimationFrame(() => checkOverflow())
            }
          }}
          className="text-xs text-blue-400 hover:underline mt-1 border-none bg-transparent p-0 cursor-pointer"
        >
          {clamped ? "展开全文 ↓" : "收起 ↑"}
        </button>
      )}
    </div>
  )
}
