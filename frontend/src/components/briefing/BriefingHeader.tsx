import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { CalendarIcon } from "lucide-react";

interface BriefingHeaderProps {
  reportDate: string;
  briefing?: string | null;
  funnelStats?: {
    total_posts: number;
    stage1_passed: number;
    clusters_formed: number;
    opportunities: number;
    high_priority_count: number;
    platform_count: number;
  } | null;
  onTrigger?: () => void;
  triggering?: boolean;
  onDateChange?: (date: string) => void;
}

/** Render text with **bold** and paragraph breaks */
function renderBriefingText(text: string) {
  const paragraphs = text.split(/\n\n+/);
  return paragraphs.map((p, i) => {
    const parts = p.split(/(\*\*[^*]+\*\*)/g);
    const rendered = parts.map((part, j) => {
      if (part.startsWith("**") && part.endsWith("**")) {
        return (
          <strong key={j} className="text-foreground font-semibold">
            {part.slice(2, -2)}
          </strong>
        );
      }
      return <span key={j}>{part}</span>;
    });
    return (
      <p key={i} className="text-base text-muted-foreground leading-[1.75]">
        {rendered}
      </p>
    );
  });
}

function formatDate(dateStr: string, locale: string) {
  try {
    const d = new Date(dateStr + "T00:00:00");
    return d.toLocaleDateString(locale, {
      weekday: "long",
      year: "numeric",
      month: "long",
      day: "numeric",
    });
  } catch {
    return dateStr;
  }
}

export default function BriefingHeader({
  reportDate,
  briefing,
  funnelStats,
  onTrigger,
  triggering,
  onDateChange,
}: BriefingHeaderProps) {
  const { t, i18n } = useTranslation();
  const [calendarOpen, setCalendarOpen] = useState(false);

  const formattedDate = formatDate(reportDate, i18n.language);

  const handleTrigger = useCallback(() => {
    if (!triggering && onTrigger) onTrigger();
  }, [triggering, onTrigger]);

  const handleDateSelect = useCallback(
    (day: Date | undefined) => {
      if (!day || !onDateChange) return;
      const yyyy = day.getFullYear();
      const mm = String(day.getMonth() + 1).padStart(2, "0");
      const dd = String(day.getDate()).padStart(2, "0");
      onDateChange(`${yyyy}-${mm}-${dd}`);
      setCalendarOpen(false);
    },
    [onDateChange],
  );

  const selectedDate = new Date(reportDate + "T00:00:00");

  const statsLine = funnelStats
    ? t("briefing.statsLine", {
        posts: funnelStats.total_posts.toLocaleString(),
        platforms: funnelStats.platform_count,
        opportunities: funnelStats.opportunities,
        high: funnelStats.high_priority_count,
        defaultValue: `${funnelStats.total_posts.toLocaleString()} posts / ${funnelStats.platform_count} platforms · ${funnelStats.opportunities} opportunities · ${funnelStats.high_priority_count} high priority`,
      })
    : null;

  return (
    <div>
      {/* Date header */}
      <div data-tour="daily-briefing-header" className="flex items-start justify-between gap-4 flex-wrap">
        <div>
          <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground/60 mb-1">
            {t("dailyReport.title", { defaultValue: "Daily Report" })}
          </p>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold text-foreground">
              {formattedDate}
            </h1>
            {onDateChange && (
              <Popover open={calendarOpen} onOpenChange={setCalendarOpen}>
                <PopoverTrigger asChild>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="size-8 text-muted-foreground hover:text-foreground"
                  >
                    <CalendarIcon className="size-4" />
                    <span className="sr-only">{t("briefing.pickDate", { defaultValue: "Pick a date" })}</span>
                  </Button>
                </PopoverTrigger>
                <PopoverContent className="w-auto p-0" align="start">
                  <Calendar
                    mode="single"
                    selected={selectedDate}
                    onSelect={handleDateSelect}
                    disabled={{ after: new Date() }}
                    defaultMonth={selectedDate}
                  />
                </PopoverContent>
              </Popover>
            )}
          </div>
          {statsLine && (
            <p className="text-xs text-muted-foreground/60 mt-1.5">
              {statsLine}
            </p>
          )}
        </div>

        {onTrigger && (
          <Button
            variant="ghost"
            size="sm"
            onClick={handleTrigger}
            disabled={triggering}
            className="text-muted-foreground hover:text-foreground shrink-0"
          >
            {triggering ? (
              <>
                <svg
                  className="size-3.5 animate-spin"
                  viewBox="0 0 24 24"
                  fill="none"
                >
                  <circle
                    cx="12"
                    cy="12"
                    r="10"
                    stroke="currentColor"
                    strokeWidth="2"
                    className="opacity-25"
                  />
                  <path
                    d="M4 12a8 8 0 018-8"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                  />
                </svg>
                {t("dailyReport.running")}
              </>
            ) : (
              <>
                <svg
                  className="size-3.5"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M21.5 2v6h-6M2.5 22v-6h6M2 11.5a10 10 0 0118.8-4.3M22 12.5a10 10 0 01-18.8 4.3" />
                </svg>
                {t("dailyReport.runAnalysisBtn")}
              </>
            )}
          </Button>
        )}
      </div>

      {/* Separator */}
      <div className="h-px bg-border/40 mt-4 mb-6" />

      {/* Briefing text */}
      {briefing && (
        <div>
          <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground/60 mb-4">
            Briefing
          </p>
          <div className="space-y-4">
            {renderBriefingText(briefing)}
          </div>
        </div>
      )}
    </div>
  );
}
