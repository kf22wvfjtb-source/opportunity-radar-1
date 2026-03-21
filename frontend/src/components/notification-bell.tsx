import { useState, useEffect, useCallback, useRef } from "react";
import { useTranslation } from "react-i18next";
import { Bell, CheckCircle, XCircle } from "lucide-react";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { notificationApi } from "@/api/endpoints";
import type { NotificationItem } from "@/api/types";
import { useNavigate } from "react-router-dom";
import { SidebarMenuButton } from "@/components/ui/sidebar";

const POLL_INTERVAL = 60_000; // 60 seconds

function timeAgo(dateString: string, t: (key: string, opts?: Record<string, unknown>) => string): string {
  const now = Date.now();
  const then = new Date(dateString).getTime();
  const diffMs = now - then;
  const diffSec = Math.floor(diffMs / 1000);
  const diffMin = Math.floor(diffSec / 60);
  const diffHour = Math.floor(diffMin / 60);
  const diffDay = Math.floor(diffHour / 24);

  if (diffSec < 60) return t("common.justNow");
  if (diffMin < 60) return t("common.minutesAgo", { count: diffMin });
  if (diffHour < 24) return t("common.hoursAgo", { count: diffHour });
  if (diffDay === 1) return t("common.yesterday");
  return t("common.daysAgo", { count: diffDay });
}

export function NotificationBell() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [unreadCount, setUnreadCount] = useState(0);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const fetchUnreadCount = useCallback(async () => {
    try {
      const data = await notificationApi.unreadCount();
      setUnreadCount(data.count);
    } catch {
      // silently ignore polling errors
    }
  }, []);

  const fetchNotifications = useCallback(async () => {
    setLoading(true);
    try {
      const data = await notificationApi.list(20, 0);
      setNotifications(data.items);
    } catch {
      // silently ignore
    } finally {
      setLoading(false);
    }
  }, []);

  // Poll unread count
  useEffect(() => {
    fetchUnreadCount();
    intervalRef.current = setInterval(fetchUnreadCount, POLL_INTERVAL);
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, [fetchUnreadCount]);

  // Fetch notifications when popover opens
  useEffect(() => {
    if (open) {
      fetchNotifications();
    }
  }, [open, fetchNotifications]);

  const handleClickNotification = async (item: NotificationItem) => {
    if (!item.is_read) {
      try {
        await notificationApi.markRead(item.id);
        setUnreadCount((c) => Math.max(0, c - 1));
        setNotifications((prev) =>
          prev.map((n) => (n.id === item.id ? { ...n, is_read: true } : n))
        );
      } catch {
        // ignore
      }
    }
    setOpen(false);
    navigate("/");
  };

  const handleMarkAllRead = async () => {
    try {
      await notificationApi.markAllRead();
      setUnreadCount(0);
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
    } catch {
      // ignore
    }
  };

  const getNotificationIcon = (type: string) => {
    if (type === "report_ready") {
      return <CheckCircle className="size-4 shrink-0 text-green-500" />;
    }
    if (type === "report_failed") {
      return <XCircle className="size-4 shrink-0 text-red-500" />;
    }
    return <Bell className="size-4 shrink-0 text-muted-foreground" />;
  };

  const getNotificationTitle = (item: NotificationItem) => {
    if (item.type === "report_ready") {
      return t("notifications.reportReady");
    }
    if (item.type === "report_failed") {
      return t("notifications.reportFailed");
    }
    return item.title;
  };

  const getNotificationSubtitle = (item: NotificationItem) => {
    if (item.type === "report_ready" && item.data) {
      const parts: string[] = [];
      if (item.data.opportunities_count != null) {
        parts.push(
          t("notifications.opportunitiesFound", {
            count: Number(item.data.opportunities_count),
          })
        );
      }
      if (item.data.high_priority_count != null) {
        parts.push(
          t("notifications.highPriority", {
            count: Number(item.data.high_priority_count),
          })
        );
      }
      return parts.join(" / ");
    }
    return item.message || "";
  };

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <SidebarMenuButton tooltip={t("notifications.title")}>
          <div className="relative">
            <Bell className="size-4" />
            {unreadCount > 0 && (
              <span className="absolute -top-1.5 -right-1.5 flex size-4 items-center justify-center rounded-full bg-red-500 text-[10px] font-medium text-white">
                {unreadCount > 99 ? "99+" : unreadCount}
              </span>
            )}
          </div>
          <span>{t("notifications.title")}</span>
        </SidebarMenuButton>
      </PopoverTrigger>
      <PopoverContent
        side="right"
        align="end"
        className="w-80 p-0"
        sideOffset={8}
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b px-4 py-3">
          <h3 className="text-sm font-semibold">{t("notifications.title")}</h3>
          {unreadCount > 0 && (
            <Button
              variant="ghost"
              size="sm"
              className="h-auto px-2 py-1 text-xs text-muted-foreground hover:text-foreground"
              onClick={handleMarkAllRead}
            >
              {t("notifications.markAllRead")}
            </Button>
          )}
        </div>

        {/* Notification list */}
        <ScrollArea className="max-h-80">
          {loading && notifications.length === 0 ? (
            <div className="flex items-center justify-center py-8 text-sm text-muted-foreground">
              {t("common.loading")}
            </div>
          ) : notifications.length === 0 ? (
            <div className="flex items-center justify-center py-8 text-sm text-muted-foreground">
              {t("notifications.empty")}
            </div>
          ) : (
            <div className="divide-y">
              {notifications.map((item) => (
                <button
                  key={item.id}
                  className={`flex w-full items-start gap-3 px-4 py-3 text-left transition-colors hover:bg-accent ${
                    !item.is_read ? "bg-accent/50" : ""
                  }`}
                  onClick={() => handleClickNotification(item)}
                >
                  <div className="mt-0.5">
                    {getNotificationIcon(item.type)}
                  </div>
                  <div className="min-w-0 flex-1">
                    <p
                      className={`text-sm ${
                        !item.is_read ? "font-medium" : "text-muted-foreground"
                      }`}
                    >
                      {getNotificationTitle(item)}
                    </p>
                    {getNotificationSubtitle(item) && (
                      <p className="mt-0.5 text-xs text-muted-foreground">
                        {getNotificationSubtitle(item)}
                      </p>
                    )}
                    <p className="mt-1 text-xs text-muted-foreground/70">
                      {timeAgo(item.created_at, t)}
                    </p>
                  </div>
                  {!item.is_read && (
                    <span className="mt-1.5 size-2 shrink-0 rounded-full bg-blue-500" />
                  )}
                </button>
              ))}
            </div>
          )}
        </ScrollArea>
      </PopoverContent>
    </Popover>
  );
}
