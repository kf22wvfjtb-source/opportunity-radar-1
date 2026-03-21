import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { adminDataApi } from "@/api/endpoints";
import type { TableInfo } from "@/api/types";
import { Skeleton } from "@/components/ui/skeleton";
import { Database, Table2 } from "lucide-react";

const TABLE_GROUPS: Record<string, string[]> = {
  core: ["users", "sources", "raw_posts", "opportunities", "daily_reports"],
  profile: ["user_facts", "user_preference_profiles", "user_interactions"],
  pipeline: ["pipeline_runs", "pipeline_user_runs"],
  opportunity: [
    "opportunity_notes",
    "opportunity_feedback",
    "opportunity_snapshots",
    "opportunity_embeddings",
  ],
  system: ["notifications", "translations"],
};

const GROUP_LABELS: Record<string, { en: string; zh: string }> = {
  core: { en: "Core Data", zh: "核心数据" },
  profile: { en: "User Profile", zh: "用户画像" },
  pipeline: { en: "Pipeline", zh: "流水线" },
  opportunity: { en: "Opportunity Extensions", zh: "机会增强" },
  system: { en: "System", zh: "系统" },
};

export default function AdminData() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const [tables, setTables] = useState<TableInfo[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    adminDataApi
      .tables()
      .then((res) => setTables(res.data.tables))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="p-6 space-y-4">
        <Skeleton className="h-10 w-48" />
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {Array.from({ length: 8 }, (_, i) => (
            <Skeleton key={i} className="h-20 rounded-xl" />
          ))}
        </div>
      </div>
    );
  }

  const tableMap = new Map(tables.map((t) => [t.name, t]));
  const lang = i18n.language.startsWith("zh") ? "zh" : "en";

  return (
    <div className="p-6 space-y-6">
      <div>
        <h2 className="text-2xl font-bold flex items-center gap-2">
          <Database className="size-6" />
          {t("adminData.title")}
        </h2>
        <p className="text-sm text-muted-foreground">
          {t("adminData.subtitle", { count: tables.length })}
        </p>
      </div>

      {Object.entries(TABLE_GROUPS).map(([group, tableNames]) => (
        <div key={group} className="space-y-3">
          <h3 className="text-lg font-semibold text-muted-foreground">
            {GROUP_LABELS[group]?.[lang] ?? group}
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {tableNames.map((name) => {
              const info = tableMap.get(name);
              if (!info) return null;
              return (
                <button
                  key={name}
                  onClick={() => navigate(`/admin/data/${name}`)}
                  className="flex items-center gap-3 p-4 rounded-xl border bg-card hover:bg-accent/50 transition-colors text-left"
                >
                  <Table2 className="size-5 text-muted-foreground shrink-0" />
                  <div className="min-w-0 flex-1">
                    <div className="font-medium truncate">{name}</div>
                    <div className="text-sm text-muted-foreground">
                      {info.count.toLocaleString()} {t("adminData.records")}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
}
