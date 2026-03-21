import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { AdminSource } from "@/api/types";
import { adminSourceApi } from "@/api/endpoints";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

interface Props {
  source: AdminSource;
  onSaved: () => void;
  onCancel: () => void;
}

export function SourceConfigEditor({ source, onSaved, onCancel }: Props) {
  const { t } = useTranslation();
  const [config, setConfig] = useState<Record<string, any>>({ ...source.config });
  const [name, setName] = useState(source.name);
  const [tier, setTier] = useState(source.tier);
  const [saving, setSaving] = useState(false);

  const handleSave = async () => {
    setSaving(true);
    try {
      await adminSourceApi.update(source.id, { name, tier, config });
      onSaved();
    } finally {
      setSaving(false);
    }
  };

  const updateField = (key: string, raw: string) => {
    const num = Number(raw);
    setConfig(prev => ({ ...prev, [key]: raw === "" ? "" : isNaN(num) ? raw : num }));
  };

  return (
    <div className="space-y-3 border rounded p-3 bg-muted/30">
      <div className="grid grid-cols-2 gap-3">
        <div>
          <Label className="text-xs">name</Label>
          <Input value={name} onChange={e => setName(e.target.value)} className="h-8 text-sm" />
        </div>
        <div>
          <Label className="text-xs">tier</Label>
          <Input type="number" value={tier} onChange={e => setTier(Number(e.target.value))} className="h-8 text-sm" />
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3">
        {Object.entries(config).map(([key, val]) => (
          <div key={key}>
            <Label className="text-xs">{key}</Label>
            <Input
              value={String(val)}
              onChange={e => updateField(key, e.target.value)}
              className="h-8 text-sm font-mono"
            />
          </div>
        ))}
      </div>

      <div className="flex gap-2">
        <Button size="sm" onClick={handleSave} disabled={saving}>
          {t("admin.save")}
        </Button>
        <Button size="sm" variant="ghost" onClick={onCancel}>
          {t("admin.cancel")}
        </Button>
      </div>
    </div>
  );
}
