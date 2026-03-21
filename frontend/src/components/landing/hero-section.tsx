import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { ArrowRight, Sparkles, CalendarDays, Clock, LayoutDashboard, Settings } from "lucide-react";

const SCORE_BARS = [
  { labelKey: "card.pain", gradient: "linear-gradient(90deg, #f97316, #fb923c)", glow: "rgba(249,115,22,0.25)" },
  { labelKey: "card.market", gradient: "linear-gradient(90deg, #3b82f6, #60a5fa)", glow: "rgba(59,130,246,0.25)" },
  { labelKey: "card.feasibility", gradient: "linear-gradient(90deg, #22c55e, #4ade80)", glow: "rgba(34,197,94,0.25)" },
  { labelKey: "card.timing", gradient: "linear-gradient(90deg, #eab308, #facc15)", glow: "rgba(234,179,8,0.25)" },
  { labelKey: "card.preferenceMatch", gradient: "linear-gradient(90deg, #8b5cf6, #a78bfa)", glow: "rgba(139,92,246,0.25)" },
];

const SAMPLES = [
  {
    score: 94,
    titleKey: "landing.hero.sample1Title",
    descKey: "landing.hero.sample1Desc",
    category: "categories.personal_finance",
    sourceKey: "landing.hero.sample1Source",
    painType: "painTypes.willingness_to_pay",
    painClass: "text-amber-500",
    trend: "trends.surging",
    trendIcon: "↗↗",
    trendClass: "text-orange-500",
    scores: [9.5, 9.2, 9.0, 8.8, 9.4],
  },
  {
    score: 89,
    titleKey: "landing.hero.sample2Title",
    descKey: "landing.hero.sample2Desc",
    category: "categories.creator_economy",
    sourceKey: "landing.hero.sample2Source",
    painType: "painTypes.pain_point",
    painClass: "text-destructive",
    trend: "trends.rising",
    trendIcon: "↗",
    trendClass: "text-green-500",
    scores: [8.8, 9.5, 7.2, 9.0, 8.5],
  },
  {
    score: 86,
    titleKey: "landing.hero.sample3Title",
    descKey: "landing.hero.sample3Desc",
    category: "categories.productivity",
    sourceKey: "landing.hero.sample3Source",
    painType: "painTypes.solution_request",
    painClass: "text-blue-500",
    trend: "trends.surging",
    trendIcon: "↗↗",
    trendClass: "text-orange-500",
    scores: [9.0, 7.5, 8.8, 9.2, 7.5],
  },
  {
    score: 83,
    titleKey: "landing.hero.sample4Title",
    descKey: "landing.hero.sample4Desc",
    category: "categories.ai_app",
    sourceKey: "landing.hero.sample4Source",
    painType: "painTypes.pain_point",
    painClass: "text-destructive",
    trend: "trends.rising",
    trendIcon: "↗",
    trendClass: "text-green-500",
    scores: [8.5, 8.0, 7.0, 8.5, 8.2],
  },
  {
    score: 80,
    titleKey: "landing.hero.sample5Title",
    descKey: "landing.hero.sample5Desc",
    category: "categories.freelance",
    sourceKey: "landing.hero.sample5Source",
    painType: "painTypes.pain_point",
    painClass: "text-destructive",
    trend: "trends.new",
    trendIcon: "★",
    trendClass: "text-amber-500",
    scores: [9.2, 6.8, 8.5, 7.0, 8.0],
  },
];

const CYCLE_MS = 4000;

