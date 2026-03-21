import { useTranslation } from "react-i18next";

const TREND_CONFIG: Record<string, { color: string; icon: string }> = {
  new: { color: "bg-primary/10 text-primary", icon: "+" },
  rising: { color: "bg-green-500/10 text-green-500", icon: "\u2191" },
  stable: { color: "bg-muted text-muted-foreground", icon: "\u2192" },
  declining: { color: "bg-destructive/10 text-destructive", icon: "\u2193" },
};

export default function TrendBadge({ direction }: { direction: string | null }) {
  const { t } = useTranslation();
  if (!direction) return null;
  const config = TREND_CONFIG[direction] || {
    color: "bg-muted text-muted-foreground",
    icon: "?",
  };
  return (
    <span className={`inline-flex items-center gap-0.5 px-2 py-0.5 rounded text-xs font-medium ${config.color}`}>
      <span className="text-[10px]">{config.icon}</span>
      {t(`trends.${direction}`, { defaultValue: direction })}
    </span>
  );
}
