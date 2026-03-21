import { useState } from "react";
import { useTranslation } from "react-i18next";
import { ChevronDown, ChevronRight } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { PLATFORM_META } from "./platformMeta";

interface Props {
  platform: string;
}

export function PlatformInfoPanel({ platform }: Props) {
  const { t } = useTranslation();
  const meta = PLATFORM_META[platform];
  const [showDetails, setShowDetails] = useState(false);

  if (!meta) return null;

  const hasDetails = meta.howItWorks && meta.howItWorks.length > 0;

  return (
    <div className="border rounded-lg p-4 bg-muted/30 space-y-3">
      {/* Header badges */}
      <div className="flex items-center gap-3 flex-wrap">
        <h3 className="text-lg font-semibold">{meta.label}</h3>
        <Badge variant="outline">{meta.apiType}</Badge>
        {meta.rateLimit && (
          <Badge variant="secondary">{meta.rateLimit}</Badge>
        )}
        <Badge variant={meta.authRequired ? "destructive" : "default"}>
          {t("admin.auth")}: {meta.authRequired ? t("admin.authYes") : t("admin.authNo")}
        </Badge>
        <Badge variant="outline">{meta.language.toUpperCase()}</Badge>
      </div>

      {/* Pros / Cons */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm">
        {meta.pros.length > 0 && (
          <div>
            <span className="font-medium text-green-600 dark:text-green-400">
              {t("admin.pros")}
            </span>
            <ul className="mt-1 space-y-0.5">
              {meta.pros.map((p, i) => (
                <li key={i} className="text-muted-foreground flex gap-1.5">
                  <span className="text-green-500 shrink-0">+</span>
                  <span>{p}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
        {meta.cons.length > 0 && (
          <div>
            <span className="font-medium text-red-600 dark:text-red-400">
              {t("admin.cons")}
            </span>
            <ul className="mt-1 space-y-0.5">
              {meta.cons.map((c, i) => (
                <li key={i} className="text-muted-foreground flex gap-1.5">
                  <span className="text-red-500 shrink-0">-</span>
                  <span>{c}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {/* How It Works — collapsible */}
      {hasDetails && (
        <div className="border-t pt-3">
          <button
            onClick={() => setShowDetails(!showDetails)}
            className="flex items-center gap-1.5 text-sm font-medium text-foreground hover:text-primary transition-colors cursor-pointer"
          >
            {showDetails ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
            {t("admin.howItWorks")}
          </button>

          {showDetails && (
            <div className="mt-3 space-y-4 text-sm">
              {meta.howItWorks!.map((section, si) => (
                <div key={si}>
                  <h4 className="font-medium text-foreground mb-1.5">{section.title}</h4>
                  <ul className="space-y-1">
                    {section.items.map((item, ii) => (
                      <li key={ii} className="text-muted-foreground flex gap-2">
                        <span className="text-muted-foreground/50 shrink-0 select-none">
                          {item.match(/^\d+\./) ? "" : "\u2022"}
                        </span>
                        <span>{item}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
