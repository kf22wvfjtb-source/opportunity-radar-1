import { useTranslation } from "react-i18next";

const PAIN_TYPE_COLORS: Record<string, string> = {
  pain_point: "bg-destructive/10 text-destructive",
  solution_request: "bg-primary/10 text-primary",
  willingness_to_pay: "bg-green-500/10 text-green-500",
  feature_request: "bg-purple-500/10 text-purple-500",
  workaround: "bg-amber-500/10 text-amber-500",
};

export default function PainTypeBadge({ painType }: { painType: string | null }) {
  const { t } = useTranslation();
  if (!painType) return null;
  const color = PAIN_TYPE_COLORS[painType] || "bg-muted text-muted-foreground";
  return (
    <span className={`px-2 py-0.5 rounded text-xs font-medium ${color}`}>
      {t(`painTypes.${painType}`, { defaultValue: painType })}
    </span>
  );
}
