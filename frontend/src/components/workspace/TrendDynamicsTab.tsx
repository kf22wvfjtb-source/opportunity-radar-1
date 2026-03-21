import { useMemo } from "react";
import { TrendingUp, Clock, LayoutGrid } from "lucide-react";
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from "recharts";
import type { Opportunity, OpportunitySnapshot, SourcePost } from "@/api/types";

interface TrendDynamicsTabProps {
  opp: Opportunity;
  trend: OpportunitySnapshot[];
  sourcePosts: SourcePost[];
  lastViewedAt: string | null;
  newPlatforms: string[] | null;
}

/* ───── helpers ───── */

function formatDate(iso: string): string {
  const d = new Date(iso);
  return `${String(d.getMonth() + 1).padStart(2, "0")}/${String(d.getDate()).padStart(2, "0")}`;
}

function formatRelativeDate(iso: string): string {
  const d = new Date(iso);
  const now = new Date();
  const diffMs = now.getTime() - d.getTime();
  const diffDays = Math.floor(diffMs / (1000 * 60 * 60 * 24));
  if (diffDays === 0) return "今天";
  if (diffDays === 1) return "昨天";
  if (diffDays < 7) return `${diffDays} 天前`;
  if (d.getFullYear() !== now.getFullYear()) {
    return `${d.getFullYear()}/${d.getMonth() + 1}/${d.getDate()}`;
  }
  return `${d.getMonth() + 1}/${d.getDate()}`;
}

/* ───── Signal Stats ───── */

function SignalStats({ opp }: { opp: Opportunity }) {
  const ds = opp.data_signals;

  const stats = [
    {
      value: ds?.post_count ?? null,
      label: "相关帖子",
      color: "text-emerald-500",
    },
    {
      value: ds?.total_upvotes ?? null,
      label: "总点赞",
      color: "text-blue-500",
    },
    {
      value: ds?.total_comments ?? null,
      label: "总评论",
      color: "text-amber-500",
    },
    {
      value: ds?.platform_count ?? null,
      label: "覆盖平台",
      color: "text-purple-500",
    },
  ];

  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
      {stats.map((s) => (
        <div
          key={s.label}
          className="border border-border rounded-xl p-4 text-center"
        >
          <div className={`text-2xl font-bold font-mono ${s.color}`}>
            {s.value !== null ? s.value.toLocaleString() : "\u2014"}
          </div>
          <div className="text-xs text-muted-foreground mt-1">{s.label}</div>
        </div>
      ))}
    </div>
  );
}

/* ───── Trend Chart ───── */

// shadcn dark-mode chart palette (--chart-2: teal/cyan)
const CHART_STROKE = "oklch(0.696 0.17 162.48)";
const GRID_COLOR = "oklch(1 0 0 / 8%)";
const AXIS_COLOR = "oklch(1 0 0 / 10%)";
const TEXT_COLOR = "oklch(0.708 0 0)";
const BG_COLOR = "oklch(0.205 0 0)";

function padTrendData(trend: OpportunitySnapshot[]) {
  const dataMap = new Map<string, OpportunitySnapshot>();
  for (const t of trend) {
    dataMap.set(t.date, t);
  }

  const days = Math.max(7, trend.length);
  const result: { date: string; posts: number }[] = [];
  const now = new Date();

  for (let i = days - 1; i >= 0; i--) {
    const d = new Date(now);
    d.setDate(d.getDate() - i);
    const iso = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    const snap = dataMap.get(iso);
    result.push({
      date: formatDate(iso),
      posts: snap?.post_count ?? 0,
    });
  }
  return result;
}

const CustomTooltip = ({ active, payload, label }: any) => {
  if (!active || !payload?.length) return null;
  return (
    <div
      style={{
        backgroundColor: "oklch(0.269 0 0)",
        border: "1px solid oklch(1 0 0 / 12%)",
        borderRadius: 8,
        padding: "8px 12px",
        fontSize: 12,
        color: "oklch(0.985 0 0)",
      }}
    >
      <div style={{ color: TEXT_COLOR, marginBottom: 4 }}>{label}</div>
      {payload.map((p: any) => (
        <div key={p.dataKey} style={{ color: p.color }}>
          {p.name}: {p.value}
        </div>
      ))}
    </div>
  );
};

function TrendChartSection({ trend }: { trend: OpportunitySnapshot[] }) {
  const chartData = useMemo(() => padTrendData(trend), [trend]);

  return (
    <div className="bg-card border border-border rounded-xl p-5">
      <div className="flex items-center gap-2 mb-4">
        <TrendingUp className="h-4 w-4 text-muted-foreground" />
        <h3 className="text-sm font-semibold">讨论热度趋势</h3>
      </div>

      {trend.length === 0 ? (
        <div className="h-[200px] flex items-center justify-center text-sm text-muted-foreground">
          暂无趋势数据
        </div>
      ) : (
        <ResponsiveContainer width="100%" height={200}>
          <AreaChart
            data={chartData}
            margin={{ top: 4, right: 12, bottom: 0, left: -20 }}
          >
            <defs>
              <linearGradient id="gradPosts" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor={CHART_STROKE} stopOpacity={0.4} />
                <stop offset="95%" stopColor={CHART_STROKE} stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <CartesianGrid
              vertical={false}
              stroke={GRID_COLOR}
              strokeDasharray="3 3"
            />
            <XAxis
              dataKey="date"
              tick={{ fontSize: 11, fill: TEXT_COLOR }}
              axisLine={{ stroke: AXIS_COLOR }}
              tickLine={false}
            />
            <YAxis
              tick={{ fontSize: 11, fill: TEXT_COLOR }}
              axisLine={false}
              tickLine={false}
              width={30}
              allowDecimals={false}
            />
            <Tooltip
              content={<CustomTooltip />}
              cursor={{ stroke: TEXT_COLOR, strokeWidth: 1, strokeDasharray: "4 4" }}
            />
            <Area
              type="monotone"
              dataKey="posts"
              name="帖子数"
              stroke={CHART_STROKE}
              strokeWidth={2.5}
              fillOpacity={1}
              fill="url(#gradPosts)"
              dot={{ r: 3, fill: CHART_STROKE, strokeWidth: 0 }}
              activeDot={{ r: 5, fill: CHART_STROKE, stroke: BG_COLOR, strokeWidth: 2 }}
            />
          </AreaChart>
        </ResponsiveContainer>
      )}
    </div>
  );
}

