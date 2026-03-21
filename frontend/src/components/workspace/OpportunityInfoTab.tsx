import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { Opportunity } from "@/api/types";
import { cn } from "@/lib/utils";
import { Heart, ChevronDown } from "lucide-react";

interface OpportunityInfoTabProps {
  opp: Opportunity;
}

/* ───── helpers ───── */

function scoreBarColor(score: number) {
  if (score >= 8) return "bg-emerald-500";
  if (score >= 6) return "bg-amber-500";
  return "bg-red-500";
}

const SCORE_DIMENSIONS = [
  "pain_score",
  "market_score",
  "feasibility_score",
  "competition_score",
  "timing_score",
  "monetization_score",
  "preference_match_score",
] as const;

/* ───── collapsible section ───── */

function CollapsibleSection({
  title,
  icon,
  defaultOpen = false,
  children,
}: {
  title: string;
  icon?: React.ReactNode;
  defaultOpen?: boolean;
  children: React.ReactNode;
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="bg-card border border-border rounded-xl p-6">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        className="flex items-center justify-between w-full"
      >
        <div className="flex items-center gap-2 text-base font-semibold text-foreground">
          {icon}
          {title}
        </div>
        <ChevronDown
          className={cn(
            "h-4 w-4 text-muted-foreground transition-transform",
            open && "rotate-180",
          )}
        />
      </button>
      {open && <div className="mt-4">{children}</div>}
    </div>
  );
}

/* ───── main component ───── */

