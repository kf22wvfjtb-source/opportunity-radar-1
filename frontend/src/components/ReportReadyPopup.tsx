import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { FileText } from "lucide-react";
import { notificationApi } from "@/api/endpoints";
import { useAuth } from "@/auth/AuthContext";

export default function ReportReadyPopup() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [data, setData] = useState<{
    notification_id: string;
    opportunities_count: number;
    high_priority_count: number;
  } | null>(null);

  const popupEnabled = user?.notification_preferences?.popup_enabled !== false;

  useEffect(() => {
    if (!popupEnabled) return;

    notificationApi.todayReport().then((res) => {
      if (res.has_report && res.notification_id && res.data) {
        setData({
          notification_id: res.notification_id,
          opportunities_count: res.data.opportunities_count,
          high_priority_count: res.data.high_priority_count,
        });
        setOpen(true);
      }
    }).catch(() => {});
  }, [popupEnabled]);

  const handleView = () => {
    if (data) {
      notificationApi.markRead(data.notification_id).catch(() => {});
    }
    setOpen(false);
    window.dispatchEvent(new CustomEvent("report-popup-closed"));
    navigate("/");
  };

  const handleDismiss = () => {
    if (data) {
      notificationApi.markRead(data.notification_id).catch(() => {});
    }
    setOpen(false);
    window.dispatchEvent(new CustomEvent("report-popup-closed"));
  };

  if (!data) return null;

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent className="sm:max-w-md">
        <div className="flex flex-col items-center text-center gap-4 py-4">
          <div className="rounded-full bg-primary/10 p-3">
            <FileText className="h-8 w-8 text-primary" />
          </div>
          <DialogTitle className="text-xl">
            {t("report.popup.title", "Today's report is ready")}
          </DialogTitle>
          <DialogDescription className="text-base">
            {t("report.popup.description", {
              count: data.opportunities_count,
              high: data.high_priority_count,
              defaultValue: `${data.opportunities_count} opportunities found, ${data.high_priority_count} high priority`,
            })}
          </DialogDescription>
          <div className="flex gap-3 w-full">
            <Button variant="outline" className="flex-1" onClick={handleDismiss}>
              {t("report.popup.later", "Later")}
            </Button>
            <Button className="flex-1" onClick={handleView}>
              {t("report.popup.view", "View Report")}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
