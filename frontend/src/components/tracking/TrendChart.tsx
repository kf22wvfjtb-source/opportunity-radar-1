import { useState } from "react"
import type { OpportunitySnapshot } from "@/api/types"

interface TrendChartProps {
  snapshots: OpportunitySnapshot[]
  height?: number
}

export default function TrendChart({ snapshots, height = 100 }: TrendChartProps) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null)

  if (snapshots.length < 2) {
    return (
      <div style={{ height }} className="flex items-center justify-center text-sm text-muted-foreground">
        Not enough data to show trend
      </div>
    )
  }

  const scores = snapshots.map(s => s.score ?? 0)
  const min = Math.min(...scores) - 5
  const max = Math.max(...scores) + 5
  const range = max - min || 1

  const width = 600
  const padX = 40
  const padY = 12
  const chartW = width - padX * 2
  const chartH = height - padY * 2

  const points = scores.map((score, i) => ({
    x: padX + (i / (scores.length - 1)) * chartW,
    y: padY + chartH - ((score - min) / range) * chartH,
    score,
    date: snapshots[i].date,
  }))

  const polyline = points.map(p => `${p.x},${p.y}`).join(" ")
  const areaPoints = `${padX},${padY + chartH} ${polyline} ${padX + chartW},${padY + chartH}`

  const labelCount = Math.min(5, snapshots.length)
  const labelIndices = Array.from({ length: labelCount }, (_, i) =>
    Math.round((i / (labelCount - 1)) * (snapshots.length - 1))
  )

  return (
    <div className="relative w-full">
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full" style={{ height }}>
        <defs>
          <linearGradient id="trendFill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="rgb(59, 130, 246)" stopOpacity="0.25" />
            <stop offset="100%" stopColor="rgb(59, 130, 246)" stopOpacity="0.02" />
          </linearGradient>
        </defs>
        <polygon points={areaPoints} fill="url(#trendFill)" />
        <polyline points={polyline} fill="none" stroke="rgb(59, 130, 246)" strokeWidth="2" strokeLinejoin="round" />
        {points.map((p, i) => (
          <circle
            key={i}
            cx={p.x}
            cy={p.y}
            r={hoverIdx === i ? 4 : 2.5}
            fill={hoverIdx === i ? "rgb(59, 130, 246)" : "rgb(30, 64, 175)"}
            stroke="rgb(59, 130, 246)"
            strokeWidth="1"
            className="cursor-pointer"
            onMouseEnter={() => setHoverIdx(i)}
            onMouseLeave={() => setHoverIdx(null)}
          />
        ))}
        {labelIndices.map(idx => (
          <text
            key={idx}
            x={points[idx].x}
            y={height - 1}
            textAnchor="middle"
            className="fill-muted-foreground"
            fontSize="10"
          >
            {snapshots[idx].date.slice(5)}
          </text>
        ))}
      </svg>
      {hoverIdx !== null && (
        <div
          className="absolute -top-8 px-2 py-1 rounded bg-popover border border-border text-xs shadow-md pointer-events-none"
          style={{ left: `${(points[hoverIdx].x / width) * 100}%`, transform: "translateX(-50%)" }}
        >
          {points[hoverIdx].date}: {points[hoverIdx].score}
        </div>
      )}
    </div>
  )
}
