import { useTranslation } from "react-i18next";
import { useInView } from "@/hooks/use-in-view";
import { cn } from "@/lib/utils";

const STATS = [
  { valueKey: "landing.stats.stat1Value", labelKey: "landing.stats.stat1Label" },
  { valueKey: "landing.stats.stat2Value", labelKey: "landing.stats.stat2Label" },
  { valueKey: "landing.stats.stat3Value", labelKey: "landing.stats.stat3Label" },
];

export default function StatsBar() {
  const { t } = useTranslation();
  const { ref, visible } = useInView("-40px");

  return (
    <section ref={ref} className="py-16 border-y border-border/30" aria-label="Platform statistics">
      <div className="max-w-4xl mx-auto px-6 flex items-center justify-center gap-12 sm:gap-20">
        {STATS.map((stat, i) => (
          <div
            key={i}
            className={cn(
              "text-center transition-all duration-700",
              visible
                ? "opacity-100 translate-y-0"
                : "opacity-0 translate-y-3",
            )}
            style={{ transitionDelay: `${i * 150}ms` }}
          >
            <div className="text-3xl sm:text-4xl font-bold text-foreground tabular-nums">
              {t(stat.valueKey)}
            </div>
            <div className="text-xs sm:text-sm text-muted-foreground mt-1">
              {t(stat.labelKey)}
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
