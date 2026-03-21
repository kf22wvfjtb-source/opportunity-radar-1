import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { useParams, useNavigate } from "react-router-dom"
import { ArrowLeft, Loader2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs"
import { opportunityApi, meApi, interactionApi } from "@/api/endpoints"
import type { Opportunity, OpportunitySnapshot, OpportunityDelta, SourcePost } from "@/api/types"
import { WorkspaceHeader } from "@/components/workspace/WorkspaceHeader"
import { DeltaBanner } from "@/components/workspace/DeltaBanner"
import { ActionGuideTab } from "@/components/workspace/ActionGuideTab"
import { OpportunityInfoTab } from "@/components/workspace/OpportunityInfoTab"
import { TrendDynamicsTab } from "@/components/workspace/TrendDynamicsTab"

export default function OpportunityWorkspace() {
  const { t } = useTranslation()
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()

  const [opportunity, setOpportunity] = useState<Opportunity | null>(null)
  const [snapshots, setSnapshots] = useState<OpportunitySnapshot[]>([])
  const [sourcePosts, setSourcePosts] = useState<SourcePost[]>([])
  const [delta, setDelta] = useState<OpportunityDelta | null>(null)
  const [note, setNote] = useState<string>("")
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!id) return

    // Fetch all data in parallel
    Promise.all([
      opportunityApi.get(id),
      opportunityApi.getTrend(id),
      opportunityApi.getSourcePosts(id),
      opportunityApi.getDelta(id),
      meApi.getNote(id),
    ])
      .then(([oppRes, trendRes, postsRes, deltaRes, noteRes]) => {
        setOpportunity(oppRes.data)
        setSnapshots(trendRes.data)
        setSourcePosts(postsRes.data)
        setDelta(deltaRes.data)
        setNote(noteRes.data.content ?? "")

        // Record view interaction AFTER data loads to avoid corrupting delta
        interactionApi.record({ opportunity_id: id, action: "view" }).catch(() => {})
      })
      .catch(() => {
        setError("Opportunity not found")
      })
      .finally(() => {
        setLoading(false)
      })
  }, [id])

  if (loading) {
    return (
      <div className="flex items-center justify-center py-32">
        <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
      </div>
    )
  }

  if (error || !opportunity) {
    return (
      <div className="max-w-[960px] mx-auto p-6 space-y-4">
        <Button variant="ghost" size="sm" onClick={() => navigate("/my-opportunities")}>
          <ArrowLeft className="size-4 mr-1" />
          {t("workspace.backToOpportunities")}
        </Button>
        <p className="text-sm text-muted-foreground">{error || t("workspace.notFound")}</p>
      </div>
    )
  }

  return (
    <div className="max-w-[960px] mx-auto p-6 space-y-6">
      {/* Back button */}
      <Button variant="ghost" size="sm" onClick={() => navigate("/my-opportunities")}>
        <ArrowLeft className="size-4 mr-1" />
        {t("workspace.backToOpportunities")}
      </Button>

      {/* Header */}
      <WorkspaceHeader
        opp={opportunity}
        onStatusUpdate={async (status) => {
          const res = await opportunityApi.updateStatus(opportunity.id, status)
          setOpportunity(res.data)
        }}
      />

      {/* Delta banner */}
      {delta && <DeltaBanner delta={delta} />}

      {/* Tabs */}
      <Tabs defaultValue="action">
        <TabsList variant="line" className="border-b border-border">
          <TabsTrigger value="action">{t("workspace.tabs.action")}</TabsTrigger>
          <TabsTrigger value="detail">{t("workspace.tabs.detail")}</TabsTrigger>
          <TabsTrigger value="trend">
            {t("workspace.tabs.trend")}
            {delta?.new_posts && delta.new_posts > 0 && (
              <Badge variant="secondary" className="ml-1.5 text-[10px] px-1.5 py-0">
                +{delta.new_posts}
              </Badge>
            )}
          </TabsTrigger>
        </TabsList>

        <TabsContent value="action" className="mt-7">
          <ActionGuideTab opp={opportunity} note={note} setNote={setNote} />
        </TabsContent>

        <TabsContent value="detail" className="mt-7">
          <OpportunityInfoTab opp={opportunity} />
        </TabsContent>

        <TabsContent value="trend" className="mt-7">
          <TrendDynamicsTab
            opp={opportunity}
            trend={snapshots}
            sourcePosts={sourcePosts}
            lastViewedAt={delta?.last_viewed_at ?? null}
            newPlatforms={delta?.new_platforms ?? null}
          />
        </TabsContent>
      </Tabs>
    </div>
  )
}
