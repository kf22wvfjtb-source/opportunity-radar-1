import { DollarSign } from "lucide-react";
import { Badge } from "@/components/ui/badge";

interface CostBadgeProps {
  costUsd: number;
  className?: string;
}

export function CostBadge({ costUsd, className }: CostBadgeProps) {
  const formatted = costUsd < 0.01
    ? "<$0.01"
    : `$${costUsd.toFixed(3)}`;

  return (
    <Badge variant="outline" className={className}>
      <DollarSign className="size-3 mr-0.5" />
      {formatted}
    </Badge>
  );
}
