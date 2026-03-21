import { useState } from "react"
import { useTranslation } from "react-i18next"
import { onboardingApi } from "@/api/endpoints"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"
import {
  ArrowRight,
  ArrowLeft,
  Check,
  Code,
  Rocket,
  Building2,
  GraduationCap,
  Compass,
  Zap,
  Target,
  Search,
  Wrench,
  Clock,
  Brain,
  Cloud,
  Bot,
  Smartphone,
  Wallet,
  BookOpen,
  Heart,
  Users,
  Sparkles,
  Radar,
  ShoppingBag,
  UtensilsCrossed,
  Baby,
  Plane,
  Store,
  Pen,
} from "lucide-react"
import type { LucideIcon } from "lucide-react"

interface OnboardingWizardProps {
  onComplete: (facts: string[]) => void
}

/* ── Option Definitions ────────────────────────────────────────────── */

interface OptionDef {
  key: string
  icon: LucideIcon
}

const SITUATIONS: OptionDef[] = [
  { key: "solo_dev", icon: Code },
  { key: "founder", icon: Rocket },
  { key: "employed", icon: Building2 },
  { key: "student", icon: GraduationCap },
  { key: "curious", icon: Compass },
]

const GOALS: OptionDef[] = [
  { key: "build_fast", icon: Zap },
  { key: "think_big", icon: Target },
  { key: "explore", icon: Search },
]

const INTERESTS: OptionDef[] = [
  // Everyday life & consumer
  { key: "consumer_lifestyle", icon: ShoppingBag },
  { key: "food_hospitality", icon: UtensilsCrossed },
  { key: "family_parenting", icon: Baby },
  { key: "travel", icon: Plane },
  { key: "health_wellness", icon: Heart },
  { key: "social_community", icon: Users },
  // Business & professional
  { key: "local_business", icon: Store },
  { key: "creator_economy", icon: Pen },
  { key: "education", icon: BookOpen },
  { key: "fintech", icon: Wallet },
  { key: "productivity", icon: Clock },
  // Technology & building
  { key: "ai_app", icon: Brain },
  { key: "saas", icon: Cloud },
  { key: "mobile_app", icon: Smartphone },
  { key: "devtools", icon: Wrench },
  { key: "automation", icon: Bot },
]

const TOTAL_STEPS = 4

