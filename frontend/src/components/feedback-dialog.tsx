import { useState, useCallback } from "react"
import { useTranslation } from "react-i18next"
import { MessageSquarePlus, Bug, Lightbulb, MessageCircle, X, ImagePlus } from "lucide-react"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Label } from "@/components/ui/label"
import { useToast } from "@/hooks/use-toast"
import { feedbackApi } from "@/api/endpoints"
import { SidebarMenuButton } from "@/components/ui/sidebar"

const feedbackTypes = [
  { value: "bug" as const, icon: Bug, labelKey: "feedback.typeBug" },
  { value: "suggestion" as const, icon: Lightbulb, labelKey: "feedback.typeSuggestion" },
  { value: "other" as const, icon: MessageCircle, labelKey: "feedback.typeOther" },
]

const MAX_SCREENSHOTS = 3
const MAX_SIZE_BYTES = 2 * 1024 * 1024 // 2MB

function fileToDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result as string)
    reader.onerror = reject
    reader.readAsDataURL(file)
  })
}

export function FeedbackDialog() {
  const { t } = useTranslation()
  const { toast } = useToast()
  const [open, setOpen] = useState(false)
  const [type, setType] = useState<"bug" | "suggestion" | "other" | null>(null)
  const [title, setTitle] = useState("")
  const [content, setContent] = useState("")
  const [screenshots, setScreenshots] = useState<string[]>([])
  const [submitting, setSubmitting] = useState(false)

  const isValid = type !== null && title.trim().length > 0 && content.trim().length > 0

  const resetForm = () => {
    setType(null)
    setTitle("")
    setContent("")
    setScreenshots([])
  }

  const addImageFiles = useCallback(async (files: File[]) => {
    const imageFiles = files.filter(f => f.type.startsWith("image/"))
    if (imageFiles.length === 0) return

    const remaining = MAX_SCREENSHOTS - screenshots.length
    if (remaining <= 0) {
      toast({ description: t("feedback.maxScreenshots", { max: MAX_SCREENSHOTS }), variant: "destructive" })
      return
    }

    const toProcess = imageFiles.slice(0, remaining)
    const newUrls: string[] = []
    for (const file of toProcess) {
      if (file.size > MAX_SIZE_BYTES) {
        toast({ description: t("feedback.screenshotTooLarge"), variant: "destructive" })
        continue
      }
      const dataUrl = await fileToDataUrl(file)
      newUrls.push(dataUrl)
    }
    if (newUrls.length > 0) {
      setScreenshots(prev => [...prev, ...newUrls])
    }
  }, [screenshots.length, toast, t])

  const handlePaste = useCallback((e: React.ClipboardEvent) => {
    const items = e.clipboardData?.items
    if (!items) return
    const files: File[] = []
    for (const item of Array.from(items)) {
      if (item.type.startsWith("image/")) {
        const file = item.getAsFile()
        if (file) files.push(file)
      }
    }
    if (files.length > 0) {
      e.preventDefault()
      addImageFiles(files)
    }
  }, [addImageFiles])

  const removeScreenshot = (index: number) => {
    setScreenshots(prev => prev.filter((_, i) => i !== index))
  }

  const handleSubmit = async () => {
    if (!isValid || !type) return
    setSubmitting(true)
    try {
      await feedbackApi.submit({
        type,
        title: title.trim(),
        content: content.trim(),
        screenshots: screenshots.length > 0 ? screenshots : undefined,
      })
      toast({ description: t("feedback.success") })
      resetForm()
      setOpen(false)
    } catch {
      toast({ description: t("feedback.submitError"), variant: "destructive" })
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={(v) => { setOpen(v); if (!v) resetForm() }}>
      <DialogTrigger asChild>
        <SidebarMenuButton tooltip={t("nav.feedback")}>
          <MessageSquarePlus />
          <span>{t("nav.feedback")}</span>
        </SidebarMenuButton>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{t("feedback.submit")}</DialogTitle>
          <DialogDescription>{t("feedback.subtitle")}</DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          {/* Type selector */}
          <div className="flex gap-2">
            {feedbackTypes.map((ft) => (
              <Button
                key={ft.value}
                variant={type === ft.value ? "default" : "outline"}
                size="sm"
                className="flex-1"
                onClick={() => setType(ft.value)}
              >
                <ft.icon className="mr-1 h-4 w-4" />
                {t(ft.labelKey)}
              </Button>
            ))}
          </div>
          {/* Title */}
          <div className="space-y-2">
            <Label>{t("feedback.titleLabel")}</Label>
            <Input
              placeholder={t("feedback.titlePlaceholder")}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              maxLength={200}
            />
          </div>
          {/* Content — paste target */}
          <div className="space-y-2">
            <Label>{t("feedback.contentLabel")}</Label>
            <Textarea
              placeholder={t("feedback.contentPlaceholder")}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              onPaste={handlePaste}
              rows={4}
              maxLength={5000}
            />
            <p className="text-[11px] text-muted-foreground">
              {t("feedback.pasteHint")}
            </p>
          </div>
          {/* Screenshot previews */}
          {screenshots.length > 0 && (
            <div className="flex gap-2 flex-wrap">
              {screenshots.map((src, i) => (
                <div key={i} className="relative group w-20 h-20 rounded-lg overflow-hidden border border-border bg-muted">
                  <img src={src} alt={`Screenshot ${i + 1}`} className="w-full h-full object-cover" />
                  <button
                    type="button"
                    onClick={() => removeScreenshot(i)}
                    className="absolute top-0.5 right-0.5 rounded-full bg-background/80 p-0.5 opacity-0 group-hover:opacity-100 transition-opacity"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
              ))}
              {screenshots.length < MAX_SCREENSHOTS && (
                <label className="w-20 h-20 rounded-lg border border-dashed border-border flex items-center justify-center cursor-pointer hover:bg-accent/50 transition-colors">
                  <ImagePlus className="h-5 w-5 text-muted-foreground" />
                  <input
                    type="file"
                    accept="image/*"
                    multiple
                    className="hidden"
                    onChange={(e) => {
                      if (e.target.files) addImageFiles(Array.from(e.target.files))
                      e.target.value = ""
                    }}
                  />
                </label>
              )}
            </div>
          )}
          {screenshots.length === 0 && (
            <label className="flex items-center gap-2 text-xs text-muted-foreground cursor-pointer hover:text-foreground transition-colors">
              <ImagePlus className="h-4 w-4" />
              {t("feedback.addScreenshot")}
              <input
                type="file"
                accept="image/*"
                multiple
                className="hidden"
                onChange={(e) => {
                  if (e.target.files) addImageFiles(Array.from(e.target.files))
                  e.target.value = ""
                }}
              />
            </label>
          )}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => setOpen(false)}>
            {t("feedback.cancel")}
          </Button>
          <Button onClick={handleSubmit} disabled={!isValid || submitting}>
            {t("feedback.send")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
