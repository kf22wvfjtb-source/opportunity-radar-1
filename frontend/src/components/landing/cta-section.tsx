import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { ArrowRight } from "lucide-react";
import { useInView } from "@/hooks/use-in-view";
import { cn } from "@/lib/utils";

export default function CTASection() {
  const { t } = useTranslation();
  const { ref, visible } = useInView();

  return (
    <section ref={ref} className="py-48 px-6 text-center" aria-label="Call to action">
      <div
        className={cn(
          "max-w-3xl mx-auto transition-all duration-1000",
          visible ? "opacity-100 translate-y-0" : "opacity-0 translate-y-6",
        )}
      >
        <h2 className="text-3xl sm:text-4xl md:text-5xl font-bold text-foreground leading-tight">
          {t("landing.cta.title")}
        </h2>
        <div className="mt-10">
          <Button size="lg" className="rounded-xl px-8 gap-2 text-base" asChild>
            <Link to={`/register${window.location.search}`}>
              {t("landing.cta.button")}
              <ArrowRight className="w-4 h-4" />
            </Link>
          </Button>
        </div>
      </div>
    </section>
  );
}
