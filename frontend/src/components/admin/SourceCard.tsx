import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { AdminSource, TestResult } from "@/api/types";
import { adminSourceApi } from "@/api/endpoints";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { Badge } from "@/components/ui/badge";
import { SourceConfigEditor } from "./SourceConfigEditor";
import { TestResultPanel } from "./TestResultPanel";

interface Props {
  source: AdminSource;
  onUpdated: () => void;
}

export function SourceCard({ source, onUpdated }: Props) {
  const { t } = useTranslation();
  const [editing, setEditing] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<TestResult | null>(null);

  const handleToggle = async (checked: boolean) => {
    await adminSourceApi.update(source.id, { is_active: checked });
    onUpdated();
  };

  const handleTest = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const resp = await adminSourceApi.test(source.id);
      setTestResult(resp.data);
    } catch (e: any) {
      setTestResult({
        status: "error",
        post_count: 0,
        duration_ms: 0,
        posts: [],
        error: e.message || "Unknown error",
      });
    } finally {
      setTesting(false);
    }
  };

  const lr = source.last_run;

  return (
    <div className="border rounded-lg p-4 space-y-3">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h4 className="font-medium">{source.name}</h4>
          <p className="text-xs text-muted-foreground">
            {source.identifier} &middot; tier {source.tier}
          </p>
        </div>
        <Switch checked={source.is_active} onCheckedChange={handleToggle} />
      </div>

      {/* Config */}
      {editing ? (
        <SourceConfigEditor
          source={source}
          onSaved={() => { setEditing(false); onUpdated(); }}
          onCancel={() => setEditing(false)}
        />
      ) : (
        <div className="text-sm space-y-1">
          <div className="flex items-center justify-between">
            <span className="text-muted-foreground">{t("admin.config")}</span>
            <Button variant="ghost" size="sm" onClick={() => setEditing(true)}>
              {t("admin.edit")}
            </Button>
          </div>
          {Object.keys(source.config).length > 0 ? (
            <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-xs">
              {Object.entries(source.config).map(([k, v]) => (
                <div key={k} className="flex justify-between">
                  <span className="text-muted-foreground">{k}</span>
                  <span className="font-mono">{String(v)}</span>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">No config</p>
          )}
        </div>
      )}

      {/* Last Run */}
      <div className="text-sm">
        <span className="text-muted-foreground">{t("admin.lastRun")}: </span>
        {lr.status ? (
          <span className="text-xs">
            <Badge variant={lr.status === "success" ? "default" : "destructive"} className="mr-1">
              {lr.status === "success" ? t("admin.success") : t("admin.error")}
            </Badge>
            {lr.post_count ?? 0} {t("admin.posts")} &middot;{" "}
            {t("admin.duration", { ms: lr.duration_ms ?? 0 })} &middot;{" "}
            {lr.at ? new Date(lr.at).toLocaleString() : ""}
            {lr.error && <p className="text-xs text-destructive mt-1">{lr.error}</p>}
          </span>
        ) : (
          <span className="text-xs text-muted-foreground">{t("admin.noRun")}</span>
        )}
      </div>

      {/* Test */}
      <div>
        <Button
          size="sm"
          variant="outline"
          onClick={handleTest}
          disabled={testing}
        >
          {testing ? t("admin.testing") : t("admin.test")}
        </Button>
      </div>

      {testResult && <TestResultPanel result={testResult} />}
    </div>
  );
}
