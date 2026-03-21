import { useState, useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import type { Opportunity, OpportunitySnapshot } from "@/api/types";
import { interactionApi, opportunityApi } from "@/api/endpoints";
import TrendChart from "@/components/tracking/TrendChart";
import RecentSignals from "@/components/tracking/RecentSignals";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import PainTypeBadge from "@/components/PainTypeBadge";
import TrendBadge from "@/components/TrendBadge";
import PlatformTag from "@/components/PlatformTag";

interface OpportunityDetailProps {
  opportunity: Opportunity;
  onStatusUpdate: (id: string, status: string, reason?: string) => void;
  onClose: () => void;
}

/* ───── helpers ───── */

function scoreColor(score: number, max: number = 10) {
  const pct = (score / max) * 100;
  return pct >= 70
    ? "text-green-500"
    : pct >= 40
      ? "text-amber-500"
      : "text-destructive";
}

function scoreBgColor(score: number, max: number = 10) {
  const pct = (score / max) * 100;
  return pct >= 70
    ? "bg-green-500"
    : pct >= 40
      ? "bg-amber-500"
      : "bg-destructive";
}

function overallScoreColor(score: number) {
  return score >= 70
    ? "text-green-500"
    : score >= 40
      ? "text-amber-500"
      : "text-destructive";
}

function overallScoreBg(score: number) {
  return score >= 70
    ? "bg-green-500/10"
    : score >= 40
      ? "bg-amber-500/10"
      : "bg-destructive/10";
}

function ScoreMiniBar({
  label,
  score,
  max = 10,
}: {
  label: string;
  score: number;
  max?: number;
}) {
  const pct = Math.min((score / max) * 100, 100);
  return (
    <div className="flex items-center gap-2">
      <span className="text-xs text-muted-foreground w-28 shrink-0 truncate">
        {label}
      </span>
      <div className="flex-1 h-1.5 bg-muted rounded-full overflow-hidden">
        <div
          className={cn("h-full rounded-full transition-all", scoreBgColor(score, max))}
          style={{ width: `${pct}%` }}
        />
      </div>
      <span
        className={cn("text-xs font-semibold w-10 text-right tabular-nums", scoreColor(score, max))}
      >
        {score}/{max}
      </span>
    </div>
  );
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return (
    <h4 className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-2">
      {children}
    </h4>
  );
}

function DescRow({ label, value }: { label: string; value: string }) {
  if (!value) return null;
  return (
    <div className="flex gap-2 text-sm">
      <dt className="text-muted-foreground shrink-0">{label}:</dt>
      <dd className="text-foreground">{value}</dd>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="bg-background rounded-md px-3 py-2">
      <p className="text-[10px] text-muted-foreground uppercase tracking-wide">
        {label}
      </p>
      <p className="text-sm font-semibold text-foreground mt-0.5">{value}</p>
    </div>
  );
}

/* ───── main component ───── */

export default function OpportunityDetail({
  opportunity: opp,
  onStatusUpdate,
}: OpportunityDetailProps) {
  const { t } = useTranslation();
  const [showReasonInput, setShowReasonInput] = useState<
    "starred" | "skipped" | null
  >(null);
  const [reason, setReason] = useState("");

  // --- Implicit interaction tracking ---
  const dwellTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const trackedRef = useRef({ view: false, dwell: false });

  useEffect(() => {
    // Track view on mount
    if (!trackedRef.current.view) {
      trackedRef.current.view = true;
      interactionApi.record({
        opportunity_id: opp.id,
        action: "view",
      }).catch(() => {}); // fire-and-forget
    }

    // Track dwell after 30 seconds
    dwellTimerRef.current = setTimeout(() => {
      if (!trackedRef.current.dwell) {
        trackedRef.current.dwell = true;
        interactionApi.record({
          opportunity_id: opp.id,
          action: "dwell",
          metadata: { duration_ms: 30000 },
        }).catch(() => {});
      }
    }, 30000);

    return () => {
      if (dwellTimerRef.current) clearTimeout(dwellTimerRef.current);
    };
  }, [opp.id]);

  const [trendData, setTrendData] = useState<OpportunitySnapshot[]>([])

  useEffect(() => {
    opportunityApi.getTrend(opp.id).then(res => setTrendData(res.data)).catch(() => {})
  }, [opp.id])

  function handleAction(status: "starred" | "skipped") {
    if (status === "starred") {
      if (showReasonInput === "starred") {
        onStatusUpdate(opp.id, status, reason || undefined);
        setShowReasonInput(null);
        setReason("");
      } else {
        setShowReasonInput("starred");
        setReason("");
      }
    }
  }

  const isActioned = opp.status === "starred" || opp.status === "skipped";

  return (
    <div className="bg-card overflow-y-auto max-h-[80vh]">
      <div className="p-6 space-y-5">
          {/* 1. Header */}
          <div>
            <div className="flex items-start gap-3">
              <div
                className={cn(
                  "flex items-center justify-center w-12 h-12 rounded-lg shrink-0",
                  overallScoreBg(opp.overall_score),
                )}
              >
                <span
                  className={cn(
                    "text-lg font-bold tabular-nums",
                    overallScoreColor(opp.overall_score),
                  )}
                >
                  {opp.overall_score}
                </span>
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <h2 className="text-base font-semibold text-foreground leading-tight">
                    {opp.title}
                  </h2>
                  {isActioned && (
                    <Badge
                      variant={
                        opp.status === "starred" ? "default" : "secondary"
                      }
                      className="text-[10px]"
                    >
                      {opp.status}
                    </Badge>
                  )}
                </div>
                <p className="text-sm text-muted-foreground mt-0.5 leading-snug">
                  {opp.one_liner}
                </p>
              </div>
            </div>
          </div>

          {/* 2. Badges row */}
          <div className="flex items-center gap-1.5 flex-wrap">
            <Badge variant="outline" className="text-[10px]">
              {t(`categories.${opp.category}`, { defaultValue: opp.category })}
            </Badge>
            <PainTypeBadge painType={opp.pain_type} />
            <TrendBadge direction={opp.trend_direction} />
            {opp.estimated_effort && (
              <EffortBadge effort={opp.estimated_effort} />
            )}
            {opp.pain_severity && (
              <SeverityBadge severity={opp.pain_severity} />
            )}
            {opp.source_platforms &&
              Object.keys(opp.source_platforms).map((p) => (
                <PlatformTag key={p} platform={p} />
              ))}
            {opp.confidence_level && (
              <Badge variant="outline" className={cn("text-[10px]",
                opp.confidence_level === "high" ? "border-green-500/50 text-green-500" :
                opp.confidence_level === "medium" ? "border-amber-500/50 text-amber-500" :
                "border-muted-foreground/50 text-muted-foreground"
              )}>
                {t(`card.confidence${opp.confidence_level.charAt(0).toUpperCase()}${opp.confidence_level.slice(1)}`, { defaultValue: `${opp.confidence_level} confidence` })}
              </Badge>
            )}
          </div>

          {/* 3. Verdict */}
          {opp.verdict && (
            <div className="border-l-2 border-primary pl-3 py-1">
              <p className="text-sm text-foreground italic leading-relaxed">
                {opp.verdict}
              </p>
            </div>
          )}

          <Separator />

          {/* 4. Pain Point */}
          <div>
            <SectionTitle>{t("card.painPoint")}</SectionTitle>
            <p className="text-sm text-foreground leading-relaxed">
              {opp.pain_description}
            </p>

            {opp.user_voices?.length > 0 && (
              <div className="mt-3 space-y-2">
                <p className="text-[10px] font-medium text-muted-foreground uppercase tracking-wide">
                  {t("card.userVoices")}
                </p>
                {opp.user_voices.map((voice, i) => (
                  <blockquote
                    key={i}
                    className={cn(
                      "border-l-2 pl-3 text-sm italic text-muted-foreground",
                      voice.verified ? "border-emerald-500/50" : "border-border/50 opacity-70"
                    )}
                  >
                    <p>"{voice.quote}"</p>
                    <div className="mt-1 flex items-center gap-2 text-xs not-italic">
                      {voice.verified && (
                        <span className="text-emerald-500" title={t('opportunity.verifiedQuote', 'Verified from source')}>&#10003;</span>
                      )}
                      {voice.source_url && (
                        <a
                          href={voice.source_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-primary/70 hover:text-primary underline"
                          onClick={(e) => {
                            e.stopPropagation();
                            interactionApi.record({
                              opportunity_id: opp.id,
                              action: "click_source",
                              metadata: { source_url: voice.source_url },
                            }).catch(() => {});
                          }}
                        >
                          {t('opportunity.viewSource', 'source')}
                        </a>
                      )}
                      {voice.verified === false && (
                        <span className="text-muted-foreground/50">{t('opportunity.mayBeParaphrased', 'may be paraphrased')}</span>
                      )}
                    </div>
                  </blockquote>
                ))}
              </div>
            )}

            <div className="flex items-center gap-4 mt-2 flex-wrap">
              <span className="text-xs text-muted-foreground">
                {t("card.frequency")}{" "}
                <span className="font-medium text-foreground">
                  {opp.pain_frequency}
                </span>
              </span>
              <span className="text-xs text-muted-foreground">
                {t("card.severity")}{" "}
                <span className="font-medium text-foreground">
                  {opp.pain_severity}
                </span>
              </span>
              {opp.occurrence_count > 1 && (
                <span className="text-xs text-muted-foreground">
                  {t("card.seen")}{" "}
                  <span className="font-medium text-foreground">
                    {opp.occurrence_count} {t("card.times")}
                  </span>
                </span>
              )}
              {opp.first_seen_at && (
                <span className="text-xs text-muted-foreground">
                  {t("card.firstSeen")}{" "}
                  <span className="font-medium text-foreground">
                    {new Date(opp.first_seen_at).toLocaleDateString()}
                  </span>
                </span>
              )}
              {opp.cross_platform_count > 1 && (
                <span className="text-xs text-green-500 font-medium">
                  {t("card.crossPlatform", {
                    count: opp.cross_platform_count,
                  })}
                </span>
              )}
            </div>
          </div>

          <Separator />

          {/* 4b. Data Signals — Real engagement data */}
          {opp.data_signals && (
            <div className="space-y-3">
              <SectionTitle>{t('opportunity.dataSignals', 'Data Signals')}</SectionTitle>
              <div className="rounded-lg border border-border/50 bg-muted/30 p-4 space-y-2">
                <div className="grid grid-cols-4 gap-3">
                  <Stat label={t('opportunity.posts', 'Posts')} value={opp.data_signals.post_count} />
                  <Stat label={t('opportunity.upvotes', 'Upvotes')} value={opp.data_signals.total_upvotes.toLocaleString()} />
                  <Stat label={t('opportunity.comments', 'Comments')} value={opp.data_signals.total_comments.toLocaleString()} />
                  <Stat label={t('opportunity.platforms', 'Platforms')} value={opp.data_signals.platform_count} />
                </div>
                {opp.data_signals.pay_signal_count > 0 && (
                  <p className="text-sm text-emerald-500 font-medium">
                    {t('opportunity.paySignals', '{{count}} post(s) express willingness to pay', { count: opp.data_signals.pay_signal_count })}
                  </p>
                )}
                {opp.data_signals.max_single_post_score > 0 && (
                  <p className="text-xs text-muted-foreground">
                    {t('opportunity.viralPost', 'Most viral post: {{score}} upvotes', { score: opp.data_signals.max_single_post_score })}
                  </p>
                )}
              </div>
            </div>
          )}

          <Separator />

          {/* 5. Market Analysis */}
          <div>
            <SectionTitle>{t("card.marketAnalysis")}</SectionTitle>
            {opp.market_assessment && (
              <p className="text-sm text-foreground leading-relaxed mb-3">
                {opp.market_assessment}
              </p>
            )}
            <dl className="mt-3 space-y-1 text-sm">
              <DescRow label={t("card.targetUser")} value={opp.target_user} />
              <DescRow
                label={t("card.marketSize")}
                value={opp.market_size_hint || ""}
              />
              <DescRow
                label={t("card.willingnessToPay")}
                value={opp.willingness_to_pay}
              />
            </dl>
          </div>

          <Separator />

          {/* 6. Competitors */}
          {opp.competitors.length > 0 && (
            <>
              <div>
                <SectionTitle>{t("card.competitors")}</SectionTitle>
                <div className="overflow-x-auto -mx-5 px-5">
                  <table className="min-w-full text-sm">
                    <thead>
                      <tr className="text-left text-[10px] text-muted-foreground uppercase tracking-wide">
                        <th className="pr-3 pb-2 font-medium">
                          {t("card.name")}
                        </th>
                        <th className="pr-3 pb-2 font-medium">
                          {t("card.pricing")}
                        </th>
                        <th className="pr-3 pb-2 font-medium">
                          {t("card.complaints")}
                        </th>
                        <th className="pb-2 font-medium">{t("card.gap")}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {opp.competitors.map((comp, i) => (
                        <tr key={i}>
                          <td className="pr-3 py-1.5 font-medium text-foreground">
                            {comp.url ? (
                              <a
                                href={comp.url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="text-primary hover:underline"
                              >
                                {comp.name}
                              </a>
                            ) : (
                              comp.name
                            )}
                          </td>
                          <td className="pr-3 py-1.5 text-muted-foreground">
                            {comp.pricing}
                          </td>
                          <td className="pr-3 py-1.5 text-muted-foreground">
                            {comp.user_complaints}
                          </td>
                          <td className="py-1.5 text-muted-foreground">
                            {comp.gap}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <dl className="mt-2 space-y-1 text-sm">
                  <DescRow
                    label={t("card.landscape")}
                    value={t(
                      `card.landscapeValues.${opp.competitive_landscape}`,
                      { defaultValue: opp.competitive_landscape },
                    )}
                  />
                  <DescRow
                    label={t("card.differentiation")}
                    value={opp.differentiation_angle || opp.moat_possibility || ""}
                  />
                </dl>
              </div>
              <Separator />
            </>
          )}

          {/* 7. Feasibility */}
          <div>
            <SectionTitle>{t("card.feasibility")}</SectionTitle>
            <dl className="space-y-1 text-sm">
              <DescRow
                label={t("card.technicalComplexity")}
                value={opp.technical_complexity}
              />
              <DescRow
                label={t("card.suggestedApproach")}
                value={opp.suggested_approach}
              />
              <DescRow label={t("card.mvpScope")} value={opp.mvp_scope} />
              <DescRow
                label={t("card.estimatedEffort")}
                value={opp.estimated_effort}
              />
              <DescRow label={t("card.keyRisks")} value={opp.key_risks || ""} />
              {opp.barriers && (
                <DescRow label={t("card.barriers")} value={opp.barriers} />
              )}
            </dl>
          </div>

          <Separator />

          {/* 8. Monetization */}
          <div>
            <SectionTitle>{t("card.monetization")}</SectionTitle>
            {opp.monetization_strategy ? (
              <div className="space-y-2">
                {opp.monetization_strategy.why && (
                  <DescRow label="为什么选这个模式" value={opp.monetization_strategy.why} />
                )}
                {opp.monetization_strategy.pricing && (
                  <DescRow label="定价建议" value={opp.monetization_strategy.pricing} />
                )}
                {opp.monetization_strategy.conversion && (
                  <DescRow label="转化策略" value={opp.monetization_strategy.conversion} />
                )}
                {opp.monetization_strategy.revenue && (
                  <DescRow label="收入预估" value={opp.monetization_strategy.revenue} />
                )}
              </div>
            ) : (
              <dl className="space-y-1 text-sm">
                <DescRow label={t("card.model")} value={opp.monetization_model} />
                <DescRow label={t("card.pricingReference")} value={opp.pricing_reference || ""} />
                <DescRow label={t("card.revenuePotential")} value={opp.revenue_potential || ""} />
              </dl>
            )}
          </div>

          {/* 8b. Action Plan */}
          {opp.action_plan && (
            <>
              <Separator />
              <div>
                <SectionTitle>{t("card.actionPlan")}</SectionTitle>
                <div className="space-y-3">
                  {opp.action_plan.bird_in_hand && (
                    <div className="rounded-lg bg-green-500/5 border border-green-500/20 p-3">
                      <p className="text-[10px] font-semibold text-green-600 dark:text-green-400 uppercase tracking-wide mb-1">
                        {t("card.birdInHand")}
                      </p>
                      <p className="text-sm text-foreground">{opp.action_plan.bird_in_hand}</p>
                    </div>
                  )}
                  {opp.action_plan.first_move && (
                    <div className="rounded-lg bg-primary/5 border border-primary/20 p-3">
                      <p className="text-[10px] font-semibold text-primary uppercase tracking-wide mb-1">
                        {t("card.firstMove")}
                      </p>
                      <p className="text-sm text-foreground">{opp.action_plan.first_move}</p>
                    </div>
                  )}
                  {opp.action_plan.validation_experiment && (
                    <div className="rounded-lg bg-blue-500/5 border border-blue-500/20 p-3">
                      <p className="text-[10px] font-semibold text-blue-600 dark:text-blue-400 uppercase tracking-wide mb-1">
                        {t("card.validationExperiment")}
                      </p>
                      <p className="text-sm text-foreground">{opp.action_plan.validation_experiment}</p>
                    </div>
                  )}
                  {opp.action_plan.affordable_loss && (
                    <div className="rounded-lg bg-muted/50 p-3">
                      <p className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wide mb-1">
                        {t("card.affordableLoss")}
                      </p>
                      <p className="text-sm text-foreground">{opp.action_plan.affordable_loss}</p>
                    </div>
                  )}
                </div>
              </div>
            </>
          )}

          <Separator />

          {/* 9. Scores */}
          <div>
            <SectionTitle>{t("card.scores")}</SectionTitle>
            <div className="space-y-2">
              <ScoreMiniBar
                label={t("card.pain")}
                score={opp.pain_score}
                max={10}
              />
              <ScoreMiniBar
                label={t("card.market")}
                score={opp.market_score}
                max={10}
              />
              <ScoreMiniBar
                label={t("card.feasibility")}
                score={opp.feasibility_score}
                max={10}
              />
              <ScoreMiniBar
                label={t("card.competition")}
                score={opp.competition_score}
                max={10}
              />
              <ScoreMiniBar
                label={t("card.timing")}
                score={opp.timing_score}
                max={10}
              />
              <ScoreMiniBar
                label={t("card.monetizationScore", "Monetization")}
                score={opp.monetization_score}
                max={10}
              />
              <ScoreMiniBar
                label={t("card.preferenceMatch")}
                score={opp.preference_match_score}
                max={10}
              />
            </div>
            <div className="mt-3 flex items-center gap-2">
              <span className="text-sm font-medium text-foreground">
                {t("card.overall")}
              </span>
              <div
                className={cn(
                  "flex items-center justify-center w-10 h-10 rounded-lg",
                  overallScoreBg(opp.overall_score),
                )}
              >
                <span
                  className={cn(
                    "text-sm font-bold tabular-nums",
                    overallScoreColor(opp.overall_score),
                  )}
                >
                  {opp.overall_score}
                </span>
              </div>
            </div>
            {opp.preference_match_reason && (
              <div className="mt-3 rounded-lg bg-muted/50 p-3">
                <p className="text-xs font-medium text-muted-foreground mb-1">
                  {t("card.matchReason")}
                </p>
                <p className="text-sm">{opp.preference_match_reason}</p>
              </div>
            )}
            {opp.scoring_reasoning && (
              <details className="mt-3">
                <summary className="text-[10px] font-medium text-muted-foreground uppercase tracking-wide cursor-pointer select-none">
                  {t("card.scoringReasoning")}
                </summary>
                <div className="mt-2 space-y-1.5">
                  {Object.entries(opp.scoring_reasoning).map(([dim, reason]) => (
                    <div key={dim} className="text-xs">
                      <span className="font-medium text-foreground capitalize">{dim}:</span>{" "}
                      <span className="text-muted-foreground">{reason}</span>
                    </div>
                  ))}
                </div>
              </details>
            )}
          </div>

          {/* Trend Dynamics */}
          {(opp.occurrence_count > 1 || trendData.length > 0) && (
            <>
              <Separator />
              <div className="space-y-3">
                <SectionTitle>{t("trend.title", "Trend Dynamics")}</SectionTitle>
                {trendData.length >= 2 && <TrendChart snapshots={trendData} />}
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  {opp.trend_direction && (
                    <Badge variant="outline" className="rounded-full">
                      {t(`myOpportunities.filter.${opp.trend_direction}`, opp.trend_direction)}
                    </Badge>
                  )}
                  <Badge variant="outline" className="rounded-full">
                    {t("tracking.occurrences", "Occurrences")}: {opp.occurrence_count}
                  </Badge>
                  {opp.first_seen_at && (
                    <Badge variant="outline" className="rounded-full">
                      {t("tracking.firstSeen", "First seen")}: {new Date(opp.first_seen_at).toLocaleDateString()}
                    </Badge>
                  )}
                  {opp.cross_platform_count > 1 && (
                    <Badge variant="outline" className="rounded-full">
                      {opp.cross_platform_count} {t("card.platforms", "platforms")}
                    </Badge>
                  )}
                </div>
                <RecentSignals opportunityId={opp.id} />
              </div>
            </>
          )}

          <Separator />

          {/* 10. Action Buttons */}
          <div className="pb-2">
            {(opp.status === "starred" || opp.status === "interested") ? (
              /* Already tracked — only show untrack button */
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  interactionApi.record({
                    opportunity_id: opp.id,
                    action: "dismiss",
                    metadata: { category: opp.category },
                  }).catch(() => {});
                  onStatusUpdate(opp.id, "skipped");
                }}
              >
                <svg className="w-4 h-4 mr-1" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                </svg>
                {t("card.untrack", "不再感兴趣")}
              </Button>
            ) : (
              /* New opportunity — triage buttons */
              <>
                {/* Dismiss reasons (shown when dismissing) */}
                {showReasonInput === "skipped" && (
                  <div className="mb-3 space-y-2">
                    <p className="text-xs text-muted-foreground">
                      {t("card.whyDismiss", "Why not relevant? (optional)")}
                    </p>
                    <div className="flex flex-wrap gap-2">
                      {[
                        { key: "not_interested", label: t("card.dismissNotInterested", "Not interested in this area") },
                        { key: "too_generic", label: t("card.dismissTooGeneric", "Too generic / already knew") },
                        { key: "not_my_stack", label: t("card.dismissNotMyStack", "Not in my tech stack") },
                      ].map((r) => (
                        <button
                          key={r.key}
                          type="button"
                          className="px-3 py-1.5 text-xs rounded-full border border-border hover:bg-muted transition-colors"
                          onClick={() => {
                            interactionApi.record({
                              opportunity_id: opp.id,
                              action: "dismiss",
                              metadata: { dismiss_reason: r.key, category: opp.category },
                            }).catch(() => {});
                            onStatusUpdate(opp.id, "skipped", r.key);
                            setShowReasonInput(null);
                          }}
                        >
                          {r.label}
                        </button>
                      ))}
                      <button
                        type="button"
                        className="px-3 py-1.5 text-xs rounded-full border border-border/50 text-muted-foreground hover:bg-muted transition-colors"
                        onClick={() => {
                          interactionApi.record({
                            opportunity_id: opp.id,
                            action: "dismiss",
                            metadata: { category: opp.category },
                          }).catch(() => {});
                          onStatusUpdate(opp.id, "skipped");
                          setShowReasonInput(null);
                        }}
                      >
                        {t("card.dismissSkipReason", "Skip")}
                      </button>
                    </div>
                  </div>
                )}

                {/* Reason input for interested */}
                {showReasonInput === "starred" && (
                  <div className="mb-3">
                    <label className="block text-xs text-muted-foreground mb-1">
                      {t("card.reasonLabel", { reason: t("card.reasonInterested") })}
                    </label>
                    <div className="flex gap-2">
                      <Input
                        value={reason}
                        onChange={(e) => setReason(e.target.value)}
                        placeholder={t("card.reasonPlaceholder")}
                        className="flex-1 text-sm"
                        onKeyDown={(e) => {
                          if (e.key === "Enter") handleAction("starred");
                          if (e.key === "Escape") {
                            setShowReasonInput(null);
                            setReason("");
                          }
                        }}
                      />
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => {
                          setShowReasonInput(null);
                          setReason("");
                        }}
                      >
                        {t("common.cancel")}
                      </Button>
                    </div>
                  </div>
                )}

                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    onClick={() => handleAction("starred")}
                    className="bg-green-600 hover:bg-green-700 text-white"
                  >
                    <svg className="w-4 h-4 mr-1" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                    </svg>
                    {showReasonInput === "starred" ? t("card.confirm") : t("card.interested")}
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      if (showReasonInput === "skipped") {
                        interactionApi.record({
                          opportunity_id: opp.id,
                          action: "dismiss",
                          metadata: { category: opp.category },
                        }).catch(() => {});
                        onStatusUpdate(opp.id, "skipped");
                        setShowReasonInput(null);
                      } else {
                        setShowReasonInput("skipped");
                        setReason("");
                      }
                    }}
                  >
                    <svg className="w-4 h-4 mr-1" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                    </svg>
                    {t("card.notForMe", "Not for me")}
                  </Button>
                </div>
              </>
            )}
          </div>
      </div>
    </div>
  );
}

/* ───── small sub-components ───── */

function EffortBadge({ effort }: { effort: string }) {
  const { t } = useTranslation();
  const lower = effort.toLowerCase();
  const color = lower.includes("week")
    ? "bg-green-500/10 text-green-500"
    : lower.includes("month")
      ? "bg-amber-500/10 text-amber-500"
      : "bg-muted text-muted-foreground";
  return (
    <span className={`px-2 py-0.5 rounded text-[10px] font-medium ${color}`}>
      {t(`effort.${effort}`, { defaultValue: effort })}
    </span>
  );
}

function SeverityBadge({ severity }: { severity: string }) {
  const { t } = useTranslation();
  const lower = severity.toLowerCase();
  const color =
    lower.includes("high") || lower.includes("critical") || lower.includes("blocking")
      ? "bg-destructive/10 text-destructive"
      : lower.includes("medium") || lower.includes("moderate") || lower.includes("painful")
        ? "bg-amber-500/10 text-amber-500"
        : "bg-muted text-muted-foreground";
  return (
    <span className={`px-2 py-0.5 rounded text-[10px] font-medium ${color}`}>
      {t(`severity.${severity}`, { defaultValue: severity })}
    </span>
  );
}
