import { useTranslation } from "react-i18next";
import { useInView } from "@/hooks/use-in-view";
import { cn } from "@/lib/utils";

interface FeatureSectionProps {
  id: string;
  number: string;
  titleKey: string;
  descKey: string;
  subFeatures: Array<{ labelKey: string }>;
  children: React.ReactNode;
  reverse?: boolean;
}

export default function FeatureSection({
  id,
  number,
  titleKey,
  descKey,
  subFeatures,
  children,
  reverse,
}: FeatureSectionProps) {
  const { t } = useTranslation();
  const { ref, visible } = useInView("-80px");

  return (
    <section id={id} ref={ref} className="py-40 px-6" aria-label={t(titleKey)}>
      <div
        className={cn(
          "max-w-6xl mx-auto grid grid-cols-1 lg:grid-cols-2 gap-16 items-center",
          reverse && "lg:[direction:rtl] lg:[&>*]:[direction:ltr]",
        )}
      >
        {/* Text side */}
        <div
          className={cn(
            "transition-all duration-1000",
            visible ? "opacity-100 translate-y-0" : "opacity-0 translate-y-8",
          )}
        >
          <div className="text-xs font-mono text-muted-foreground tracking-widest uppercase">
            {number}
          </div>
          <h2 className="mt-4 text-3xl sm:text-4xl md:text-5xl font-bold text-foreground leading-tight whitespace-pre-line">
            {t(titleKey)}
          </h2>
          <p className="mt-4 text-base sm:text-lg text-muted-foreground leading-relaxed max-w-lg">
            {t(descKey)}
          </p>
          {subFeatures.length > 0 && (
            <div className="mt-8 flex flex-wrap gap-3">
              {subFeatures.map((sf, i) => (
                <h3
                  key={i}
                  className="px-3 py-1.5 rounded-lg text-xs font-medium bg-muted text-muted-foreground border border-border/50"
                >
                  {t(sf.labelKey)}
                </h3>
              ))}
            </div>
          )}
        </div>

        {/* Mockup side */}
        <div
          className={cn(
            "transition-all duration-1000 delay-200",
            visible ? "opacity-100 translate-y-0" : "opacity-0 translate-y-8",
          )}
        >
          {children}
        </div>
      </div>
    </section>
  );
}