export default function OnboardingWizard({ onComplete }: OnboardingWizardProps) {
  const { t } = useTranslation()
  const [step, setStep] = useState(1)
  const [situation, setSituation] = useState("")
  const [goal, setGoal] = useState("")
  const [interests, setInterests] = useState<string[]>([])
  const [openToAnything, setOpenToAnything] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  function toggleInterest(key: string) {
    setOpenToAnything(false)
    setInterests((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]
    )
  }

  function handleOpenToAnything() {
    setOpenToAnything(true)
    setInterests([])
  }

  function buildFacts(): string[] {
    const facts: string[] = []
    if (situation) facts.push(t(`onboarding.situation.${situation}`))
    if (goal) facts.push(t(`onboarding.goal.${goal}`))
    const selected = openToAnything ? ["open_to_anything"] : interests
    for (const key of selected) facts.push(t(`onboarding.interests.${key}`))
    return facts
  }

  async function handleSubmit() {
    setSubmitting(true)
    const facts = buildFacts()
    try {
      await onboardingApi.complete({
        situation,
        goal: goal || undefined,
        interests: openToAnything ? ["open_to_anything"] : interests,
      })
      onComplete(facts)
    } catch {
      onComplete(facts)
    } finally {
      setSubmitting(false)
    }
  }

  const canProceed = (() => {
    if (step === 1) return !!situation
    if (step === 2) return !!goal
    if (step === 3) return interests.length > 0 || openToAnything
    return false
  })()

  return (
    <div className="min-h-screen bg-[#0a0a0a] flex flex-col">
      {/* Top bar with logo */}
      <header className="flex items-center justify-between px-6 py-4">
        <div className="flex items-center gap-2">
          <Radar className="h-5 w-5 text-white" />
          <span className="text-sm font-semibold text-white tracking-tight">
            Opportunity Radar
          </span>
        </div>
        <button
          onClick={() => {
            onboardingApi.complete({ situation: "", interests: [] }).catch(() => {})
            onComplete([])
          }}
          className="text-xs text-[#666] hover:text-[#999] transition-colors"
        >
          {t("onboarding.skip")}
        </button>
      </header>

      {/* Main content area */}
      <div className="flex-1 flex flex-col items-center justify-center px-6 py-8">
        {/* Step indicator */}
        <div className="mb-3">
          <span className="text-[10px] font-semibold tracking-[0.15em] text-[#999] uppercase">
            {t("onboarding.step", { current: step, total: TOTAL_STEPS })}
          </span>
        </div>

        {/* Progress dots */}
        <div className="flex items-center gap-2 mb-10">
          {Array.from({ length: TOTAL_STEPS }, (_, i) => i + 1).map((s) => (
            <div
              key={s}
              className={cn(
                "w-2 h-2 rounded-full transition-all duration-300",
                s < step && "bg-white",
                s === step && "bg-white w-6 rounded-full",
                s > step && "bg-[#333]"
              )}
            />
          ))}
        </div>

        {/* Step content */}
        <div className="w-full max-w-xl flex flex-col items-center">
          {/* Step 1 — Who are you? */}
          {step === 1 && (
            <div className="w-full animate-in fade-in duration-300">
              <h1 className="text-2xl font-bold text-white text-center mb-2">
                {t("onboarding.whoAreYou")}
              </h1>
              <p className="text-sm text-[#a3a3a3] text-center mb-8">
                {t("onboarding.whoAreYouDesc")}
              </p>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {SITUATIONS.map(({ key, icon: Icon }) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setSituation(key)}
                    className={cn(
                      "flex items-start gap-3.5 rounded-xl border px-4 py-4 text-left transition-all duration-200",
                      situation === key
                        ? "border-white/20 bg-white/5 text-white shadow-[0_2px_16px_rgba(255,255,255,0.06)]"
                        : "border-[#333] bg-[#141414] text-[#aaa] hover:border-[#555] hover:text-[#ccc] shadow-[0_2px_12px_rgba(0,0,0,0.3)]"
                    )}
                  >
                    <div
                      className={cn(
                        "flex items-center justify-center w-9 h-9 rounded-lg shrink-0 mt-0.5 transition-colors",
                        situation === key
                          ? "bg-white/10"
                          : "bg-[#252525]"
                      )}
                    >
                      <Icon className="w-4.5 h-4.5" />
                    </div>
                    <div className="min-w-0">
                      <span className="text-sm font-medium block">
                        {t(`onboarding.situation.${key}`)}
                      </span>
                      <span className="text-xs mt-0.5 block opacity-75">
                        {t(`onboarding.situation.${key}_desc`)}
                      </span>
                    </div>
                    {situation === key && (
                      <Check className="w-4 h-4 text-white shrink-0 mt-1 ml-auto" />
                    )}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Step 2 — What's your goal? */}
          {step === 2 && (
            <div className="w-full animate-in fade-in duration-300">
              <div className="flex justify-center mb-4">
                <div className="w-10 h-10 rounded-full bg-white/5 flex items-center justify-center">
                  <Radar className="w-5 h-5 text-white" />
                </div>
              </div>
              <h1 className="text-2xl font-bold text-white text-center mb-2">
                {t("onboarding.yourGoal")}
              </h1>
              <p className="text-sm text-[#a3a3a3] text-center mb-8">
                {t("onboarding.yourGoalDesc")}
              </p>

              <div className="grid grid-cols-1 gap-3 max-w-md mx-auto">
                {GOALS.map(({ key, icon: Icon }) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setGoal(key)}
                    className={cn(
                      "flex items-start gap-3.5 rounded-xl border px-4 py-4 text-left transition-all duration-200",
                      goal === key
                        ? "border-white/20 bg-white/5 text-white shadow-[0_2px_16px_rgba(255,255,255,0.06)]"
                        : "border-[#333] bg-[#141414] text-[#aaa] hover:border-[#555] hover:text-[#ccc] shadow-[0_2px_12px_rgba(0,0,0,0.3)]"
                    )}
                  >
                    <div
                      className={cn(
                        "flex items-center justify-center w-9 h-9 rounded-lg shrink-0 mt-0.5 transition-colors",
                        goal === key
                          ? "bg-white/10"
                          : "bg-[#252525]"
                      )}
                    >
                      <Icon className="w-4.5 h-4.5" />
                    </div>
                    <div className="min-w-0">
                      <span className="text-sm font-medium block">
                        {t(`onboarding.goal.${key}`)}
                      </span>
                      <span className="text-xs mt-0.5 block opacity-75">
                        {t(`onboarding.goal.${key}_desc`)}
                      </span>
                    </div>
                    {goal === key && (
                      <Check className="w-4 h-4 text-white shrink-0 mt-1 ml-auto" />
                    )}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Step 3 — What interests you? */}
          {step === 3 && (
            <div className="w-full animate-in fade-in duration-300">
              <h1 className="text-2xl font-bold text-white text-center mb-1">
                {t("onboarding.yourInterests")}
                <span className="inline-flex items-center ml-2 px-2 py-0.5 rounded-md bg-[#282828] text-[10px] font-semibold text-[#aaa] align-middle">
                  {t("onboarding.multiSelect")}
                </span>
              </h1>
              <p className="text-sm text-[#a3a3a3] text-center mb-8">
                {t("onboarding.yourInterestsDesc")}
              </p>

              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2.5 mb-4">
                {INTERESTS.map(({ key, icon: Icon }) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => toggleInterest(key)}
                    className={cn(
                      "flex items-center gap-2 rounded-full border px-3.5 py-2 text-sm transition-all duration-200",
                      interests.includes(key)
                        ? "border-white/40 bg-white/12 text-white shadow-[0_1px_12px_rgba(255,255,255,0.1)]"
                        : "border-[#333] bg-[#141414] text-[#aaa] hover:border-[#555] hover:text-[#ccc]"
                    )}
                  >
                    <Icon className="w-4 h-4 shrink-0" />
                    <span className="truncate text-[13px]">
                      {t(`onboarding.interests.${key}`)}
                    </span>
                  </button>
                ))}
              </div>

              {/* Open to anything option */}
              <div className="flex justify-center">
                <button
                  type="button"
                  onClick={handleOpenToAnything}
                  className={cn(
                    "flex items-center gap-2 rounded-full border px-5 py-2.5 text-sm transition-all duration-200",
                    openToAnything
                      ? "border-white/40 bg-white/12 text-white shadow-[0_1px_12px_rgba(255,255,255,0.1)]"
                      : "border-[#333] bg-[#141414] text-[#999] hover:border-[#555] hover:text-[#ccc]"
                  )}
                >
                  <Sparkles className="w-3.5 h-3.5 shrink-0" />
                  <span className="text-xs">{t("onboarding.openToAnything")}</span>
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Bottom navigation */}
      <div className="px-6 py-6">
        <div className="w-full max-w-xl mx-auto flex items-center justify-between">
          {/* Left: Back button */}
          <div className="w-24">
            {step > 1 && (
              <button
                onClick={() => setStep((s) => s - 1)}
                className="flex items-center gap-1 text-sm text-[#888] hover:text-white transition-colors"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                {t("onboarding.back")}
              </button>
            )}
          </div>

          {/* Center / Right: Action button */}
          <div>
            {step < 3 && (
              <Button
                onClick={() => setStep((s) => s + 1)}
                disabled={!canProceed}
                className="bg-white text-black hover:bg-white/90 disabled:opacity-40 disabled:bg-white rounded-full px-6"
              >
                {t("onboarding.next")}
                <ArrowRight className="ml-1.5 h-3.5 w-3.5" />
              </Button>
            )}
            {step === 3 && (
              <Button
                onClick={() => void handleSubmit()}
                disabled={submitting || !canProceed}
                className="bg-white text-black hover:bg-white/90 disabled:opacity-40 disabled:bg-white rounded-full px-6"
              >
                {submitting ? (
                  t("common.loading")
                ) : (
                  <>
                    <Check className="mr-1.5 h-3.5 w-3.5" />
                    {t("onboarding.finish")}
                  </>
                )}
              </Button>
            )}
          </div>

          {/* Spacer for symmetry */}
          <div className="w-24" />
        </div>
      </div>
    </div>
  )
}
