import { useEffect, useState, useCallback, useMemo, useRef } from "react";
import { useTranslation } from "react-i18next";
import { useAuth } from "@/auth/AuthContext";
import type { DailyReport as DailyReportType, Opportunity } from "@/api/types";
import { reportApi, opportunityApi, analyzeApi, onboardingApi, authApi } from "@/api/endpoints";
import BriefingHeader from "@/components/briefing/BriefingHeader";
import HighlightCard from "@/components/briefing/HighlightCard";
import EnhancedCard from "@/components/briefing/EnhancedCard";
import CompactRow from "@/components/briefing/CompactRow";
import OpportunityDetail from "@/components/opportunity-detail";
import AnalysisProgress, { useAnalysisStages } from "@/components/AnalysisProgress";
import type { ProgressInfo } from "@/components/AnalysisProgress";
import GuidedTour from "@/components/guided-tour/GuidedTour";
import { dailyReportSteps } from "@/components/guided-tour/tour-configs";
import { useIsMobile } from "@/hooks/use-mobile";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import {
  AlertTriangle,
  FileText,
  X,
  ChevronDown,
} from "lucide-react";

const WORTH_PAGE = 4;
const QUICK_PAGE = 5;

/** Return local date as YYYY-MM-DD (avoids UTC shift from toISOString). */
function localDateStr(d: Date = new Date()): string {
  const yyyy = d.getFullYear();
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${yyyy}-${mm}-${dd}`;
}

export default function DailyReport() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const [report, setReport] = useState<DailyReportType | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [triggering, setTriggering] = useState(false);
  const [isToday, setIsToday] = useState(true);
  const [fallbackReason, setFallbackReason] = useState<string | null>(null);
  const eventSourceRef = useRef<EventSource | null>(null);
  const { stages: analysisStages, expandedStage, setExpandedStage, pushProgress, reset: resetStages } = useAnalysisStages();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [viewingDate, setViewingDate] = useState<string>(localDateStr());

  // Expand/collapse state for "Show more"
  const [worthVisibleCount, setWorthVisibleCount] = useState(WORTH_PAGE);
  const [quickVisibleCount, setQuickVisibleCount] = useState(QUICK_PAGE);

  // Guidance state
  const [factCount, setFactCount] = useState<number | null>(null);
  const [guidanceDismissed, setGuidanceDismissed] = useState(false);

  // Tour state
  const isMobile = useIsMobile();
  const tourSteps = useMemo(
    () => isMobile
      ? dailyReportSteps.filter((s) => s.target !== "sidebar-nav-links")
      : dailyReportSteps,
    [isMobile],
  );
  const [tourDone, setTourDone] = useState(
    () => !!localStorage.getItem("tour_completed_daily-report"),
  );
  const [popupCleared, setPopupCleared] = useState(false);

  useEffect(() => {
    const handler = () => setPopupCleared(true);
    window.addEventListener("report-popup-closed", handler);
    const timer = setTimeout(() => setPopupCleared(true), 1500);
    return () => {
      window.removeEventListener("report-popup-closed", handler);
      clearTimeout(timer);
    };
  }, []);

  // ── Sorted + split opportunities ──
  const allOpps = useMemo(() => {
    if (!report) return [];
    return [
      ...(report.high_priority || []),
      ...(report.notable || []),
      ...(report.low_priority || []),
    ].sort((a, b) => (b.overall_score ?? 0) - (a.overall_score ?? 0));
  }, [report]);

  // Module 2: Highlight — always the #1 ranked item
  const highlight = allOpps.length > 0 ? allOpps[0] : null;

  // Split remaining by relative ranking: top ~50% = worth attention, rest = quick scan
  const remaining = allOpps.slice(1);
  const splitIdx = Math.ceil(remaining.length / 2);

  // Module 3: Worth Your Attention (top half of remaining)
  const worthAttention = useMemo(
    () => remaining.slice(0, splitIdx),
    [remaining, splitIdx],
  );
  const worthAttentionVisible = worthAttention.slice(0, worthVisibleCount);
  const worthAttentionRemaining = worthAttention.length - worthVisibleCount;

  // Module 4: Quick Scan (bottom half of remaining)
  const quickScan = useMemo(
    () => remaining.slice(splitIdx),
    [remaining, splitIdx],
  );
  const quickScanVisible = quickScan.slice(0, quickVisibleCount);
  const quickScanRemaining = quickScan.length - quickVisibleCount;

  // Find selected opportunity across all items
  const selectedOpportunity = useMemo(() => {
    if (!selectedId) return null;
    return allOpps.find((o) => o.id === selectedId) ?? null;
  }, [allOpps, selectedId]);

  const fetchReport = useCallback(async (date?: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = date
        ? await reportApi.getByDate(date)
        : await reportApi.getToday();
      setReport(res.data);
      setIsToday(res.data.is_today !== false);
      setFallbackReason(res.data.fallback_reason || null);
    } catch (err: unknown) {
      const status = (err as { response?: { status?: number } })?.response
        ?.status;
      if (status === 404) {
        setReport(null);
      } else {
        setError(t("dailyReport.error"));
      }
    } finally {
      setLoading(false);
    }
  }, [t]);

  const handleDateChange = useCallback((date: string) => {
    setViewingDate(date);
    const today = localDateStr();
    void fetchReport(date === today ? undefined : date);
  }, [fetchReport]);

  // Connect (or reconnect) to the SSE stream
  const connectToStream = useCallback(async () => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
    }

    setTriggering(true);
    setError(null);

    // Obtain a short-lived SSE ticket, then open the EventSource
    let ticket: string;
    try {
      const ticketRes = await authApi.sseTicket();
      ticket = ticketRes.data.ticket;
    } catch {
      setError(t("dailyReport.triggerError"));
      setTriggering(false);
      return;
    }

    const baseUrl =
      import.meta.env.VITE_API_URL || "http://localhost:8000/api/v1";
    const url = `${baseUrl}/analyze/stream?ticket=${encodeURIComponent(ticket)}`;
    const es = new EventSource(url);
    eventSourceRef.current = es;

    es.addEventListener("progress", (e) => {
      const data = JSON.parse((e as MessageEvent).data) as ProgressInfo;
      pushProgress(data);
    });

    es.addEventListener("complete", () => {
      es.close();
      eventSourceRef.current = null;
      setTriggering(false);
      void fetchReport();
    });

    es.addEventListener("error", (e) => {
      const me = e as MessageEvent;
      if (me.data) {
        try {
          const payload = JSON.parse(me.data) as { message?: string };
          setError(payload.message || t("dailyReport.triggerError"));
        } catch {
          setError(t("dailyReport.triggerError"));
        }
        es.close();
        eventSourceRef.current = null;
        setTriggering(false);
        return;
      }
      if (es.readyState === EventSource.CLOSED) {
        es.close();
        eventSourceRef.current = null;
        setTriggering(false);
        setError(t("dailyReport.triggerError"));
      }
    });
  }, [fetchReport, pushProgress, t]);

  useEffect(() => {
    void fetchReport();
    void analyzeApi
      .status()
      .then((res) => {
        if (res.data.running) {
          if (res.data.progress) {
            pushProgress(res.data.progress);
          }
          void connectToStream();
        }
      })
      .catch(() => {
        /* status check is best-effort */
      });
  }, [fetchReport, connectToStream]);

  // Load fact count for guidance banner
  useEffect(() => {
    void onboardingApi
      .status()
      .then((res) => {
        setFactCount(res.data.fact_count);
      })
      .catch(() => {
        /* onboarding check is best-effort */
      });
  }, []);

  // Cleanup EventSource on unmount
  useEffect(() => {
    return () => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
      }
    };
  }, []);

  // Auto-trigger pipeline for dormant users (no report today, last run > 7 days ago)
  useEffect(() => {
    if (loading) return;
    if (fallbackReason !== "no_report_today") return;
    if (user?.is_admin) return;
    if (triggering) return;

    const lastPipeline = user?.last_pipeline_at ? new Date(user.last_pipeline_at) : null;
    const cutoff = new Date();
    cutoff.setDate(cutoff.getDate() - 7);

    if (!lastPipeline || lastPipeline < cutoff) {
      resetStages();
      void connectToStream();
    }
  }, [fallbackReason, user, loading]);

  function handleTrigger() {
    resetStages();
    void connectToStream();
  }

  function handleStatusUpdate(id: string, status: string, reason?: string) {
    void (async () => {
      try {
        const res = await opportunityApi.updateStatus(id, status, reason);
        const updated = res.data;
        setReport((prev) => {
          if (!prev) return prev;
          function replaceOpp(list: Opportunity[]): Opportunity[] {
            return list.map((o) => (o.id === id ? updated : o));
          }
          return {
            ...prev,
            high_priority: replaceOpp(prev.high_priority),
            notable: replaceOpp(prev.notable),
            low_priority: replaceOpp(prev.low_priority),
          };
        });
      } catch {
        setError(t("dailyReport.statusError"));
      }
    })();
  }

  /* ────── Loading State ────── */
  if (loading) {
    return (
      <div className="space-y-4 p-6 max-w-4xl mx-auto">
        <Skeleton className="h-32 w-full rounded-2xl" />
        <Skeleton className="h-10 w-64 rounded-xl" />
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {[1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-28 rounded-2xl" />
          ))}
        </div>
      </div>
    );
  }

  /* ────── Error State ────── */
  if (error && !report) {
    return (
      <div className="text-center py-16 max-w-4xl mx-auto">
        <AlertTriangle className="mx-auto h-12 w-12 text-destructive mb-4" />
        <h3 className="text-lg font-semibold text-foreground mb-1">
          {t("common.somethingWentWrong")}
        </h3>
        <p className="text-sm text-muted-foreground mb-4">{error}</p>
        <Button onClick={() => void fetchReport()} variant="default" size="sm">
          {t("common.tryAgain")}
        </Button>
      </div>
    );
  }

  /* ────── No Report State ────── */
  if (!report) {
    const isViewingToday = viewingDate === localDateStr();
    const canTrigger = user?.is_admin || isViewingToday;
    return (
      <div className="space-y-6 p-6 max-w-4xl mx-auto">
        <BriefingHeader
          reportDate={viewingDate}
          onTrigger={canTrigger ? handleTrigger : undefined}
          triggering={canTrigger ? triggering : undefined}
          onDateChange={handleDateChange}
        />
        {triggering ? (
          <AnalysisProgress stages={analysisStages} expandedStage={expandedStage} onToggleExpand={(key) => setExpandedStage((prev) => prev === key ? null : key)} triggering={triggering} />
        ) : (
          <div className="text-center py-12">
            <FileText className="mx-auto h-12 w-12 text-muted-foreground mb-4" />
            <h3 className="text-lg font-semibold text-foreground mb-2">
              {t("dailyReport.noReport")}
            </h3>
            <p className="text-sm text-muted-foreground mb-6 max-w-md mx-auto">
              {t("briefing.emptyDay")}
            </p>
            <div className="flex items-center justify-center gap-3">
              {!isViewingToday && (
                <Button
                  onClick={() => handleDateChange(localDateStr())}
                  variant="outline"
                  size="default"
                >
                  {t("briefing.backToToday", { defaultValue: "Back to today" })}
                </Button>
              )}
              {(isViewingToday || user?.is_admin) && (
                <Button
                  onClick={handleTrigger}
                  disabled={triggering}
                  variant="default"
                  size="default"
                >
                  {t("dailyReport.runAnalysis")}
                </Button>
              )}
            </div>
          </div>
        )}
      </div>
    );
  }

  /* ────── Main Content ────── */
  return (
    <div className="space-y-8 p-6 max-w-4xl mx-auto">
      {/* Error banner (non-fatal) */}
      {error && (
        <div className="bg-destructive/10 border border-destructive/20 rounded-2xl px-4 py-3 flex items-center justify-between">
          <p className="text-sm text-destructive">{error}</p>
          <button
            onClick={() => setError(null)}
            className="text-destructive hover:text-destructive/80"
          >
            <X className="size-4" />
            <span className="sr-only">Close</span>
          </button>
        </div>
      )}

      {/* Fallback banner when showing a non-today report */}
      {!isToday && fallbackReason && (
        <div className="mb-4 flex items-center gap-3 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-amber-800 dark:border-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
          <AlertTriangle className="h-5 w-5 shrink-0" />
          <p className="text-sm flex-1">
            {t("report.fallback_banner", "Today's report is being processed. Showing your most recent report.")}
          </p>
          {user?.is_admin && (
            <Button size="sm" variant="outline" onClick={handleTrigger}>
              {t("report.re_analyze", "Re-analyze")}
            </Button>
          )}
        </div>
      )}

      {/* Analysis progress during re-analysis */}
      {triggering && (
        <AnalysisProgress stages={analysisStages} expandedStage={expandedStage} onToggleExpand={(key) => setExpandedStage((prev) => prev === key ? null : key)} triggering={triggering} />
      )}

      {/* Module 1: BriefingHeader */}
      <BriefingHeader
        reportDate={report.report_date}
        briefing={report.briefing}
        funnelStats={report.funnel_stats}
        onTrigger={user?.is_admin ? handleTrigger : undefined}
        triggering={user?.is_admin ? triggering : undefined}
        onDateChange={handleDateChange}
      />

      {/* First-time guidance banner */}
      {factCount !== null && factCount <= 2 && !guidanceDismissed && tourDone && (
        <div className="rounded-2xl border border-primary/20 bg-primary/5 px-4 py-3 flex items-start justify-between gap-3">
          <div>
            <p className="text-sm font-medium text-foreground">
              {t("dailyReport.firstTimeGuidance")}
            </p>
            <p className="text-xs text-muted-foreground mt-0.5">
              {t("dailyReport.firstTimeGuidanceDesc")}
            </p>
          </div>
          <button
            onClick={() => setGuidanceDismissed(true)}
            className="text-muted-foreground hover:text-foreground shrink-0 mt-0.5"
          >
            <X className="size-4" />
            <span className="sr-only">Close</span>
          </button>
        </div>
      )}

      {/* Module 2: Today's Highlight (always the #1 ranked) */}
      {highlight && (
        <section
          className="animate-[fadeInUp_0.5s_ease-out_both]"
          style={{ animationDelay: "100ms" }}
        >
          <h2 className="text-sm font-semibold text-muted-foreground uppercase tracking-wider mb-4">
            {t("briefing.todayHighlight")}
          </h2>
          <HighlightCard
            opportunity={highlight}
            onStatusUpdate={handleStatusUpdate}
            onViewDetails={() => setSelectedId(highlight.id)}
          />
        </section>
      )}

      {/* Module 3: Worth Your Attention (top half of remaining) */}
      {worthAttention.length > 0 && (
        <section
          className="animate-[fadeInUp_0.5s_ease-out_both]"
          style={{ animationDelay: "200ms" }}
          data-tour="daily-opportunity-list"
        >
          <h2 className="text-sm font-semibold text-muted-foreground uppercase tracking-wider mb-4">
            {t("briefing.worthAttention")}
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {worthAttentionVisible.map((opp, i) => (
              <EnhancedCard
                key={opp.id}
                opportunity={opp}
                onClick={() => setSelectedId(opp.id)}
                index={i}
              />
            ))}
          </div>
          {worthAttentionRemaining > 0 && (
            <div className="flex justify-center pt-4">
              <Button
                variant="ghost"
                size="sm"
                onClick={() =>
                  setWorthVisibleCount((prev) => prev + WORTH_PAGE)
                }
                className="gap-1.5 text-muted-foreground"
              >
                <ChevronDown className="size-3.5" />
                {t("briefing.showMore", { count: worthAttentionRemaining })}
              </Button>
            </div>
          )}
        </section>
      )}

      {/* Module 4: Quick Scan (bottom half of remaining) */}
      {quickScan.length > 0 && (
        <section
          className="animate-[fadeInUp_0.5s_ease-out_both]"
          style={{ animationDelay: "300ms" }}
        >
          <h2 className="text-sm font-semibold text-muted-foreground uppercase tracking-wider mb-4">
            {t("briefing.quickScan")}
          </h2>
          <div className="rounded-2xl border border-border bg-card divide-y divide-border">
            {quickScanVisible.map((opp) => (
              <CompactRow
                key={opp.id}
                opportunity={opp}
                onClick={() => setSelectedId(opp.id)}
              />
            ))}
          </div>
          {quickScanRemaining > 0 && (
            <div className="flex justify-center pt-4">
              <Button
                variant="ghost"
                size="sm"
                onClick={() =>
                  setQuickVisibleCount((prev) => prev + QUICK_PAGE)
                }
                className="gap-1.5 text-muted-foreground"
              >
                <ChevronDown className="size-3.5" />
                {t("briefing.showMore", { count: quickScanRemaining })}
              </Button>
            </div>
          )}
        </section>
      )}

      <GuidedTour
        tourId="daily-report"
        steps={tourSteps}
        enabled={!!report && !!highlight && popupCleared}
        onComplete={() => setTourDone(true)}
      />

      {/* Detail Dialog */}
      <Dialog
        open={!!selectedOpportunity}
        onOpenChange={(open) => {
          if (!open) setSelectedId(null);
        }}
      >
        <DialogContent
          className="!max-w-3xl rounded-2xl p-0 gap-0 overflow-hidden"
          showCloseButton
        >
          <DialogTitle className="sr-only">
            {selectedOpportunity?.title ?? ""}
          </DialogTitle>
          <DialogDescription className="sr-only">
            {selectedOpportunity?.one_liner ?? ""}
          </DialogDescription>
          {selectedOpportunity && (
            <OpportunityDetail
              opportunity={selectedOpportunity}
              onStatusUpdate={handleStatusUpdate}
              onClose={() => setSelectedId(null)}
            />
          )}
        </DialogContent>
      </Dialog>

    </div>
  );
}
