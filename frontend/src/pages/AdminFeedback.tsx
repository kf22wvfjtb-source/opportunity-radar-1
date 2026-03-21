import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { feedbackApi } from "@/api/endpoints"
import type { AdminFeedbackItem } from "@/api/types"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Textarea } from "@/components/ui/textarea"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { useToast } from "@/hooks/use-toast"

const TYPE_COLORS: Record<string, string> = {
  bug: "bg-red-500/10 text-red-500",
  suggestion: "bg-blue-500/10 text-blue-500",
  other: "bg-gray-500/10 text-gray-400",
}

const STATUS_COLORS: Record<string, string> = {
  pending: "bg-yellow-500/10 text-yellow-500",
  read: "bg-blue-500/10 text-blue-500",
  resolved: "bg-green-500/10 text-green-500",
  dismissed: "bg-gray-500/10 text-gray-400",
}

export default function AdminFeedback() {
  const { t } = useTranslation()
  const { toast } = useToast()
  const [items, setItems] = useState<AdminFeedbackItem[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [filterType, setFilterType] = useState<string>("all")
  const [filterStatus, setFilterStatus] = useState<string>("all")
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [editNote, setEditNote] = useState("")
  const [editStatus, setEditStatus] = useState("")
  const [saving, setSaving] = useState(false)
  const pageSize = 20

  const fetchData = async () => {
    const params: Record<string, string | number> = { page, page_size: pageSize }
    if (filterType !== "all") params.type = filterType
    if (filterStatus !== "all") params.status = filterStatus
    const resp = await feedbackApi.adminList(params)
    setItems(resp.data.items)
    setTotal(resp.data.total)
  }

  useEffect(() => { fetchData() }, [page, filterType, filterStatus])

  const handleExpand = (item: AdminFeedbackItem) => {
    if (expandedId === item.id) {
      setExpandedId(null)
    } else {
      setExpandedId(item.id)
      setEditNote(item.admin_note || "")
      setEditStatus(item.status)
    }
  }

  const handleSave = async (id: string) => {
    setSaving(true)
    try {
      const data: Record<string, string> = {}
      const current = items.find((i) => i.id === id)
      if (editStatus && editStatus !== current?.status) data.status = editStatus
      if (editNote !== (current?.admin_note || "")) data.admin_note = editNote
      if (Object.keys(data).length === 0) return

      await feedbackApi.adminUpdate(id, data)
      toast({ description: t("feedback.updated") })
      fetchData()
    } catch {
      toast({ description: t("feedback.updateError"), variant: "destructive" })
    } finally {
      setSaving(false)
    }
  }

  const totalPages = Math.ceil(total / pageSize)

  const formatTime = (iso: string) => {
    const d = new Date(iso)
    return d.toLocaleDateString() + " " + d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
  }

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">{t("nav.adminFeedback")}</h1>
        <Badge variant="secondary">{total}</Badge>
      </div>

      {/* Filters */}
      <div className="flex gap-3">
        <Select value={filterType} onValueChange={(v) => { setFilterType(v); setPage(1) }}>
          <SelectTrigger className="w-36">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">{t("feedback.allTypes")}</SelectItem>
            <SelectItem value="bug">{t("feedback.typeBug")}</SelectItem>
            <SelectItem value="suggestion">{t("feedback.typeSuggestion")}</SelectItem>
            <SelectItem value="other">{t("feedback.typeOther")}</SelectItem>
          </SelectContent>
        </Select>
        <Select value={filterStatus} onValueChange={(v) => { setFilterStatus(v); setPage(1) }}>
          <SelectTrigger className="w-36">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">{t("feedback.allStatuses")}</SelectItem>
            <SelectItem value="pending">{t("feedback.statusPending")}</SelectItem>
            <SelectItem value="read">{t("feedback.statusRead")}</SelectItem>
            <SelectItem value="resolved">{t("feedback.statusResolved")}</SelectItem>
            <SelectItem value="dismissed">{t("feedback.statusDismissed")}</SelectItem>
          </SelectContent>
        </Select>
      </div>

      {/* List */}
      <div className="space-y-2">
        {items.length === 0 && (
          <p className="text-muted-foreground text-center py-12">{t("feedback.noFeedback")}</p>
        )}
        {items.map((item) => (
          <div key={item.id} className="border rounded-lg">
            <button
              className="w-full text-left p-4 flex items-center gap-3 hover:bg-muted/50 transition-colors"
              onClick={() => handleExpand(item)}
            >
              <Badge className={TYPE_COLORS[item.type] || ""} variant="secondary">
                {t(`feedback.type${item.type.charAt(0).toUpperCase() + item.type.slice(1)}`)}
              </Badge>
              <span className="flex-1 font-medium truncate">{item.title}</span>
              <span className="text-sm text-muted-foreground">{item.user_display_name}</span>
              <span className="text-xs text-muted-foreground">{formatTime(item.created_at)}</span>
              <Badge className={STATUS_COLORS[item.status] || ""} variant="secondary">
                {t(`feedback.status${item.status.charAt(0).toUpperCase() + item.status.slice(1)}`)}
              </Badge>
            </button>
            {expandedId === item.id && (
              <div className="border-t p-4 space-y-4 bg-muted/30">
                <div>
                  <p className="text-sm text-muted-foreground mb-1">{item.user_email}</p>
                  <p className="whitespace-pre-wrap">{item.content}</p>
                  {item.screenshots && item.screenshots.length > 0 && (
                    <div className="flex gap-2 flex-wrap mt-3">
                      {item.screenshots.map((src, i) => (
                        <a key={i} href={src} target="_blank" rel="noopener noreferrer" className="block w-32 h-24 rounded-lg overflow-hidden border border-border hover:border-primary transition-colors">
                          <img src={src} alt={`Screenshot ${i + 1}`} className="w-full h-full object-cover" />
                        </a>
                      ))}
                    </div>
                  )}
                </div>
                <div className="flex gap-3 items-end">
                  <div className="flex-1 space-y-1">
                    <label className="text-sm font-medium">{t("feedback.adminNote")}</label>
                    <Textarea
                      value={editNote}
                      onChange={(e) => setEditNote(e.target.value)}
                      placeholder={t("feedback.adminNotePlaceholder")}
                      rows={2}
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="text-sm font-medium">{t("feedback.updateStatus")}</label>
                    <Select value={editStatus} onValueChange={setEditStatus}>
                      <SelectTrigger className="w-32">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="pending">{t("feedback.statusPending")}</SelectItem>
                        <SelectItem value="read">{t("feedback.statusRead")}</SelectItem>
                        <SelectItem value="resolved">{t("feedback.statusResolved")}</SelectItem>
                        <SelectItem value="dismissed">{t("feedback.statusDismissed")}</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <Button onClick={() => handleSave(item.id)} disabled={saving} size="sm">
                    {t("feedback.save")}
                  </Button>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex justify-center gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={page <= 1}
            onClick={() => setPage(page - 1)}
          >
            &larr;
          </Button>
          <span className="text-sm text-muted-foreground self-center">
            {page} / {totalPages}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={page >= totalPages}
            onClick={() => setPage(page + 1)}
          >
            &rarr;
          </Button>
        </div>
      )}
    </div>
  )
}
