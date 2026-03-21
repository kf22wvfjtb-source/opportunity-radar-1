import { useTranslation } from "react-i18next";
import { useInView } from "@/hooks/use-in-view";
import { cn } from "@/lib/utils";
import { ArrowRight } from "lucide-react";

/* ── Fake forum post titles (decorative — always English since they
      represent Reddit/HN posts that entrepreneurs scroll through) ── */
const COL_A = [
  "Why is every SaaS tool subscription-based now?",
  "I'd pay $50/mo for something that does X properly",
  "Frustrated: 3 months building, zero users",
  "Best stack for a real-time analytics MVP?",
  "Looking for a better way to manage API keys",
  "How do you validate ideas before building?",
  "Show HN: My weekend side project",
  "Anyone else tired of slow CI/CD?",
];
const COL_B = [
  "Manual data entry is killing our productivity",
  "Is there an open-source alternative to Segment?",
  "My team wastes 2 hrs/day on status updates",
  "What tools do you use for user onboarding?",
  "Every project management tool sucks",
  "How I found my first 10 customers",
  "Struggling with Stripe integration in Next.js",
  "Need a lightweight CRM for solo founders",
];
const COL_C = [
  "Ask HN: What problem are you solving?",
  "Tired of paying $300/mo just for monitoring",
  "Why doesn't anyone build a good X?",
  "How do you handle multi-tenant auth?",
  "Revenue milestone: finally hit $1K MRR",
  "Is React Native still worth it in 2025?",
  "The hardest part of indie hacking is...",
  "I wish someone would build a tool for Y",
];
const COL_D = [
  "Built 3 products last year, all failed",
  "What's the best way to do i18n in React?",
  "Anyone using AI for customer support?",
  "How to go from 0 → 1 as a solo dev?",
  "Comparing Supabase vs Firebase for MVP",
  "Weekly feedback thread — what are you working on?",
  "I'd switch from Notion if something had better API",
  "Spent 6 months building something nobody wants",
];

const COLUMNS = [COL_A, COL_B, COL_C, COL_D];
const DURATIONS = [28, 22, 32, 26]; // varied speeds for organic feel

export default function ProblemSection() {
  const { t } = useTranslation();
  const { ref, visible } = useInView();

  const stats = [
    {
      before: t("landing.pain.stat1Before"),
      after: t("landing.pain.stat1After"),
      beforeLabel: t("landing.pain.stat1BeforeLabel"),
      afterLabel: t("landing.pain.stat1AfterLabel"),
    },
    {
      before: t("landing.pain.stat2Before"),
      after: t("landing.pain.stat2After"),
      beforeLabel: t("landing.pain.stat2BeforeLabel"),
      afterLabel: t("landing.pain.stat2AfterLabel"),
    },
    {
      before: t("landing.pain.stat3Before"),
      after: t("landing.pain.stat3After"),
      beforeLabel: t("landing.pain.stat3BeforeLabel"),
      afterLabel: t("landing.pain.stat3AfterLabel"),
    },
  ];

  return (
    <section ref={ref} className="py-32 sm:py-40 px-6" aria-label="Problem and solution comparison">
      <div className="max-w-5xl mx-auto">
        {/* ── Large blockquote with decorative mark ── */}
        <div
          className={cn(
            "relative transition-all duration-1000",
            visible ? "opacity-100 translate-y-0" : "opacity-0 translate-y-8",
          )}
        >
          <span className="absolute -top-8 -left-2 sm:-left-6 text-[120px] sm:text-[160px] leading-none text-primary/10 font-serif select-none pointer-events-none">
            &ldquo;
          </span>
          <blockquote className="relative text-2xl sm:text-3xl md:text-4xl lg:text-5xl font-medium text-muted-foreground leading-snug">
            <span className="text-foreground">{t("landing.pain.quoteHighlight")}</span>{" "}
            {t("landing.pain.quoteRest")}
          </blockquote>
        </div>

        {/* ── Scrolling post wall — information overload ── */}
        <div
          className={cn(
            "relative mt-20 sm:mt-24 h-[280px] sm:h-[320px] overflow-hidden rounded-2xl transition-all duration-1000 delay-300",
            visible ? "opacity-100" : "opacity-0",
          )}
        >
          {/* Top + bottom gradient masks */}
          <div className="absolute inset-x-0 top-0 h-24 bg-gradient-to-b from-background to-transparent z-10 pointer-events-none" />
          <div className="absolute inset-x-0 bottom-0 h-24 bg-gradient-to-t from-background to-transparent z-10 pointer-events-none" />
          {/* Left + right gradient masks */}
          <div className="absolute inset-y-0 left-0 w-12 bg-gradient-to-r from-background to-transparent z-10 pointer-events-none" />
          <div className="absolute inset-y-0 right-0 w-12 bg-gradient-to-l from-background to-transparent z-10 pointer-events-none" />

          <div className="flex gap-3 sm:gap-4 h-full">
            {COLUMNS.map((posts, colIdx) => (
              <div
                key={colIdx}
                className="flex-1 overflow-hidden"
              >
                {/* Double the posts for seamless loop */}
                <div
                  className="animate-scroll-up flex flex-col gap-2.5 sm:gap-3"
                  style={{ "--scroll-duration": `${DURATIONS[colIdx]}s` } as React.CSSProperties}
                >
                  {[...posts, ...posts].map((title, i) => (
                    <div
                      key={i}
                      className="px-3 py-2.5 rounded-lg border border-border/20 bg-card/20 text-[11px] sm:text-xs text-muted-foreground/40 leading-relaxed select-none"
                    >
                      {title}
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* ── Big number contrasts ── */}
        <div
          className={cn(
            "mt-20 sm:mt-24 grid gap-8 sm:gap-6 md:grid-cols-3 transition-all duration-1000 delay-500",
            visible ? "opacity-100 translate-y-0" : "opacity-0 translate-y-8",
          )}
        >
          {stats.map((s, i) => (
            <div
              key={i}
              className="flex items-center gap-4 sm:gap-5"
              style={{ transitionDelay: `${600 + i * 150}ms` }}
            >
              {/* Before */}
              <div className="text-center shrink-0">
                <div className="text-2xl sm:text-3xl md:text-4xl font-bold text-red-500/70 tabular-nums">
                  {s.before}
                </div>
                <div className="mt-1 text-[10px] sm:text-xs text-muted-foreground/50">
                  {s.beforeLabel}
                </div>
              </div>

              <ArrowRight className="w-4 h-4 text-muted-foreground/30 shrink-0" />

              {/* After */}
              <div className="text-center shrink-0">
                <div className="text-2xl sm:text-3xl md:text-4xl font-bold text-green-500 tabular-nums">
                  {s.after}
                </div>
                <div className="mt-1 text-[10px] sm:text-xs text-muted-foreground">
                  {s.afterLabel}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
