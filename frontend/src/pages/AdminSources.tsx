import { useState, useEffect, useCallback } from "react";
import { useTranslation } from "react-i18next";
import { adminSourceApi } from "@/api/endpoints";
import type { AdminPlatform } from "@/api/types";
import { PlatformList } from "@/components/admin/PlatformList";
import { SourceCard } from "@/components/admin/SourceCard";
import { Skeleton } from "@/components/ui/skeleton";

export default function AdminSources() {
  const { t } = useTranslation();
  const [platforms, setPlatforms] = useState<AdminPlatform[]>([]);
  const [selectedPlatform, setSelectedPlatform] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchSources = useCallback(async () => {
    try {
      const resp = await adminSourceApi.list();
      setPlatforms(resp.data.platforms);
      setSelectedPlatform(prev => {
        if (prev) return prev;
        return resp.data.platforms.length > 0 ? resp.data.platforms[0].platform : null;
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void fetchSources(); }, [fetchSources]);

  const currentPlatform = platforms.find(p => p.platform === selectedPlatform);

  if (loading) {
    return (
      <div className="p-6 space-y-4">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-32 w-full" />
        ))}
      </div>
    );
  }

  return (
    <div className="flex h-full">
      {/* Left panel */}
      <div className="w-56 shrink-0 border-r p-4 overflow-y-auto">
        <h3 className="text-sm font-medium text-muted-foreground mb-3">
          {t("admin.platforms")}
        </h3>
        <PlatformList
          platforms={platforms}
          selected={selectedPlatform}
          onSelect={setSelectedPlatform}
        />
      </div>

      {/* Right panel */}
      <div className="flex-1 p-6 overflow-y-auto">
        <div className="mb-6">
          <h2 className="text-2xl font-bold">{t("admin.title")}</h2>
          <p className="text-sm text-muted-foreground">{t("admin.subtitle")}</p>
        </div>

        {currentPlatform && (
          <div className="space-y-4">
            {currentPlatform.sources.map(source => (
              <SourceCard
                key={source.id}
                source={source}
                onUpdated={fetchSources}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
