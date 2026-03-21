import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import type { SourcePost } from "@/api/types"
import { opportunityApi } from "@/api/endpoints"
import { ExternalLink } from "lucide-react"

interface RecentSignalsProps {
  opportunityId: string
}

function timeAgo(dateStr: string | null, t: (key: string, opts?: Record<string, unknown>) => string): string {
  if (!dateStr) return ""
  const days = Math.floor((Date.now() - new Date(dateStr).getTime()) / (1000 * 60 * 60 * 24))
  if (days === 0) return t("trend.today", { defaultValue: "today" })
  return t("trend.daysAgo", { count: days, defaultValue: `${days}d ago` })
}

export default function RecentSignals({ opportunityId }: RecentSignalsProps) {
  const { t } = useTranslation()
  const [posts, setPosts] = useState<SourcePost[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    opportunityApi
      .getSourcePosts(opportunityId, 5)
      .then(res => setPosts(res.data))
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [opportunityId])

  if (loading) {
    return <div className="text-xs text-muted-foreground py-2">{t("common.loading", "Loading...")}</div>
  }

  if (posts.length === 0) {
    return <div className="text-xs text-muted-foreground py-2">{t("trend.noSignals", "No source posts available")}</div>
  }

  return (
    <div className="space-y-2">
      <h4 className="text-xs font-medium text-muted-foreground">{t("trend.recentSignals", "Recent Signals")}</h4>
      {posts.map(post => (
        <div key={post.source_id} className="flex items-start gap-2 text-xs">
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-1.5 text-muted-foreground">
              <span className="font-medium">{post.community || post.source}</span>
              <span>·</span>
              <span>{timeAgo(post.posted_at, t)}</span>
            </div>
            <p className="text-foreground/80 truncate">{post.title}</p>
            <div className="flex items-center gap-2 text-muted-foreground mt-0.5">
              {post.score > 0 && <span>{post.score} upvotes</span>}
              {post.num_comments > 0 && <span>{post.num_comments} comments</span>}
            </div>
          </div>
          <ExternalLink className="h-3 w-3 text-muted-foreground shrink-0 mt-1" />
        </div>
      ))}
    </div>
  )
}