export default function HeroSection() {
  const { t } = useTranslation();
  const [active, setActive] = useState(0);

  useEffect(() => {
    const id = setInterval(
      () => setActive((i) => (i + 1) % SAMPLES.length),
      CYCLE_MS,
    );
    return () => clearInterval(id);
  }, []);

  return (
    <section className="relative overflow-hidden" aria-label="Product introduction">
      {/* Background: subtle gradient orbs */}
      <div className="absolute inset-0 bg-background">
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[800px] h-[600px] bg-primary/5 rounded-full blur-3xl" />
        <div className="absolute top-1/3 right-1/4 w-[400px] h-[400px] bg-blue-500/5 rounded-full blur-3xl" />
      </div>

      {/* Top: Title block */}
      <div className="relative max-w-5xl mx-auto px-6 text-center pt-32 pb-16">
        {/* Badge */}
        <div className="animate-fade-up">
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-medium bg-primary/10 text-primary border border-primary/20">
            <Sparkles className="w-3 h-3" />
            {t("landing.hero.badge")}
          </span>
        </div>

        {/* 80px headline */}
        <h1
          className="mt-8 text-5xl sm:text-6xl md:text-7xl lg:text-[80px] font-bold text-foreground tracking-tight leading-[1.05] animate-fade-up"
          style={{ animationDelay: "100ms" }}
        >
          {t("landing.hero.title")}
        </h1>

        {/* Subtitle */}
        <p
          className="mt-6 text-lg sm:text-xl text-muted-foreground max-w-2xl mx-auto leading-relaxed animate-fade-up"
          style={{ animationDelay: "200ms" }}
        >
          {t("landing.hero.subtitle")}
        </p>

        {/* CTAs */}
        <div
          className="mt-10 flex items-center justify-center gap-3 animate-fade-up"
          style={{ animationDelay: "300ms" }}
        >
          <Button size="lg" className="rounded-xl px-6 gap-2" asChild>
            <Link to={`/register${window.location.search}`}>
              {t("landing.hero.cta")}
              <ArrowRight className="w-4 h-4" />
            </Link>
          </Button>
          <Button
            variant="outline"
            size="lg"
            className="rounded-xl px-6"
            onClick={() =>
              document
                .getElementById("features")
                ?.scrollIntoView({ behavior: "smooth" })
            }
          >
            {t("landing.hero.secondaryCta")}
          </Button>
        </div>
      </div>

      {/* Bottom: Full-width product mockup with gradient mask */}
      <div
        className="relative max-w-6xl mx-auto px-6 animate-fade-up"
        style={{ animationDelay: "500ms" }}
      >
        {/* Dreamy glow behind mockup */}
        <div className="absolute -inset-8 bg-gradient-to-r from-blue-500/10 via-purple-500/10 to-pink-500/10 rounded-3xl blur-3xl animate-glow-pulse pointer-events-none" />

        {/* Product mockup shell */}
        <div className="relative rounded-xl border border-border/50 bg-card/50 backdrop-blur-sm overflow-hidden mask-fade-bottom">
          {/* Fake title bar */}
          <div className="flex items-center gap-2 px-4 py-3 border-b border-border/30">
            <div className="flex gap-1.5">
              <div className="w-2.5 h-2.5 rounded-full bg-red-500/60" />
              <div className="w-2.5 h-2.5 rounded-full bg-yellow-500/60" />
              <div className="w-2.5 h-2.5 rounded-full bg-green-500/60" />
            </div>
            <div className="flex-1 flex justify-center">
              <div className="px-4 py-0.5 rounded-md bg-muted/50 text-[10px] text-muted-foreground">
                localhost:3000
              </div>
            </div>
            <div className="w-16" /> {/* Spacer to balance traffic lights */}
          </div>

          {/* Mockup content: sidebar + main area */}
          <div className="flex min-h-[420px]">
            {/* Sidebar */}
            <div className="hidden sm:flex flex-col w-48 border-r border-border/30 p-3 gap-1 shrink-0">
              <div className="flex items-center gap-2 px-2 py-1.5 rounded-md bg-accent/50 text-xs font-medium text-foreground">
                <CalendarDays className="w-3.5 h-3.5 text-primary" />
                {t("nav.today")}
              </div>
              <div className="flex items-center gap-2 px-2 py-1.5 rounded-md text-xs text-muted-foreground">
                <Clock className="w-3.5 h-3.5" />
                {t("nav.history")}
              </div>
              <div className="flex items-center gap-2 px-2 py-1.5 rounded-md text-xs text-muted-foreground">
                <LayoutDashboard className="w-3.5 h-3.5" />
                {t("nav.dashboard")}
              </div>
              <div className="flex items-center gap-2 px-2 py-1.5 rounded-md text-xs text-muted-foreground">
                <Settings className="w-3.5 h-3.5" />
                {t("nav.settings")}
              </div>
              <div className="mt-auto pt-4 border-t border-border/30">
                <div className="text-[10px] text-muted-foreground/60 px-2">
                  {t("dailyReport.scanned")} 847 {t("dailyReport.posts")}
                </div>
              </div>
            </div>

            {/* Main content area: card list + detail */}
            <div className="flex flex-1 min-w-0">
              {/* Card list column */}
              <div className="w-48 sm:w-56 border-r border-border/30 p-2 space-y-1.5 shrink-0 overflow-hidden">
                {SAMPLES.map((s, i) => (
                  <div
                    key={i}
                    className={`flex items-center gap-2 p-2 rounded-lg cursor-default transition-colors duration-300 ${
                      i === active
                        ? "bg-accent/60"
                        : "hover:bg-accent/20"
                    }`}
                  >
                    <div className="flex items-center justify-center w-7 h-7 rounded-md bg-primary/10 shrink-0">
                      <span className="text-[10px] font-bold tabular-nums text-primary">
                        {s.score}
                      </span>
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="text-[11px] font-medium text-foreground truncate">
                        {t(s.titleKey)}
                      </p>
                      <p className="text-[9px] text-muted-foreground truncate mt-0.5">
                        {t(s.category)}
                      </p>
                    </div>
                  </div>
                ))}
              </div>

              {/* Detail panel — cycling content */}
              <div className="flex-1 p-4 relative overflow-hidden">
                {SAMPLES.map((s, i) => (
                  <div
                    key={i}
                    className={`${i === 0 ? "" : "absolute inset-0 p-4"} transition-all duration-700 ease-in-out ${
                      i === active ? "opacity-100" : "opacity-0"
                    }`}
                    aria-hidden={i !== active}
                  >
                    {/* Title + score */}
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <h3 className="text-sm font-semibold text-foreground">
                          {t(s.titleKey)}
                        </h3>
                        <p className="text-xs text-muted-foreground mt-1 leading-relaxed max-w-md">
                          {t(s.descKey)}
                        </p>
                      </div>
                      <div className="flex items-center justify-center w-11 h-11 rounded-xl bg-primary/10 shrink-0">
                        <span className="text-base font-bold tabular-nums text-primary">
                          {s.score}
                        </span>
                      </div>
                    </div>

                    {/* Badges */}
                    <div className="flex items-center gap-1.5 mt-3">
                      <span className="px-2 py-0.5 rounded-md text-[10px] font-medium bg-muted text-muted-foreground">
                        {t(s.category)}
                      </span>
                      <span className={`px-2 py-0.5 rounded-md text-[10px] font-medium bg-muted/50 ${s.painClass}`}>
                        {t(s.painType)}
                      </span>
                      <span className={`px-2 py-0.5 rounded-md text-[10px] font-medium bg-muted/50 ${s.trendClass}`}>
                        {s.trendIcon} {t(s.trend)}
                      </span>
                      <span className="px-2 py-0.5 rounded-md text-[10px] font-medium bg-muted/30 text-muted-foreground/70">
                        {t(s.sourceKey)}
                      </span>
                    </div>

                    {/* 5-dimension score bars */}
                    <div className="mt-5 space-y-2">
                      {SCORE_BARS.map((bar, bi) => (
                        <div key={bar.labelKey} className="flex items-center gap-3">
                          <span className="text-[10px] text-muted-foreground w-20 shrink-0">
                            {t(bar.labelKey)}
                          </span>
                          <div className="flex-1">
                            <div className="h-[5px] rounded-full bg-white/[0.04] overflow-hidden">
                              <div
                                className="h-full rounded-full transition-all duration-1000"
                                style={{ width: `${s.scores[bi] * 10}%`, background: bar.gradient, opacity: 0.85, boxShadow: `0 0 8px 1px ${bar.glow}` }}
                              />
                            </div>
                          </div>
                          <span className="text-[10px] font-semibold text-foreground tabular-nums w-6 text-right">
                            {s.scores[bi]}
                          </span>
                        </div>
                      ))}
                    </div>

                    {/* Overall score */}
                    <div className="mt-4 flex items-center gap-2 pt-3 border-t border-border/20">
                      <span className="text-[10px] text-muted-foreground">
                        {t("card.overall")}
                      </span>
                      <div className="flex-1 h-2 rounded-full bg-white/[0.04] overflow-hidden">
                        <div
                          className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500 transition-all duration-1000"
                          style={{ width: `${s.score}%`, opacity: 0.9 }}
                        />
                      </div>
                      <span className="text-sm font-bold tabular-nums text-primary">
                        {s.score}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>

        {/* Dot indicators */}
        <div className="flex items-center justify-center gap-1.5 mt-6">
          {SAMPLES.map((_, i) => (
            <button
              key={i}
              className={`h-1.5 rounded-full transition-all duration-500 ${
                i === active
                  ? "w-5 bg-primary"
                  : "w-1.5 bg-muted-foreground/30 hover:bg-muted-foreground/50"
              }`}
              onClick={() => setActive(i)}
              aria-label={`Sample ${i + 1}`}
            />
          ))}
        </div>
      </div>

      {/* Bottom spacer */}
      <div className="h-24" />
    </section>
  );
}
