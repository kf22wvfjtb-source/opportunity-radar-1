import { useState } from "react";
import type { Opportunity } from "@/api/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { Star, TrendingUp, TrendingDown, Minus } from "lucide-react";

interface WorkspaceHeaderProps {
  opp: Opportunity;
  onStatusUpdate: (status: string) => Promise<void> | void;
}

function scoreColor(score: number) {
  return score >= 80
    ? "text-green-500"
    : score >= 60
      ? "text-amber-500"
      : "text-red-500";
}

function scoreRingColor(score: number) {
  return score >= 80
    ? "ring-green-500/30 bg-green-500/10"
    : score >= 60
      ? "ring-amber-500/30 bg-amber-500/10"
      : "ring-red-500/30 bg-red-500/10";
}

function trendIcon(direction: string) {
  switch (direction) {
    case "rising":
      return <TrendingUp className="size-3" />;
    case "declining":
      return <TrendingDown className="size-3" />;
    default:
      return <Minus className="size-3" />;
  }
}

function trendBadgeClass(direction: string) {
  switch (direction) {
    case "rising":
      return "border-green-500/50 text-green-600 dark:text-green-400";
    case "declining":
      return "border-red-500/50 text-red-600 dark:text-red-400";
    default:
      return "border-border text-muted-foreground";
  }
}

const RELEVANCE_LABELS: Record<string, string> = {
  core_match: "核心匹配",
  adjacent: "相邻机会",
  discovery: "探索发现",
};

const CATEGORY_LABELS: Record<string, string> = {
  consumer_lifestyle: "消费生活",
  local_business: "本地商业",
  education: "教育",
  health: "健康",
  creator_economy: "创作者经济",
  fintech: "金融科技",
  food_hospitality: "餐饮酒店",
  family_parenting: "家庭育儿",
  travel: "旅行",
  productivity: "效率工具",
  ai_app: "AI 应用",
  saas: "SaaS",
  mobile_app: "移动应用",
  devtools: "开发工具",
  automation: "自动化",
  other: "其他",
};

const PAIN_TYPE_LABELS: Record<string, string> = {
  pain_point: "痛点",
  solution_request: "求解方案",
  willingness_to_pay: "愿意付费",
  feature_request: "功能需求",
  workaround: "临时方案",
  market_validation: "市场验证",
};

const TREND_LABELS: Record<string, string> = {
  new: "新出现",
  rising: "上升中",
  stable: "平稳",
  declining: "下降中",
};

const EFFORT_LABELS: Record<string, string> = {
  days: "< 1 周",
  one_two_weeks: "1-2 周",
  month: "~1 个月",
  months: "数月",
};

function daysSince(dateStr: string): number {
  const then = new Date(dateStr).getTime();
  const now = Date.now();
  return Math.max(0, Math.floor((now - then) / (1000 * 60 * 60 * 24)));
}

export function WorkspaceHeader({ opp, onStatusUpdate }: WorkspaceHeaderProps) {
  const [optimisticStatus, setOptimisticStatus] = useState<string | null>(null);
  const displayStatus = optimisticStatus ?? opp.status;
  const isStarred = displayStatus === "starred";

  const roundedScore = Math.round(opp.overall_score);
  const platforms = Object.keys(opp.source_platforms || {});

  async function handleToggleTracking() {
    const newStatus = isStarred ? "new" : "starred";
    setOptimisticStatus(newStatus);
    try {
      await onStatusUpdate(newStatus);
    } catch {
      setOptimisticStatus(null);
    }
  }

  return (
    <div className="flex gap-6 items-start">
      {/* Score ring */}
      <div
        className={cn(
          "flex items-center justify-center w-16 h-16 rounded-full ring-2 shrink-0",
          scoreRingColor(roundedScore),
        )}
      >
        <span
          className={cn(
            "text-xl font-bold tabular-nums",
            scoreColor(roundedScore),
          )}
        >
          {roundedScore}
        </span>
      </div>

      {/* Center: title + description + tags */}
      <div className="flex-1 min-w-0">
        <h1 className="text-xl font-bold text-foreground leading-tight">
          {opp.title}
        </h1>
        <p className="text-sm text-muted-foreground mt-1 leading-relaxed">
          {opp.one_liner}
        </p>

        {/* Tags row */}
        <div className="flex items-center gap-2 mt-3 flex-wrap">
          <Badge variant="default">{CATEGORY_LABELS[opp.category] ?? opp.category}</Badge>

          {opp.pain_type && (
            <Badge variant="destructive">{PAIN_TYPE_LABELS[opp.pain_type] ?? opp.pain_type}</Badge>
          )}

          {opp.trend_direction && (
            <Badge
              variant="outline"
              className={cn(trendBadgeClass(opp.trend_direction))}
            >
              {trendIcon(opp.trend_direction)}
              {TREND_LABELS[opp.trend_direction] ?? opp.trend_direction}
            </Badge>
          )}

          {opp.estimated_effort && (
            <Badge variant="secondary">{EFFORT_LABELS[opp.estimated_effort] ?? opp.estimated_effort}</Badge>
          )}

          {opp.relevance_type && RELEVANCE_LABELS[opp.relevance_type] && (
            <Badge variant="outline">
              {RELEVANCE_LABELS[opp.relevance_type]}
            </Badge>
          )}

          {platforms.slice(0, 3).map((platform) => (
            <Badge
              key={platform}
              variant="outline"
              className="text-xs"
            >
              {platform}
            </Badge>
          ))}
          {platforms.length > 3 && (
            <Badge variant="outline" className="text-xs">
              +{platforms.length - 3}
            </Badge>
          )}
        </div>
      </div>

      {/* Right side: tracking button */}
      <div className="flex flex-col items-end shrink-0 gap-1">
        <Button
          variant={isStarred ? "default" : "outline"}
          size="sm"
          onClick={handleToggleTracking}
          className={cn(
            isStarred &&
              "bg-amber-500 hover:bg-amber-600 text-white",
          )}
        >
          <Star
            className={cn(
              "size-4",
              isStarred && "fill-current",
            )}
          />
          {isStarred ? "追踪中" : "加入追踪"}
        </Button>
        {isStarred && (
          <span className="text-xs text-muted-foreground">
            追踪于 {daysSince(opp.created_at)} 天前
          </span>
        )}
      </div>
    </div>
  );
}