export function OpportunityInfoTab({ opp }: OpportunityInfoTabProps) {
  const { t } = useTranslation();
  const [reasonsOpen, setReasonsOpen] = useState(false);

  return (
    <div className="space-y-5">
      {/* 1. Pain Analysis (default OPEN) */}
      <div className="bg-card border border-border rounded-xl p-6">
        <div className="flex items-center gap-2 text-base font-semibold text-foreground mb-4">
          <Heart className="h-4 w-4 text-red-500" />
          {t("workspace.painAnalysis")}
        </div>

        <p className="text-sm text-foreground leading-relaxed">
          {opp.pain_description}
        </p>

        {opp.user_voices?.length > 0 && (
          <div className="mt-4">
            <p className="text-xs font-medium text-muted-foreground uppercase tracking-wide mb-2">
              {t("workspace.userVoices")}
            </p>
            <div className="space-y-2 max-h-[400px] overflow-y-auto">
              {opp.user_voices.map((voice, i) => (
                <div
                  key={i}
                  className="bg-muted/50 rounded-lg p-3 border-l-3 border-border"
                >
                  <div className="relative">
                    <span className="absolute -top-1 -left-1 text-2xl text-muted-foreground/30 font-serif leading-none select-none">
                      &ldquo;
                    </span>
                    <p className="text-sm text-foreground pl-4">
                      {voice.quote}
                    </p>
                  </div>
                  <div className="mt-1.5 flex items-center gap-2 text-xs text-muted-foreground">
                    {voice.verified && (
                      <span className="text-emerald-500" title="Verified">
                        &#10003;
                      </span>
                    )}
                    {voice.source_url && (
                      <a
                        href={voice.source_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-blue-400 underline underline-offset-2 decoration-blue-400/40 hover:decoration-blue-400"
                      >
                        {t("workspace.sourceLink")} ↗
                      </a>
                    )}
                    {voice.context && (
                      <span className="text-muted-foreground/70">
                        {voice.context}
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="flex items-center gap-3 mt-4 flex-wrap text-xs text-muted-foreground">
          <span>
            {t("workspace.frequency")}:{" "}
            <span className="font-medium text-foreground">
              {t(`workspace.frequency_labels.${opp.pain_frequency}`, { defaultValue: opp.pain_frequency })}
            </span>
          </span>
          <span className="text-border">&middot;</span>
          <span>
            {t("workspace.severityLabel")}:{" "}
            <span className="font-medium text-foreground">
              {t(`severity.${opp.pain_severity}`, { defaultValue: opp.pain_severity })}
            </span>
          </span>
          <span className="text-border">&middot;</span>
          <span>
            {t("workspace.occurrences")}{" "}
            <span className="font-medium text-foreground">
              {opp.occurrence_count}
            </span>{" "}
            {t("workspace.occurrencesTimes")}
          </span>
          {opp.first_seen_at && (
            <>
              <span className="text-border">&middot;</span>
              <span>
                {t("workspace.firstSeen")}{" "}
                <span className="font-medium text-foreground">
                  {new Date(opp.first_seen_at).toLocaleDateString()}
                </span>
              </span>
            </>
          )}
        </div>
      </div>

      {/* 2. Market Analysis (default COLLAPSED) */}
      <CollapsibleSection title={t("workspace.marketAnalysis")}>
        {opp.market_assessment && (
          <p className="text-sm text-foreground leading-relaxed mb-4">
            {opp.market_assessment}
          </p>
        )}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div className="bg-muted/50 rounded-lg p-4">
            <p className="text-xs text-muted-foreground mb-1">{t("workspace.targetUser")}</p>
            <p className="text-sm text-foreground">{opp.target_user}</p>
          </div>
          <div className="bg-muted/50 rounded-lg p-4">
            <p className="text-xs text-muted-foreground mb-1">{t("workspace.willingnessToPay")}</p>
            <p className="text-sm text-foreground">{opp.willingness_to_pay}</p>
          </div>
        </div>
        {opp.market_size_hint && (
          <div className="mt-3 bg-muted/50 rounded-lg p-4">
            <p className="text-xs text-muted-foreground mb-1">{t("workspace.marketSize")}</p>
            <p className="text-sm text-foreground">{opp.market_size_hint}</p>
          </div>
        )}
      </CollapsibleSection>

      {/* 4. Competitors (default COLLAPSED) */}
      <CollapsibleSection title={t("workspace.competitorAnalysis")}>
        {opp.competitors.length > 0 ? (
          <>
            <div className="overflow-x-auto max-h-[400px] overflow-y-auto -mx-2">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-[10px] text-muted-foreground uppercase tracking-wide">
                    <th className="pr-3 pb-2 font-medium">{t("workspace.competitorTable.name")}</th>
                    <th className="pr-3 pb-2 font-medium">{t("workspace.competitorTable.pricing")}</th>
                    <th className="pr-3 pb-2 font-medium">{t("workspace.competitorTable.complaints")}</th>
                    <th className="pb-2 font-medium">{t("workspace.competitorTable.gap")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {opp.competitors.map((comp, i) => (
                    <tr key={i}>
                      <td className="pr-3 py-2 font-medium text-foreground">
                        {comp.url ? (
                          <a
                            href={comp.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-blue-400 underline underline-offset-2 decoration-blue-400/40 hover:decoration-blue-400"
                          >
                            {comp.name} ↗
                          </a>
                        ) : (
                          comp.name
                        )}
                      </td>
                      <td className="pr-3 py-2 text-muted-foreground">
                        {comp.pricing}
                      </td>
                      <td className="pr-3 py-2 text-muted-foreground">
                        {comp.user_complaints}
                      </td>
                      <td className="py-2 text-muted-foreground">
                        {comp.gap}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {opp.competitive_landscape && (
              <div className="mt-3 text-sm">
                <span className="text-muted-foreground">{t("workspace.competitiveLandscape")}: </span>
                <span className="text-foreground">
                  {t(`card.landscapeValues.${opp.competitive_landscape}`, { defaultValue: opp.competitive_landscape })}
                </span>
              </div>
            )}
            {opp.differentiation_angle && (
              <div className="mt-1 text-sm">
                <span className="text-muted-foreground">{t("workspace.differentiationAngle")}: </span>
                <span className="text-foreground">
                  {opp.differentiation_angle}
                </span>
              </div>
            )}
          </>
        ) : (
          <p className="text-sm text-muted-foreground">{t("workspace.noCompetitorData")}</p>
        )}
      </CollapsibleSection>

      {/* 5. Monetization (default COLLAPSED) */}
      <CollapsibleSection title={t("workspace.monetization.title")}>
        <div className="space-y-4">
          {/* Recommended model badge */}
          <div className="flex items-center gap-2">
            <span className="text-xs text-muted-foreground">{t("workspace.monetization.recommendedModel")}</span>
            <span className="inline-flex items-center bg-emerald-500/10 text-emerald-500 text-sm font-medium px-3 py-1 rounded-full">
              {t(`workspace.monetizationModels.${opp.monetization_model}`, { defaultValue: opp.monetization_model })}
            </span>
          </div>

          {/* Structured strategy cards */}
          {opp.monetization_strategy ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {opp.monetization_strategy.why && (
                <div className="bg-muted/50 rounded-lg p-4 border-l-3 border-l-emerald-500">
                  <p className="text-xs font-medium text-emerald-500 mb-1.5">{t("workspace.monetization.why")}</p>
                  <p className="text-sm text-foreground leading-relaxed">{opp.monetization_strategy.why}</p>
                </div>
              )}
              {opp.monetization_strategy.pricing && (
                <div className="bg-muted/50 rounded-lg p-4 border-l-3 border-l-blue-500">
                  <p className="text-xs font-medium text-blue-500 mb-1.5">{t("workspace.monetization.pricing")}</p>
                  <p className="text-sm text-foreground leading-relaxed">{opp.monetization_strategy.pricing}</p>
                </div>
              )}
              {opp.monetization_strategy.conversion && (
                <div className="bg-muted/50 rounded-lg p-4 border-l-3 border-l-amber-500">
                  <p className="text-xs font-medium text-amber-500 mb-1.5">{t("workspace.monetization.conversion")}</p>
                  <p className="text-sm text-foreground leading-relaxed">{opp.monetization_strategy.conversion}</p>
                </div>
              )}
              {opp.monetization_strategy.revenue && (
                <div className="bg-muted/50 rounded-lg p-4 border-l-3 border-l-purple-500">
                  <p className="text-xs font-medium text-purple-500 mb-1.5">{t("workspace.monetization.revenue")}</p>
                  <p className="text-sm text-foreground leading-relaxed">{opp.monetization_strategy.revenue}</p>
                </div>
              )}
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">
              {t("workspace.monetization.noStrategy")}
            </p>
          )}
        </div>
      </CollapsibleSection>

      {/* 6. Dimension Scores (default COLLAPSED) */}
      <CollapsibleSection title={t("workspace.scoring.title")}>
        <div className="space-y-3">
          {SCORE_DIMENSIONS.map((key) => {
            const score = opp[key];
            return (
              <div key={key} className="flex items-center gap-3">
                <span className="w-20 text-sm text-muted-foreground shrink-0">
                  {t(`workspace.scoring.${key}`)}
                </span>
                <div className="flex-1 h-2 bg-muted rounded-full overflow-hidden">
                  <div
                    className={cn(
                      "h-full rounded-full transition-all",
                      scoreBarColor(score),
                    )}
                    style={{ width: `${score * 10}%` }}
                  />
                </div>
                <span className="font-mono text-sm text-foreground w-8 text-right tabular-nums">
                  {score}
                </span>
              </div>
            );
          })}
        </div>

        {opp.scoring_reasoning && (
          <div className="mt-4">
            <button
              type="button"
              onClick={() => setReasonsOpen(!reasonsOpen)}
              className="text-xs text-primary hover:text-primary/80 font-medium transition-colors"
            >
              {reasonsOpen ? t("workspace.scoring.hideReasoning") : t("workspace.scoring.showReasoning")}
            </button>
            {reasonsOpen && (
              <div className="mt-3 space-y-2 bg-muted/30 rounded-lg p-4">
                {Object.entries(opp.scoring_reasoning).map(([dim, reason]) => (
                  <div key={dim} className="text-xs">
                    <span className="font-medium text-foreground capitalize">
                      {dim}:
                    </span>{" "}
                    <span className="text-muted-foreground">{reason}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </CollapsibleSection>
    </div>
  );
}
