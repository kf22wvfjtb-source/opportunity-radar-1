import { useTranslation } from "react-i18next";
import type { AdminPlatform } from "@/api/types";
import { cn } from "@/lib/utils";

const PLATFORM_META: Record<string, { label: string; order: number }> = {
  hn: { label: "Hacker News", order: 1 },
  v2ex: { label: "V2EX", order: 2 },
  reddit: { label: "Reddit", order: 3 },
  github: { label: "GitHub", order: 4 },
  stackoverflow: { label: "Stack Overflow", order: 5 },
  devto: { label: "Dev.to", order: 6 },
  lobsters: { label: "Lobsters", order: 7 },
  producthunt: { label: "Product Hunt", order: 8 },
  discourse: { label: "Discourse", order: 9 },
  freelancer: { label: "Freelancer", order: 10 },
  lemmy: { label: "Lemmy", order: 11 },
  juejin: { label: "Juejin", order: 12 },
  sspai: { label: "SSPAI", order: 13 },
  rss: { label: "RSS", order: 14 },
  jike: { label: "Jike", order: 15 },
};

interface Props {
  platforms: AdminPlatform[];
  selected: string | null;
  onSelect: (platform: string) => void;
}

export function PlatformList({ platforms, selected, onSelect }: Props) {
  const { t } = useTranslation();

  const sorted = [...platforms].sort((a, b) => {
    const oa = PLATFORM_META[a.platform]?.order ?? 99;
    const ob = PLATFORM_META[b.platform]?.order ?? 99;
    return oa - ob;
  });

  return (
    <div className="space-y-1">
      {sorted.map(p => {
        const active = p.sources.filter(s => s.is_active).length;
        const total = p.sources.length;
        const meta = PLATFORM_META[p.platform];

        return (
          <button
            key={p.platform}
            onClick={() => onSelect(p.platform)}
            className={cn(
              "w-full flex items-center justify-between rounded-md px-3 py-2 text-sm transition-colors",
              selected === p.platform
                ? "bg-accent text-accent-foreground"
                : "hover:bg-muted"
            )}
          >
            <span className="font-medium truncate">
              {meta?.label ?? p.platform}
            </span>
            <span className="text-xs text-muted-foreground ml-2 shrink-0">
              {t("admin.activeCount", { active, total })}
            </span>
          </button>
        );
      })}
    </div>
  );
}
