import { useTranslation } from "react-i18next";
import { useInView } from "@/hooks/use-in-view";
import { cn } from "@/lib/utils";

const CASE_STUDIES = [
  {
    name: "OpenClaw",
    creator: "Peter Steinberger",
    i18nKey: "openclaw",
    result: "242K+",

    image: "/cases/steipete.png",
    imageRound: false,
    accent: "from-yellow-500/20 to-orange-500/20",
    border: "border-yellow-500/20",
    highlight: "text-yellow-400",
  },
  {
    name: "Lovable",
    creator: "Anton Osika",
    i18nKey: "lovable",
    result: "$300M",

    image: "/cases/lovable.png",
    imageRound: false,
    accent: "from-pink-500/20 to-rose-500/20",
    border: "border-pink-500/20",
    highlight: "text-pink-400",
  },
  {
    name: "Claude Cowork",
    creator: "Anthropic",
    i18nKey: "cowork",
    result: "0",

    image: "/cases/anthropics.png",
    imageRound: false,
    accent: "from-amber-500/20 to-yellow-500/20",
    border: "border-amber-500/20",
    highlight: "text-amber-400",
  },
  {
    name: "Base44",
    creator: "Maor Shlomo",
    i18nKey: "base44",
    result: "$80M",

    image: "/cases/base44.png",
    imageRound: false,
    accent: "from-emerald-500/20 to-green-500/20",
    border: "border-emerald-500/20",
    highlight: "text-emerald-400",
  },
  {
    name: "Marc Lou",
    creator: "Marc Lou",
    i18nKey: "marclou",
    result: "$1.03M",

    image: "/cases/marclou.png",
    imageRound: true,
    accent: "from-violet-500/20 to-purple-500/20",
    border: "border-violet-500/20",
    highlight: "text-violet-400",
  },
  {
    name: "ShipFast",
    creator: "Marc Lou",
    i18nKey: "shipfast",
    result: "$1.5M+",

    image: "/cases/shipfast.png",
    imageRound: false,
    accent: "from-blue-500/20 to-cyan-500/20",
    border: "border-blue-500/20",
    highlight: "text-blue-400",
  },
];

// Duplicate for seamless loop
const SCROLLING_CASES = [...CASE_STUDIES, ...CASE_STUDIES];

export default function EraSection() {
  const { t } = useTranslation();
  const { ref, visible } = useInView();

  return (
    <section ref={ref} className="py-32 sm:py-40" aria-label="AI era success stories">
      <div className="max-w-4xl mx-auto text-center px-6">
        <p
          className={cn(
            "text-2xl sm:text-3xl md:text-4xl lg:text-5xl font-bold text-foreground leading-snug tracking-tight transition-all duration-1000",
            visible ? "opacity-100 translate-y-0" : "opacity-0 translate-y-8",
          )}
        >
          {t("landing.era.line1")}
        </p>
      </div>

      {/* Horizontally scrolling case study cards */}
      <div
        className={cn(
          "mt-14 relative overflow-hidden transition-all duration-1000 delay-300",
          visible ? "opacity-100 translate-y-0" : "opacity-0 translate-y-8",
        )}
      >
        {/* Left gradient mask */}
        <div className="pointer-events-none absolute left-0 top-0 bottom-0 w-16 sm:w-32 z-10 bg-gradient-to-r from-background to-transparent" />
        {/* Right gradient mask */}
        <div className="pointer-events-none absolute right-0 top-0 bottom-0 w-16 sm:w-32 z-10 bg-gradient-to-l from-background to-transparent" />

        <div
          className="flex gap-5 animate-scroll-left w-max"
          style={{ "--scroll-duration": "40s" } as React.CSSProperties}
        >
          {SCROLLING_CASES.map((c, i) => (
            <div
              key={`${c.name}-${i}`}
              className={cn(
                "flex-shrink-0 w-[300px] sm:w-[340px] rounded-2xl border bg-gradient-to-br p-5 sm:p-6 backdrop-blur-sm",
                c.border,
                c.accent,
              )}
            >
              {/* Header: logo + name + team */}
              <div className="flex items-center gap-3 mb-3">
                <img
                  src={c.image}
                  alt={c.name}
                  className={cn(
                    "w-10 h-10 object-cover",
                    c.imageRound ? "rounded-full" : "rounded-xl",
                  )}
                />
                <div className="min-w-0">
                  <h4 className="font-semibold text-foreground text-sm">
                    {c.name}
                  </h4>
                  <p className="text-xs text-muted-foreground truncate">
                    {c.creator} · {t(`landing.era.cases.${c.i18nKey}.team`)}
                  </p>
                </div>
              </div>

              {/* Description */}
              <p className="text-xs text-muted-foreground mb-4 leading-relaxed">
                {t(`landing.era.cases.${c.i18nKey}.desc`)}
              </p>

              {/* Big result number */}
              <div className="flex items-baseline gap-1.5 mb-3">
                <span className={cn("text-3xl font-bold font-mono tracking-tight", c.highlight)}>
                  {c.result}
                </span>
                <span className="text-sm text-muted-foreground font-medium">
                  {t(`landing.era.cases.${c.i18nKey}.resultLabel`)}
                </span>
              </div>

              {/* Detail + time */}
              <div className="flex items-center justify-between text-xs text-muted-foreground pt-3 border-t border-white/[0.06]">
                <span className="leading-relaxed">{t(`landing.era.cases.${c.i18nKey}.detail`)}</span>
                <span className="font-mono opacity-60 shrink-0 ml-3">
                  {t(`landing.era.cases.${c.i18nKey}.time`)}
                </span>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Conclusion */}
      <div className="max-w-4xl mx-auto text-center px-6">
        <p
          className={cn(
            "mt-16 text-2xl sm:text-3xl md:text-4xl font-medium text-muted-foreground leading-snug transition-all duration-1000 delay-500",
            visible ? "opacity-100 translate-y-0" : "opacity-0 translate-y-6",
          )}
        >
          {t("landing.era.line3a")}
          <br />
          {t("landing.era.line3b")}
          <span className="text-foreground font-bold">
            {t("landing.era.line3highlight")}
          </span>
        </p>
      </div>
    </section>
  );
}
