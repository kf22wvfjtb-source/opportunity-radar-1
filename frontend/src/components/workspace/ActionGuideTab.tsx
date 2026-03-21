import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Check } from "lucide-react";
import {
  Sparkles,
  Shield,
  Zap,
  FlaskConical,
  AlertCircle,
  Pencil,
} from "lucide-react";
import type { Opportunity } from "@/api/types";
import { meApi } from "@/api/endpoints";

interface ActionGuideTabProps {
  opp: Opportunity;
  note: string;
  setNote: (v: string) => void;
}

export function ActionGuideTab({ opp, note, setNote }: ActionGuideTabProps) {
  const { t } = useTranslation();
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [saveStatus, setSaveStatus] = useState<"idle" | "saving" | "saved">("idle");

  useEffect(() => {
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, []);

  const handleNoteChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    const newValue = e.target.value;
    setNote(newValue);
    setSaveStatus("saving");

    if (debounceRef.current) {
      clearTimeout(debounceRef.current);
    }
    debounceRef.current = setTimeout(() => {
      meApi.upsertNote(opp.id, newValue)
        .then(() => {
          setSaveStatus("saved");
          setTimeout(() => setSaveStatus("idle"), 2000);
        })
        .catch(() => setSaveStatus("idle"));
    }, 1500);
  };

  const complexityKey = (() => {
    const lower = (opp.technical_complexity || "").toLowerCase();
    if (lower.startsWith("low")) return "low";
    if (lower.startsWith("high")) return "high";
    return "medium";
  })();

  const effortKey = opp.estimated_effort || "";

  return (
    <div className="space-y-6">
      {/* 1. Match reason card */}
      {opp.preference_match_reason && (
        <div className="bg-purple-500/5 border border-purple-500/15 rounded-xl p-5">
          <div className="flex items-start gap-3">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-purple-500/10">
              <Sparkles className="h-4 w-4 text-purple-400" />
            </div>
            <p className="text-purple-300/90 italic text-sm leading-relaxed">
              {opp.preference_match_reason}
            </p>
          </div>
        </div>
      )}

      {/* 2. Action Plan */}
      <div className="bg-card border border-border rounded-xl p-6 space-y-4">
        <h3 className="text-xs uppercase font-semibold text-muted-foreground">
          {t("workspace.actionPlan.title")}
        </h3>
        {opp.action_plan ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="bg-background border border-border rounded-lg p-5 border-l-3 border-l-emerald-500">
              <div className="flex items-center gap-1.5 mb-2">
                <Shield className="h-3.5 w-3.5 text-emerald-500" />
                <span className="text-xs font-semibold uppercase text-emerald-500">
                  {t("workspace.actionPlan.birdInHand")}
                </span>
              </div>
              <p className="text-sm text-muted-foreground leading-relaxed">
                {opp.action_plan.bird_in_hand}
              </p>
            </div>

            <div className="bg-background border border-border rounded-lg p-5 border-l-3 border-l-blue-500">
              <div className="flex items-center gap-1.5 mb-2">
                <Zap className="h-3.5 w-3.5 text-blue-500" />
                <span className="text-xs font-semibold uppercase text-blue-500">
                  {t("workspace.actionPlan.firstMove")}
                </span>
              </div>
              <p className="text-sm text-muted-foreground leading-relaxed">
                {opp.action_plan.first_move}
              </p>
            </div>

            <div className="bg-background border border-border rounded-lg p-5 border-l-3 border-l-amber-500">
              <div className="flex items-center gap-1.5 mb-2">
                <FlaskConical className="h-3.5 w-3.5 text-amber-500" />
                <span className="text-xs font-semibold uppercase text-amber-500">
                  {t("workspace.actionPlan.validationExperiment")}
                </span>
              </div>
              <p className="text-sm text-muted-foreground leading-relaxed">
                {opp.action_plan.validation_experiment}
              </p>
            </div>

            <div className="bg-background border border-border rounded-lg p-5 border-l-3 border-l-red-500">
              <div className="flex items-center gap-1.5 mb-2">
                <AlertCircle className="h-3.5 w-3.5 text-red-500" />
                <span className="text-xs font-semibold uppercase text-red-500">
                  {t("workspace.actionPlan.affordableLoss")}
                </span>
              </div>
              <p className="text-sm text-muted-foreground leading-relaxed">
                {opp.action_plan.affordable_loss}
              </p>
            </div>
          </div>
        ) : (
          <div className="bg-muted/50 border border-border rounded-lg p-4 text-center">
            <p className="text-sm text-muted-foreground">
              {t("workspace.actionPlan.noActionPlan")}
            </p>
          </div>
        )}
      </div>

      {/* 3. Feasibility snapshot */}
      <div className="bg-card border border-border rounded-xl p-6 space-y-4">
        <h3 className="text-xs uppercase font-semibold text-muted-foreground">
          {t("workspace.feasibility.title")}
        </h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div className="bg-muted/50 rounded-lg p-5 text-center">
            <div className="text-xl font-bold text-amber-500">
              {t(`workspace.feasibility.${complexityKey}`)}
            </div>
            <div className="text-xs text-muted-foreground mt-1">{t("workspace.feasibility.techComplexity")}</div>
          </div>
          <div className="bg-muted/50 rounded-lg p-5 text-center">
            <div className="text-xl font-bold text-blue-500">
              {t(`effort.${effortKey}`, { defaultValue: effortKey })}
            </div>
            <div className="text-xs text-muted-foreground mt-1">{t("workspace.feasibility.mvpEstimate")}</div>
          </div>
        </div>
        {opp.mvp_scope && (
          <p className="text-sm text-muted-foreground leading-relaxed">
            {opp.mvp_scope}
          </p>
        )}
      </div>

      {/* 4. My Notes */}
      <div className="bg-card border border-border rounded-xl p-6 space-y-4">
        <h3 className="text-xs uppercase font-semibold text-muted-foreground flex items-center gap-1.5">
          <Pencil className="h-3.5 w-3.5" />
          {t("workspace.notes.title")}
        </h3>
        <textarea
          className="w-full min-h-[100px] bg-muted/50 border border-border rounded-lg p-3 text-sm resize-y focus:outline-none focus:ring-1 focus:ring-ring"
          value={note}
          onChange={handleNoteChange}
          placeholder={t("workspace.notes.placeholder")}
        />
        <p className="text-xs text-muted-foreground flex items-center gap-1.5">
          {saveStatus === "saving" && t("workspace.notes.saving")}
          {saveStatus === "saved" && (
            <>
              <Check className="h-3 w-3 text-emerald-500" />
              <span className="text-emerald-500">{t("workspace.notes.saved")}</span>
            </>
          )}
          {saveStatus === "idle" && t("workspace.notes.hint")}
        </p>
      </div>
    </div>
  );
}
