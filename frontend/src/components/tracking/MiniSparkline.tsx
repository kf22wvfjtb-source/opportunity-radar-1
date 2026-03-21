import type { OpportunitySnapshot } from "@/api/types"

interface MiniSparklineProps {
  snapshots: OpportunitySnapshot[]
  width?: number
  height?: number
}

export default function MiniSparkline({ snapshots, width = 56, height = 16 }: MiniSparklineProps) {
  if (snapshots.length < 2) return null

  const scores = snapshots.map(s => s.score ?? 0)
  const min = Math.min(...scores)
  const max = Math.max(...scores)
  const range = max - min || 1

  const padding = 2
  const chartW = width - padding * 2
  const chartH = height - padding * 2

  const polyline = scores.map((score, i) => {
    const x = padding + (i / (scores.length - 1)) * chartW
    const y = padding + chartH - ((score - min) / range) * chartH
    return `${x},${y}`
  }).join(" ")

  return (
    <svg width={width} height={height} className="shrink-0 opacity-30">
      <polyline points={polyline} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}
