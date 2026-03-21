import { useState, useRef, useEffect, useCallback } from "react";
import { useTranslation } from "react-i18next";
import {
  Brain,
  ChevronDown,
  ChevronRight,
  Check,
  Lightbulb,
  Plus,
  Trash2,
  X,
} from "lucide-react";
import type { Preferences, UserFact } from "../../api/types.ts";
import { preferenceApi } from "../../api/endpoints.ts";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Separator } from "@/components/ui/separator";

/* ═══════════════════════════════════════════════════════
   ProfileCard — Unified personalization card
   Section 1: My Profile (AI summary + user description)
   Section 2: Memory (collapsible facts)
   ═══════════════════════════════════════════════════════ */

interface ProfileCardProps {
  preferences: Preferences | null;
  profileText: string;
  facts: UserFact[];
  onProfileChange: (text: string) => void;
  onProfileSave: () => Promise<void>;
  profileSaving: boolean;
  profileSaved: boolean;
  onDeleteFact: (id: string) => Promise<void>;
  onClearAll: () => Promise<void>;
  onAddFact: (text: string) => Promise<void>;
  onSummaryUpdate: (text: string) => Promise<void>;
  onRegenerate: () => Promise<void>;
}

export default function ProfileCard({
  preferences,
  profileText,
  facts,
  onProfileChange,
  onProfileSave,
  profileSaving,
  profileSaved,
  onDeleteFact,
  onClearAll,
  onAddFact,
  onSummaryUpdate,
  onRegenerate,
}: ProfileCardProps) {
  const { t } = useTranslation();

  // Local state for memories section
  const [memoriesExpanded, setMemoriesExpanded] = useState(false);
  const [newFactText, setNewFactText] = useState("");
  const [addingFact, setAddingFact] = useState(false);
  const [confirmDeleteFactId, setConfirmDeleteFactId] = useState<string | null>(null);
  const [deletingFactId, setDeletingFactId] = useState<string | null>(null);
  const [confirmClearAll, setConfirmClearAll] = useState(false);
  const [clearingAll, setClearingAll] = useState(false);
  const [editingSummary, setEditingSummary] = useState(false);
  const [summaryDraft, setSummaryDraft] = useState("");
  const [savingSummary, setSavingSummary] = useState(false);
  const [regenerating, setRegenerating] = useState(false);
  // Typewriter: bufferRef holds all received text, displayedText is what's shown so far
  const [streamingText, setStreamingText] = useState<string | null>(null);
  const bufferRef = useRef("");
  const displayLenRef = useRef(0);
  const rafRef = useRef<number>(0);

  const tickTypewriter = useCallback(() => {
    if (displayLenRef.current < bufferRef.current.length) {
      displayLenRef.current += 1;
      setStreamingText(bufferRef.current.slice(0, displayLenRef.current));
      rafRef.current = requestAnimationFrame(tickTypewriter);
    } else {
      // Caught up — wait for more tokens or stream end
      rafRef.current = requestAnimationFrame(tickTypewriter);
    }
  }, []);

  // Clean up animation frame on unmount
  useEffect(() => () => cancelAnimationFrame(rafRef.current), []);

  async function handleRegenerateStream() {
    setRegenerating(true);
    bufferRef.current = "";
    displayLenRef.current = 0;
    setStreamingText("");
    rafRef.current = requestAnimationFrame(tickTypewriter);
    try {
      for await (const event of preferenceApi.generateSummaryStream()) {
        if (event.type === "token") {
          bufferRef.current += event.token;
        } else if (event.type === "done") {
          // Wait for typewriter to finish revealing all text
          await new Promise<void>((resolve) => {
            const check = () => {
              if (displayLenRef.current >= bufferRef.current.length) {
                resolve();
              } else {
                requestAnimationFrame(check);
              }
            };
            check();
          });
          cancelAnimationFrame(rafRef.current);
          setStreamingText(null);
          await onRegenerate();
        }
      }
    } catch {
      cancelAnimationFrame(rafRef.current);
      setStreamingText(null);
    } finally {
      setRegenerating(false);
    }
  }

  async function handleAddFact() {
    if (!newFactText.trim()) return;
    setAddingFact(true);
    try {
      await onAddFact(newFactText.trim());
      setNewFactText("");
    } finally {
      setAddingFact(false);
    }
  }

  async function handleDeleteFact(id: string) {
    setDeletingFactId(id);
    try {
      await onDeleteFact(id);
      setConfirmDeleteFactId(null);
    } finally {
      setDeletingFactId(null);
    }
  }

  async function handleClearAll() {
    setClearingAll(true);
    try {
      await onClearAll();
      setConfirmClearAll(false);
    } finally {
      setClearingAll(false);
    }
  }

  return (
    <div className="space-y-6">
      {/* ═══════════ Section 1: My Profile ═══════════ */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-lg">
            <Brain className="size-5 text-purple-500" />
            {t("settings.profile.title")}
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-5">
          {/* ── AI Narrative Summary ── */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <Label>{t("settings.profile.aiSummary")}</Label>
              {(preferences?.narrative_summary || streamingText !== null) && !editingSummary && (
                <div className="flex items-center gap-2">
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      setSummaryDraft(preferences?.narrative_summary ?? "");
                      setEditingSummary(true);
                    }}
                    disabled={regenerating}
                  >
                    {t("settings.profile.edit")}
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => void handleRegenerateStream()}
                    disabled={regenerating}
                  >
                    {regenerating
                      ? t("settings.profile.regenerating")
                      : t("settings.profile.regenerate")}
                  </Button>
                </div>
              )}
            </div>
            {editingSummary ? (
              <div className="space-y-2">
                <Textarea
                  value={summaryDraft}
                  onChange={(e) => setSummaryDraft(e.target.value)}
                  rows={4}
                  className="resize-vertical"
                />
                <div className="flex items-center gap-2">
                  <Button
                    onClick={async () => {
                      setSavingSummary(true);
                      try {
                        await onSummaryUpdate(summaryDraft);
                        setEditingSummary(false);
                      } finally {
                        setSavingSummary(false);
                      }
                    }}
                    disabled={savingSummary}
                  >
                    {savingSummary ? t("settings.saving") : t("settings.profile.save")}
                  </Button>
                  <Button
                    variant="ghost"
                    onClick={() => setEditingSummary(false)}
                  >
                    {t("settings.profile.cancel")}
                  </Button>
                </div>
              </div>
            ) : streamingText !== null ? (
              <div className="bg-background border border-border rounded-md px-4 py-3 text-sm text-foreground leading-relaxed whitespace-pre-line">
                {renderInlineMarkdown(streamingText)}
                <span className="inline-block w-0.5 h-4 bg-foreground/60 animate-pulse ml-0.5 align-text-bottom" />
              </div>
            ) : preferences?.narrative_summary ? (
              <>
                <div className="bg-background border border-border rounded-md px-4 py-3 text-sm text-foreground leading-relaxed whitespace-pre-line">
                  {renderInlineMarkdown(preferences.narrative_summary)}
                </div>
                <p className="text-xs text-muted-foreground">
                  {t("settings.profile.basedOnFacts", {
                    count: preferences.fact_count ?? 0,
                  })}
                  {preferences.narrative_generated_at &&
                    ` · ${t("settings.profile.updatedAgo", {
                      time: formatRelativeTime(preferences.narrative_generated_at, t),
                    })}`}
                </p>
              </>
            ) : (
              <div className="bg-muted/30 border border-dashed border-border rounded-md px-4 py-3 text-sm text-muted-foreground">
                {t("settings.profile.noSummary")}
                <p className="text-xs mt-1">{t("settings.profile.noSummaryHint")}</p>
                {facts.length > 0 && (
                  <Button
                    variant="outline"
                    size="sm"
                    className="mt-2"
                    onClick={() => void handleRegenerateStream()}
                    disabled={regenerating}
                  >
                    {regenerating
                      ? t("settings.profile.regenerating")
                      : t("settings.profile.regenerate")}
                  </Button>
                )}
              </div>
            )}
          </div>

          <Separator />

          {/* ── User Supplementary Description ── */}
          <div className="space-y-2">
            <Label>{t("settings.profile.yourNotes")}</Label>
            <p className="text-xs text-muted-foreground">
              {t("settings.preferenceDesc")}
            </p>
            <Textarea
              value={profileText}
              onChange={(e) => onProfileChange(e.target.value)}
              rows={5}
              placeholder={t("settings.preferencePlaceholder")}
              className="resize-vertical"
            />
            <div className="flex items-center gap-3 mt-2">
              <Button
                onClick={() => void onProfileSave()}
                disabled={profileSaving}
              >
                {profileSaving ? t("settings.saving") : t("common.save")}
              </Button>
              {profileSaved && (
                <span className="text-sm text-green-500 flex items-center gap-1">
                  <Check className="size-4" />
                  {t("settings.saved")}
                </span>
              )}
            </div>
          </div>
        </CardContent>
      </Card>

      {/* ═══════════ Section 2: Memory (Collapsible) ═══════════ */}
      <Card>
        <CardHeader className="pb-3">
          <button
            type="button"
            onClick={() => setMemoriesExpanded(!memoriesExpanded)}
            className="flex items-center gap-2 w-full text-left group"
          >
            {memoriesExpanded ? (
              <ChevronDown className="size-4 text-muted-foreground" />
            ) : (
              <ChevronRight className="size-4 text-muted-foreground" />
            )}
            <Lightbulb className="size-4 text-amber-500" />
            <span className="text-sm font-medium">
              {t("settings.profile.memories", { count: facts.length })}
            </span>
          </button>
        </CardHeader>

        {memoriesExpanded && (
          <CardContent className="space-y-3">
            {/* Clear all button */}
            {facts.length > 0 && (
              <div className="flex justify-end">
                {confirmClearAll ? (
                  <div className="flex items-center gap-2">
                    <span className="text-xs text-muted-foreground">{t("settings.profile.clearAllConfirm")}</span>
                    <Button
                      variant="destructive"
                      size="xs"
                      onClick={() => void handleClearAll()}
                      disabled={clearingAll}
                    >
                      {clearingAll ? t("settings.clearing") : t("settings.yes")}
                    </Button>
                    <Button
                      variant="secondary"
                      size="xs"
                      onClick={() => setConfirmClearAll(false)}
                    >
                      {t("settings.no")}
                    </Button>
                  </div>
                ) : (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setConfirmClearAll(true)}
                    className="text-muted-foreground hover:text-destructive hover:bg-destructive/10"
                  >
                    <Trash2 className="size-3.5" />
                    {t("settings.profile.clearAll")}
                  </Button>
                )}
              </div>
            )}

            {/* Fact list */}
            {facts.length > 0 ? (
              <div className="divide-y divide-border border border-border rounded-lg">
                {facts.map((fact) => (
                  <div
                    key={fact.id}
                    className="group flex items-center justify-between px-4 py-3 gap-3 hover:bg-muted/30 transition-colors"
                  >
                    <div className="flex-1 min-w-0 flex items-center gap-3">
                      <span className="text-muted-foreground shrink-0">•</span>
                      <span className="text-sm text-foreground">{fact.fact}</span>
                      {fact.source === "learned" && (
                        <span
                          className="shrink-0 text-[11px] text-muted-foreground bg-muted rounded-full px-2 py-0.5"
                          title={t("settings.profile.learnedTooltip")}
                        >
                          {t("settings.profile.learnedBadge")}
                        </span>
                      )}
                    </div>
                    <div className="shrink-0">
                      {confirmDeleteFactId === fact.id ? (
                        <div className="flex items-center gap-2">
                          <span className="text-xs text-muted-foreground">{t("settings.deleteFactConfirm")}</span>
                          <Button
                            variant="destructive"
                            size="xs"
                            onClick={() => void handleDeleteFact(fact.id)}
                            disabled={deletingFactId === fact.id}
                          >
                            {deletingFactId === fact.id ? t("settings.removing") : t("settings.yes")}
                          </Button>
                          <Button
                            variant="secondary"
                            size="xs"
                            onClick={() => setConfirmDeleteFactId(null)}
                          >
                            {t("settings.no")}
                          </Button>
                        </div>
                      ) : (
                        <Button
                          variant="ghost"
                          size="icon-xs"
                          onClick={() => setConfirmDeleteFactId(fact.id)}
                          className="opacity-0 group-hover:opacity-100 text-muted-foreground hover:text-destructive hover:bg-destructive/10 transition-opacity"
                        >
                          <X className="size-3.5" />
                        </Button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="flex flex-col items-center justify-center py-8 text-center border border-dashed border-border rounded-lg">
                <Lightbulb className="size-7 text-muted-foreground/40 mb-2" />
                <p className="text-sm font-medium text-muted-foreground">
                  {t("settings.profile.noSummary")}
                </p>
                <p className="text-xs text-muted-foreground/70 mt-1 max-w-xs">
                  {t("settings.profile.noSummaryHint")}
                </p>
              </div>
            )}

            {/* Add new fact */}
            <div className="flex gap-2">
              <Input
                value={newFactText}
                onChange={(e) => setNewFactText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && newFactText.trim()) void handleAddFact();
                }}
                placeholder={t("settings.profile.addMemory")}
                className="flex-1"
              />
              <Button
                variant="outline"
                size="icon"
                onClick={() => void handleAddFact()}
                disabled={addingFact || !newFactText.trim()}
              >
                <Plus className="size-4" />
              </Button>
            </div>
          </CardContent>
        )}
      </Card>
    </div>
  );
}

/* ── Helpers ── */

/**
 * Render inline markdown (only **bold** and ~~strikethrough~~) to React nodes.
 */
function renderInlineMarkdown(text: string): React.ReactNode[] {
  // Match **bold** and ~~strikethrough~~ patterns
  const regex = /\*\*(.+?)\*\*|~~(.+?)~~/g;
  const nodes: React.ReactNode[] = [];
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = regex.exec(text)) !== null) {
    // Push preceding plain text
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index));
    }
    if (match[1] !== undefined) {
      // **bold**
      nodes.push(<strong key={match.index} className="font-semibold">{match[1]}</strong>);
    } else if (match[2] !== undefined) {
      // ~~strikethrough~~
      nodes.push(<del key={match.index} className="text-muted-foreground">{match[2]}</del>);
    }
    lastIndex = regex.lastIndex;
  }
  // Push remaining plain text
  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }
  return nodes;
}

function formatRelativeTime(isoStr: string, t: (key: string, opts?: Record<string, unknown>) => string): string {
  const diff = Date.now() - new Date(isoStr).getTime();
  const minutes = Math.floor(diff / 60_000);
  if (minutes < 1) return t("common.justNow");
  if (minutes < 60) return t("common.minutesAgo", { count: minutes });
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return t("common.hoursAgo", { count: hours });
  const days = Math.floor(hours / 24);
  return t("common.daysAgo", { count: days });
}
