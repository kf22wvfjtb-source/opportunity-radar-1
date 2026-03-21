import { useState, useEffect, useCallback } from "react";
import { useTranslation } from "react-i18next";
import { adminInviteCodeApi } from "@/api/endpoints";
import type {
  InviteCode,
  InviteCodeDetailResponse,
  CreateInviteCodeRequest,
  UpdateInviteCodeRequest,
} from "@/api/types";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
  DialogDescription,
} from "@/components/ui/dialog";
import {
  Plus,
  Copy,
  Check,
  Pencil,
  TicketCheck,
  Users,
  ExternalLink,
} from "lucide-react";

function formatDate(iso: string | null): string {
  if (!iso) return "\u2014";
  return new Date(iso).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

function formatDateTime(iso: string | null): string {
  if (!iso) return "\u2014";
  return new Date(iso).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function StatusBadge({ code, t }: { code: InviteCode; t: (key: string) => string }) {
  if (!code.is_active) {
    return <Badge variant="secondary">{t("adminInviteCodes.statusDisabled")}</Badge>;
  }
  if (code.is_expired) {
    return (
      <Badge variant="outline" className="border-yellow-500/50 text-yellow-600 dark:text-yellow-400">
        {t("adminInviteCodes.statusExpired")}
      </Badge>
    );
  }
  if (code.is_full) {
    return (
      <Badge variant="outline" className="border-orange-500/50 text-orange-600 dark:text-orange-400">
        {t("adminInviteCodes.statusFull")}
      </Badge>
    );
  }
  return (
    <Badge variant="outline" className="border-green-500/50 text-green-600 dark:text-green-400">
      {t("adminInviteCodes.statusActive")}
    </Badge>
  );
}

export default function AdminInviteCodes() {
  const { t } = useTranslation();
  const [codes, setCodes] = useState<InviteCode[]>([]);
  const [loading, setLoading] = useState(true);
  const [createOpen, setCreateOpen] = useState(false);
  const [editCode, setEditCode] = useState<InviteCode | null>(null);
  const [detailCode, setDetailCode] = useState<InviteCodeDetailResponse | null>(null);
  const [detailOpen, setDetailOpen] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const fetchCodes = useCallback(async () => {
    try {
      const resp = await adminInviteCodeApi.list();
      setCodes(resp.data.invite_codes);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchCodes();
  }, [fetchCodes]);

  const handleCopy = async (text: string, id: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const handleToggleActive = async (code: InviteCode) => {
    try {
      const resp = await adminInviteCodeApi.update(code.id, {
        is_active: !code.is_active,
      });
      setCodes((prev) =>
        prev.map((c) => (c.id === code.id ? resp.data : c))
      );
    } catch {
      // silent
    }
  };

  const handleViewDetail = async (code: InviteCode) => {
    try {
      const resp = await adminInviteCodeApi.get(code.id);
      setDetailCode(resp.data);
      setDetailOpen(true);
    } catch {
      // silent
    }
  };

  if (loading) {
    return (
      <div className="p-6 space-y-4">
        <Skeleton className="h-10 w-48" />
        <Skeleton className="h-8 w-64" />
        {Array.from({ length: 5 }, (_, i) => (
          <Skeleton key={i} className="h-14 w-full" />
        ))}
      </div>
    );
  }

  return (
    <div className="p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-bold">{t("adminInviteCodes.title")}</h2>
        </div>
        <Button onClick={() => setCreateOpen(true)} className="gap-2">
          <Plus className="size-4" />
          {t("adminInviteCodes.create")}
        </Button>
      </div>

      {/* Table */}
      {codes.length === 0 ? (
        <div className="text-center py-16 text-muted-foreground">
          <TicketCheck className="size-12 mx-auto mb-4 opacity-30" />
          <p>{t("adminInviteCodes.empty")}</p>
        </div>
      ) : (
        <div className="rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{t("adminInviteCodes.code")}</TableHead>
                <TableHead>{t("adminInviteCodes.channel")}</TableHead>
                <TableHead className="text-center">{t("adminInviteCodes.usage")}</TableHead>
                <TableHead className="text-center">{t("adminInviteCodes.status")}</TableHead>
                <TableHead>{t("adminInviteCodes.expiresAt")}</TableHead>
                <TableHead>{t("adminInviteCodes.createdAt")}</TableHead>
                <TableHead className="text-right">{t("adminInviteCodes.actions")}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {codes.map((code) => (
                <TableRow
                  key={code.id}
                  className={`cursor-pointer ${!code.is_active ? "opacity-50" : ""}`}
                  onClick={() => handleViewDetail(code)}
                >
                  <TableCell>
                    <code className="text-sm font-mono bg-muted px-2 py-0.5 rounded">
                      {code.code}
                    </code>
                  </TableCell>
                  <TableCell className="text-sm">{code.channel}</TableCell>
                  <TableCell className="text-center text-sm tabular-nums">
                    {code.used_count}/{code.max_uses ?? "\u221E"}
                  </TableCell>
                  <TableCell className="text-center">
                    <StatusBadge code={code} t={t} />
                  </TableCell>
                  <TableCell className="text-sm text-muted-foreground">
                    {code.expires_at ? formatDateTime(code.expires_at) : t("adminInviteCodes.noExpiry")}
                  </TableCell>
                  <TableCell className="text-sm text-muted-foreground">
                    {formatDate(code.created_at)}
                  </TableCell>
                  <TableCell className="text-right">
                    <div className="flex items-center justify-end gap-1" onClick={(e) => e.stopPropagation()}>
                      <Button
                        variant="ghost"
                        size="sm"
                        className="size-8 p-0"
                        onClick={() => handleCopy(code.code, `code-${code.id}`)}
                        title={t("adminInviteCodes.copyCode")}
                      >
                        {copiedId === `code-${code.id}` ? (
                          <Check className="size-3.5 text-green-500" />
                        ) : (
                          <Copy className="size-3.5" />
                        )}
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        className="size-8 p-0"
                        onClick={() =>
                          handleCopy(
                            `${window.location.origin}/register?code=${code.code}`,
                            `link-${code.id}`
                          )
                        }
                        title={t("adminInviteCodes.copyLink")}
                      >
                        {copiedId === `link-${code.id}` ? (
                          <Check className="size-3.5 text-green-500" />
                        ) : (
                          <ExternalLink className="size-3.5" />
                        )}
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        className="size-8 p-0"
                        onClick={() => setEditCode(code)}
                        title={t("adminInviteCodes.edit")}
                      >
                        <Pencil className="size-3.5" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        className="text-xs px-2"
                        onClick={() => handleToggleActive(code)}
                      >
                        {code.is_active
                          ? t("adminInviteCodes.disable")
                          : t("adminInviteCodes.enable")}
                      </Button>
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}

      {/* Create Dialog */}
      <CreateDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        onCreated={(newCode) => {
          setCodes((prev) => [newCode, ...prev]);
          setCreateOpen(false);
        }}
      />

      {/* Edit Dialog */}
      <EditDialog
        code={editCode}
        onOpenChange={(open) => {
          if (!open) setEditCode(null);
        }}
        onUpdated={(updated) => {
          setCodes((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
          setEditCode(null);
        }}
      />

      {/* Detail Dialog */}
      <Dialog open={detailOpen} onOpenChange={setDetailOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>{t("adminInviteCodes.detail.title")}</DialogTitle>
            <DialogDescription>
              {detailCode && (
                <code className="font-mono">{detailCode.invite_code.code}</code>
              )}
            </DialogDescription>
          </DialogHeader>
          {detailCode && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 text-sm">
                <div>
                  <span className="text-muted-foreground">{t("adminInviteCodes.channel")}</span>
                  <p className="font-medium">{detailCode.invite_code.channel}</p>
                </div>
                <div>
                  <span className="text-muted-foreground">{t("adminInviteCodes.usage")}</span>
                  <p className="font-medium">
                    {detailCode.invite_code.used_count}/
                    {detailCode.invite_code.max_uses ?? "\u221E"}
                  </p>
                </div>
                <div>
                  <span className="text-muted-foreground">{t("adminInviteCodes.status")}</span>
                  <div className="mt-0.5">
                    <StatusBadge code={detailCode.invite_code} t={t} />
                  </div>
                </div>
                <div>
                  <span className="text-muted-foreground">{t("adminInviteCodes.expiresAt")}</span>
                  <p className="font-medium">
                    {detailCode.invite_code.expires_at
                      ? formatDateTime(detailCode.invite_code.expires_at)
                      : t("adminInviteCodes.noExpiry")}
                  </p>
                </div>
              </div>

              <div>
                <h4 className="text-sm font-medium flex items-center gap-2 mb-2">
                  <Users className="size-4" />
                  {t("adminInviteCodes.detail.registeredUsers")}
                </h4>
                {detailCode.users.length === 0 ? (
                  <p className="text-sm text-muted-foreground">
                    {t("adminInviteCodes.detail.noUsers")}
                  </p>
                ) : (
                  <div className="rounded-lg border">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>{t("adminUsers.name")}</TableHead>
                          <TableHead>{t("adminUsers.email")}</TableHead>
                          <TableHead>{t("adminUsers.registered")}</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {detailCode.users.map((user) => (
                          <TableRow key={user.id}>
                            <TableCell className="font-medium">{user.display_name}</TableCell>
                            <TableCell className="text-muted-foreground text-sm">
                              {user.email}
                            </TableCell>
                            <TableCell className="text-muted-foreground text-sm">
                              {formatDate(user.created_at)}
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                )}
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

/* ---------- Create Dialog ---------- */

function CreateDialog({
  open,
  onOpenChange,
  onCreated,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onCreated: (code: InviteCode) => void;
}) {
  const { t } = useTranslation();
  const [form, setForm] = useState<CreateInviteCodeRequest>({ channel: "" });
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async () => {
    if (!form.channel.trim()) return;
    setSubmitting(true);
    try {
      const payload: CreateInviteCodeRequest = {
        channel: form.channel.trim(),
      };
      if (form.code && form.code.trim()) payload.code = form.code.trim();
      if (form.max_uses !== undefined && form.max_uses !== null) payload.max_uses = form.max_uses;
      if (form.expires_at) payload.expires_at = form.expires_at;

      const resp = await adminInviteCodeApi.create(payload);
      onCreated(resp.data);
      setForm({ channel: "" });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("adminInviteCodes.createDialog.title")}</DialogTitle>
        </DialogHeader>
        <div className="space-y-4">
          <div className="space-y-2">
            <Label>{t("adminInviteCodes.code")}</Label>
            <Input
              value={form.code ?? ""}
              onChange={(e) => setForm({ ...form, code: e.target.value })}
              placeholder={t("adminInviteCodes.createDialog.codePlaceholder")}
            />
          </div>
          <div className="space-y-2">
            <Label>{t("adminInviteCodes.channel")}</Label>
            <Input
              value={form.channel}
              onChange={(e) => setForm({ ...form, channel: e.target.value })}
              placeholder={t("adminInviteCodes.createDialog.channelPlaceholder")}
              required
            />
          </div>
          <div className="space-y-2">
            <Label>{t("adminInviteCodes.maxUses")}</Label>
            <Input
              type="number"
              min={1}
              value={form.max_uses ?? ""}
              onChange={(e) =>
                setForm({
                  ...form,
                  max_uses: e.target.value ? parseInt(e.target.value) : null,
                })
              }
              placeholder={t("adminInviteCodes.createDialog.maxUsesPlaceholder")}
            />
          </div>
          <div className="space-y-2">
            <Label>{t("adminInviteCodes.expiresAt")}</Label>
            <Input
              type="datetime-local"
              value={form.expires_at ?? ""}
              onChange={(e) =>
                setForm({ ...form, expires_at: e.target.value || null })
              }
            />
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t("common.cancel")}
          </Button>
          <Button onClick={handleSubmit} disabled={submitting || !form.channel.trim()}>
            {t("adminInviteCodes.createDialog.submit")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/* ---------- Edit Dialog ---------- */

function EditDialog({
  code,
  onOpenChange,
  onUpdated,
}: {
  code: InviteCode | null;
  onOpenChange: (open: boolean) => void;
  onUpdated: (code: InviteCode) => void;
}) {
  const { t } = useTranslation();
  const [form, setForm] = useState<UpdateInviteCodeRequest>({});
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (code) {
      setForm({
        channel: code.channel,
        max_uses: code.max_uses,
        expires_at: code.expires_at
          ? new Date(code.expires_at).toISOString().slice(0, 16)
          : null,
        is_active: code.is_active,
      });
    }
  }, [code]);

  const handleSubmit = async () => {
    if (!code) return;
    setSubmitting(true);
    try {
      const payload: UpdateInviteCodeRequest = {};
      if (form.channel !== undefined) payload.channel = form.channel;
      if (form.max_uses !== undefined) payload.max_uses = form.max_uses;
      if (form.expires_at !== undefined) payload.expires_at = form.expires_at;
      if (form.is_active !== undefined) payload.is_active = form.is_active;

      const resp = await adminInviteCodeApi.update(code.id, payload);
      onUpdated(resp.data);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Dialog open={!!code} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{t("adminInviteCodes.editDialog.title")}</DialogTitle>
          <DialogDescription>
            {code && <code className="font-mono">{code.code}</code>}
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          <div className="space-y-2">
            <Label>{t("adminInviteCodes.channel")}</Label>
            <Input
              value={form.channel ?? ""}
              onChange={(e) => setForm({ ...form, channel: e.target.value })}
              placeholder={t("adminInviteCodes.createDialog.channelPlaceholder")}
            />
          </div>
          <div className="space-y-2">
            <Label>{t("adminInviteCodes.maxUses")}</Label>
            <Input
              type="number"
              min={1}
              value={form.max_uses ?? ""}
              onChange={(e) =>
                setForm({
                  ...form,
                  max_uses: e.target.value ? parseInt(e.target.value) : null,
                })
              }
              placeholder={t("adminInviteCodes.createDialog.maxUsesPlaceholder")}
            />
          </div>
          <div className="space-y-2">
            <Label>{t("adminInviteCodes.expiresAt")}</Label>
            <Input
              type="datetime-local"
              value={form.expires_at ?? ""}
              onChange={(e) =>
                setForm({ ...form, expires_at: e.target.value || null })
              }
            />
          </div>
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t("common.cancel")}
          </Button>
          <Button onClick={handleSubmit} disabled={submitting}>
            {t("adminInviteCodes.editDialog.submit")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