/* ───── Source Post Timeline ───── */

function SourcePostTimeline({
  sourcePosts,
  lastViewedAt,
}: {
  sourcePosts: SourcePost[];
  lastViewedAt: string | null;
}) {
  const sorted = useMemo(
    () =>
      [...sourcePosts].sort((a, b) => {
        if (!a.posted_at && !b.posted_at) return 0;
        if (!a.posted_at) return 1;
        if (!b.posted_at) return -1;
        return new Date(b.posted_at).getTime() - new Date(a.posted_at).getTime();
      }),
    [sourcePosts],
  );

  return (
    <div className="bg-card border border-border rounded-xl p-5">
      <div className="flex items-center gap-2 mb-4">
        <Clock className="h-4 w-4 text-muted-foreground" />
        <h3 className="text-sm font-semibold">源帖时间线</h3>
      </div>

      {sorted.length === 0 ? (
        <div className="py-8 text-center text-sm text-muted-foreground">
          暂无源帖数据
        </div>
      ) : (
        <div className="relative pl-6 max-h-[520px] overflow-y-auto">
          <div className="absolute left-[7px] top-1 bottom-1 w-0.5 bg-border" />

          {sorted.map((post, i) => {
            const isNew =
              post.posted_at &&
              lastViewedAt &&
              new Date(post.posted_at) > new Date(lastViewedAt);

            return (
              <div
                key={post.source_id}
                className={`relative pb-5 ${i === sorted.length - 1 ? "pb-0" : ""}`}
              >
                <div
                  className={`absolute -left-6 top-1.5 w-2.5 h-2.5 rounded-full ring-2 ring-background ${
                    isNew ? "bg-amber-500" : "bg-emerald-500"
                  }`}
                />

                <div>
                  <div className="flex items-center gap-2">
                    {post.posted_at && (
                      <span className="text-xs font-mono text-muted-foreground">
                        {formatRelativeDate(post.posted_at)}
                      </span>
                    )}
                    {isNew && (
                      <span className="text-[10px] font-medium bg-amber-500/20 text-amber-500 px-1.5 py-0.5 rounded">
                        新增
                      </span>
                    )}
                  </div>

                  <div className="text-sm font-medium mt-0.5">
                    {post.url ? (
                      <a
                        href={post.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-blue-400 underline underline-offset-2 decoration-blue-400/40 hover:decoration-blue-400"
                      >
                        {post.title} ↗
                      </a>
                    ) : (
                      post.title
                    )}
                  </div>

                  <div className="flex items-center gap-3 mt-1 text-xs text-muted-foreground">
                    <span>{post.source}/{post.community}</span>
                    <span>{"\u2191"} {post.score}</span>
                    <span>{"\uD83D\uDCAC"} {post.num_comments}</span>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

/* ───── Platform Distribution ───── */

function PlatformDistribution({
  platforms,
  newPlatforms,
}: {
  platforms: Record<string, number> | null;
  newPlatforms: string[] | null;
}) {
  const entries = useMemo(() => {
    if (!platforms) return [];
    return Object.entries(platforms).sort(([, a], [, b]) => b - a);
  }, [platforms]);

  return (
    <div className="bg-card border border-border rounded-xl p-5">
      <div className="flex items-center gap-2 mb-4">
        <LayoutGrid className="h-4 w-4 text-muted-foreground" />
        <h3 className="text-sm font-semibold">平台分布</h3>
      </div>

      {entries.length === 0 ? (
        <div className="py-8 text-center text-sm text-muted-foreground">
          暂无平台数据
        </div>
      ) : (
        <div className="flex flex-col gap-2 max-h-[520px] overflow-y-auto">
          {entries.map(([name, count]) => {
            const isNew = newPlatforms?.some(
              (p) => p === name || p.includes(name),
            );
            return (
              <div key={name} className="flex items-center justify-between bg-muted/50 rounded-lg px-4 py-3">
                <div className="flex items-center gap-2 text-sm text-foreground">
                  {name}
                  {isNew && (
                    <span className="text-[9px] font-semibold bg-amber-500/20 text-amber-500 px-1.5 py-0.5 rounded uppercase">
                      NEW
                    </span>
                  )}
                </div>
                <div className="text-base font-bold font-mono text-orange-400">
                  {count}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

/* ───── Main Export ───── */

export function TrendDynamicsTab({
  opp,
  trend,
  sourcePosts,
  lastViewedAt,
  newPlatforms,
}: TrendDynamicsTabProps) {
  return (
    <div className="space-y-5">
      <SignalStats opp={opp} />
      <TrendChartSection trend={trend} />
      <div className="grid grid-cols-1 md:grid-cols-[1.2fr_0.8fr] gap-4">
        <SourcePostTimeline sourcePosts={sourcePosts} lastViewedAt={lastViewedAt} />
        <PlatformDistribution platforms={opp.source_platforms} newPlatforms={newPlatforms} />
      </div>
    </div>
  );
}
