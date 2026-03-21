import { useEffect, useState, useCallback } from "react";
import { useTranslation } from "react-i18next";
import {
  User,
  Brain,
  Check,
  X,
  Lock,
  Bell,
  ChevronDown,
  Mail,
  MessageSquare,
  RotateCcw,
} from "lucide-react";
import type { Preferences, UserFact } from "../api/types.ts";
import { preferenceApi, authApi, factApi } from "../api/endpoints.ts";
import { resetAllTours } from "@/components/guided-tour/useTourState";
import { useAuth } from "../auth/AuthContext.tsx";
import ProfileCard from "../components/settings/ProfileCard.tsx";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { Card, CardContent } from "@/components/ui/card";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";

/* ═══════════════════════════════════════════════════════════════════
   Settings Page — Sidebar navigation with vertical tabs
   ═══════════════════════════════════════════════════════════════════ */


export default function Settings() {
  const { user, updateUser, logout } = useAuth();
  const { t } = useTranslation();
  const [preferences, setPreferences] = useState<Preferences | null>(null);
  const [facts, setFacts] = useState<UserFact[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Account form
  const [displayName, setDisplayName] = useState(user?.display_name ?? "");
  const [language, setLanguage] = useState(user?.language ?? "zh");
  const [savingAccount, setSavingAccount] = useState(false);
  const [accountSaved, setAccountSaved] = useState(false);

  // Password change
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [changingPassword, setChangingPassword] = useState(false);
  const [passwordError, setPasswordError] = useState<string | null>(null);

  // Delete account
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
  const [deletePassword, setDeletePassword] = useState("");
  const [deletingAccount, setDeletingAccount] = useState(false);

  // Preference form
  const [profileText, setProfileText] = useState("");
  const [savingProfile, setSavingProfile] = useState(false);
  const [profileSaved, setProfileSaved] = useState(false);


  const fetchAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [prefsRes, factsRes] = await Promise.all([
        preferenceApi.get(),
        factApi.list(),
      ]);
      setPreferences(prefsRes.data);
      setProfileText(prefsRes.data.user_stated_profile || "");
      setFacts(factsRes.data);
    } catch {
      setError(t("settings.errorLoad"));
    } finally {
      setLoading(false);
    }
  }, [t]);

  useEffect(() => {
    void fetchAll();
  }, [fetchAll]);

  /* ── Password change ── */

  async function handleChangePassword() {
    setPasswordError(null);
    if (newPassword.length < 8 || !/[a-zA-Z]/.test(newPassword) || !/\d/.test(newPassword)) {
      setPasswordError(t("settings.changePassword.tooShort"));
      return;
    }
    setChangingPassword(true);
    try {
      await authApi.changePassword({ current_password: currentPassword, new_password: newPassword });
      setCurrentPassword("");
      setNewPassword("");
      setPasswordError(null);
      setAccountSaved(true);
      setTimeout(() => setAccountSaved(false), 3000);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setPasswordError(detail === "Current password is incorrect"
        ? t("settings.changePassword.wrongCurrent")
        : detail || t("settings.errorSaveAccount"));
    } finally {
      setChangingPassword(false);
    }
  }

  /* ── Delete account ── */

  async function handleDeleteAccount() {
    setDeletingAccount(true);
    try {
      await authApi.deleteAccount({ password: deletePassword });
      logout();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(detail || t("settings.errorSaveAccount"));
    } finally {
      setDeletingAccount(false);
    }
  }

  /* ── Preference actions ── */

  async function handleSaveProfile() {
    setSavingProfile(true);
    setProfileSaved(false);
    setError(null);
    try {
      await preferenceApi.updateStated(profileText);
      setProfileSaved(true);
      setTimeout(() => setProfileSaved(false), 3000);
    } catch {
      setError(t("settings.errorSaveProfile"));
    } finally {
      setSavingProfile(false);
    }
  }

  /* ── Fact actions ── */

  async function handleDeleteFact(id: string) {
    setError(null);
    try {
      await factApi.delete(id);
      setFacts((prev) => prev.filter((f) => f.id !== id));
    } catch {
      setError(t("settings.errorLoad"));
    }
  }

  async function handleClearAllFacts() {
    setError(null);
    try {
      await factApi.clearAll();
      setFacts([]);
    } catch {
      setError(t("settings.errorLoad"));
    }
  }

  /* ── Summary / Fact actions ── */

  async function handleSummaryUpdate(text: string) {
    try {
      const res = await preferenceApi.updateSummary(text);
      setPreferences((prev) =>
        prev
          ? { ...prev, narrative_summary: res.data.summary, narrative_generated_at: res.data.generated_at }
          : prev,
      );
    } catch {
      setError(t("settings.errorSaveProfile"));
    }
  }

  async function handleRegenerateSummary() {
    try {
      const res = await preferenceApi.generateSummary();
      // Merge returned summary into current preferences to avoid extra GET
      setPreferences((prev) =>
        prev
          ? { ...prev, narrative_summary: res.data.summary, narrative_generated_at: res.data.generated_at }
          : prev,
      );
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(detail || t("settings.errorSaveProfile"));
    }
  }

  async function handleAddFact(text: string) {
    try {
      await factApi.create([text]);
      const res = await factApi.list();
      setFacts(res.data);
    } catch {
      setError(t("settings.errorLoad"));
    }
  }

  /* ── Account actions ── */

  async function handleSaveAccount() {
    setSavingAccount(true);
    setAccountSaved(false);
    setError(null);
    try {
      const res = await authApi.updateMe({
        display_name: displayName,
        language,
      });
      updateUser(res.data);
      setAccountSaved(true);
      setTimeout(() => setAccountSaved(false), 3000);
    } catch {
      setError(t("settings.errorSaveAccount"));
    } finally {
      setSavingAccount(false);
    }
  }

  /* ── Loading state ── */

  if (loading) {
    return (
      <div className="space-y-6">
        <div>
          <h2 className="text-2xl font-bold text-foreground">{t("settings.title")}</h2>
          <p className="text-sm text-muted-foreground mt-1">
            {t("settings.subtitle")}
          </p>
        </div>
        <div className="flex flex-col sm:flex-row gap-6">
          {/* Skeleton nav */}
          <div className="sm:w-52 shrink-0 space-y-2">
            {[1, 2, 3, 4].map((i) => (
              <Skeleton key={i} className="h-9 w-full rounded-md" />
            ))}
          </div>
          {/* Skeleton content */}
          <div className="flex-1 space-y-3">
            <Skeleton className="h-5 w-40" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-3/4" />
            <Skeleton className="h-4 w-1/2" />
          </div>
        </div>
      </div>
    );
  }


  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div>
        <h2 className="text-2xl font-bold text-foreground">{t("settings.title")}</h2>
        <p className="text-sm text-muted-foreground mt-1">
          {t("settings.subtitle")}
        </p>
      </div>

      {/* Error Banner */}
      {error && (
        <div className="bg-destructive/10 border border-destructive/20 rounded-lg px-4 py-3 flex items-center justify-between">
          <p className="text-sm text-destructive">{error}</p>
          <Button
            variant="ghost"
            size="icon-xs"
            onClick={() => setError(null)}
            className="text-destructive hover:text-destructive hover:bg-destructive/10"
          >
            <X className="size-4" />
          </Button>
        </div>
      )}

      {/* Tabbed Layout */}
      <Tabs defaultValue="account" orientation="vertical" className="flex flex-col sm:flex-row gap-6">
        {/* Left Nav */}
        <TabsList variant="line" className="w-full sm:w-52 shrink-0 sm:sticky sm:top-4 sm:self-start bg-transparent flex-row sm:flex-col overflow-x-auto sm:overflow-x-visible">
          <TabsTrigger value="account" className="justify-start gap-2 px-3 py-2 text-sm">
            <User className="size-4" />
            <span className="hidden sm:inline">{t("settings.tabs.account")}</span>
          </TabsTrigger>
          <TabsTrigger value="personalization" className="justify-start gap-2 px-3 py-2 text-sm">
            <Brain className="size-4" />
            <span className="hidden sm:inline">{t("settings.tabs.personalization")}</span>
          </TabsTrigger>
          <TabsTrigger value="notifications" className="justify-start gap-2 px-3 py-2 text-sm">
            <Bell className="size-4" />
            <span className="hidden sm:inline">{t("settings.tabs.notifications")}</span>
          </TabsTrigger>
        </TabsList>

        {/* Right Content */}
        <div className="flex-1 min-w-0">
          {/* ═══════════ Account Tab ═══════════ */}
          <TabsContent value="account" className="space-y-4 mt-0">
            <AccountTab
              t={t}
              user={user}
              displayName={displayName}
              setDisplayName={setDisplayName}
              language={language}
              setLanguage={setLanguage}
              savingAccount={savingAccount}
              accountSaved={accountSaved}
              setAccountSaved={setAccountSaved}
              handleSaveAccount={handleSaveAccount}
              currentPassword={currentPassword}
              setCurrentPassword={setCurrentPassword}
              newPassword={newPassword}
              setNewPassword={setNewPassword}
              changingPassword={changingPassword}
              handleChangePassword={handleChangePassword}
              passwordError={passwordError}
              showDeleteConfirm={showDeleteConfirm}
              setShowDeleteConfirm={setShowDeleteConfirm}
              deletePassword={deletePassword}
              setDeletePassword={setDeletePassword}
              deletingAccount={deletingAccount}
              handleDeleteAccount={handleDeleteAccount}
            />
          </TabsContent>

          {/* ═══════════ Personalization Tab ═══════════ */}
          <TabsContent value="personalization" className="mt-0">
            <ProfileCard
              preferences={preferences}
              profileText={profileText}
              facts={facts}
              onProfileChange={setProfileText}
              onProfileSave={handleSaveProfile}
              profileSaving={savingProfile}
              profileSaved={profileSaved}
              onDeleteFact={handleDeleteFact}
              onClearAll={handleClearAllFacts}
              onAddFact={handleAddFact}
              onSummaryUpdate={handleSummaryUpdate}
              onRegenerate={handleRegenerateSummary}
            />
          </TabsContent>

          {/* ═══════════ Notifications Tab ═══════════ */}
          <TabsContent value="notifications" className="space-y-3 mt-0">
            <NotificationsTab t={t} user={user} updateUser={updateUser} />
          </TabsContent>
        </div>
      </Tabs>
    </div>
  );
}

/* ══════════════════════════════════════════════════════════════════
   Tab Content Components
   ══════════════════════════════════════════════════════════════════ */

/* ── Account Tab ── */

function AccountTab({
  t,
  user,
  displayName,
  setDisplayName,
  language,
  setLanguage,
  savingAccount,
  accountSaved,
  setAccountSaved,
  handleSaveAccount,
  currentPassword,
  setCurrentPassword,
  newPassword,
  setNewPassword,
  changingPassword,
  handleChangePassword,
  passwordError,
  showDeleteConfirm,
  setShowDeleteConfirm,
  deletePassword,
  setDeletePassword,
  deletingAccount,
  handleDeleteAccount,
}: {
  t: (key: string) => string;
  user: { email?: string; display_name?: string; language?: string } | null;
  displayName: string;
  setDisplayName: (v: string) => void;
  language: string;
  setLanguage: (v: string) => void;
  savingAccount: boolean;
  accountSaved: boolean;
  setAccountSaved: (v: boolean) => void;
  handleSaveAccount: () => Promise<void>;
  currentPassword: string;
  setCurrentPassword: (v: string) => void;
  newPassword: string;
  setNewPassword: (v: string) => void;
  changingPassword: boolean;
  handleChangePassword: () => Promise<void>;
  passwordError: string | null;
  showDeleteConfirm: boolean;
  setShowDeleteConfirm: (v: boolean) => void;
  deletePassword: string;
  setDeletePassword: (v: string) => void;
  deletingAccount: boolean;
  handleDeleteAccount: () => Promise<void>;
}) {
  const [passwordExpanded, setPasswordExpanded] = useState(false);

  // Generate initials from display name or email
  const initials = (user?.display_name || user?.email || "U")
    .split(/[\s@]+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("");

  return (
    <>
      {/* ── Profile Card ── */}
      <Card>
        <CardContent className="pt-6 space-y-5">
          <SectionHeading icon={<User className="size-5 text-indigo-500" />} title={t("settings.account")} />

          {/* Avatar section */}
          <div className="flex items-center gap-4">
            <div className="size-14 rounded-full bg-gradient-to-br from-indigo-500 to-purple-500 flex items-center justify-center text-xl font-semibold text-white shrink-0">
              {initials}
            </div>
            <div>
              <p className="font-semibold text-foreground">{user?.display_name || user?.email}</p>
              <p className="text-sm text-muted-foreground">{user?.email}</p>
            </div>
          </div>

          {/* Form fields */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="space-y-2">
              <Label>{t("settings.email")}</Label>
              <Input
                type="email"
                value={user?.email ?? ""}
                disabled
                className="text-muted-foreground"
              />
            </div>
            <div className="space-y-2">
              <Label>{t("settings.displayName")}</Label>
              <Input
                type="text"
                value={displayName}
                onChange={(e) => {
                  setDisplayName(e.target.value);
                  setAccountSaved(false);
                }}
              />
            </div>
          </div>

          <div className="space-y-2">
            <Label>{t("settings.languagePreference")}</Label>
            <p className="text-xs text-muted-foreground">
              {t("settings.languageDesc")}
            </p>
            <Select
              value={language}
              onValueChange={(val) => {
                setLanguage(val);
                setAccountSaved(false);
              }}
            >
              <SelectTrigger className="w-48">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="en">{t("languages.en")}</SelectItem>
                <SelectItem value="zh">{t("languages.zh")}</SelectItem>
              </SelectContent>
            </Select>
          </div>

          <div className="flex items-center gap-3">
            <Button
              onClick={() => void handleSaveAccount()}
              disabled={savingAccount}
            >
              {savingAccount ? t("settings.saving") : t("settings.saveChanges")}
            </Button>
            {accountSaved && (
              <span className="text-sm text-green-500 flex items-center gap-1">
                <Check className="size-4" />
                {t("settings.saved")}
              </span>
            )}
          </div>

          {/* ── Change Password (collapsible) ── */}
          <Separator />

          <button
            type="button"
            onClick={() => setPasswordExpanded(!passwordExpanded)}
            className="flex items-center justify-between w-full text-left"
          >
            <div className="flex items-center gap-2">
              <Lock className="size-4 text-orange-500" />
              <span className="text-sm font-medium text-foreground">{t("settings.changePassword.title")}</span>
            </div>
            <ChevronDown className={`size-4 text-muted-foreground transition-transform duration-200 ${passwordExpanded ? "rotate-180" : ""}`} />
          </button>

          {passwordExpanded && (
            <div className="space-y-4 pt-1">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="space-y-2">
                  <Label>{t("settings.changePassword.currentPassword")}</Label>
                  <Input
                    type="password"
                    value={currentPassword}
                    onChange={(e) => setCurrentPassword(e.target.value)}
                  />
                </div>
                <div className="space-y-2">
                  <Label>{t("settings.changePassword.newPassword")}</Label>
                  <Input
                    type="password"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                  />
                </div>
              </div>
              <p className="text-xs text-muted-foreground">
                {t("settings.changePassword.tooShort")}
              </p>
              {passwordError && (
                <p className="text-sm text-destructive">{passwordError}</p>
              )}
              <Button
                variant="outline"
                onClick={() => void handleChangePassword()}
                disabled={changingPassword || !currentPassword || !newPassword}
              >
                {changingPassword ? t("settings.saving") : t("settings.changePassword.title")}
              </Button>
            </div>
          )}

          {/* ── Delete Account ── */}
          <Separator />

          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="text-sm text-muted-foreground">{t("settings.deleteAccount.title")}</span>
            </div>
            {showDeleteConfirm ? (
              <div className="flex items-center gap-2">
                <Input
                  type="password"
                  placeholder={t("settings.deleteAccount.confirmPassword")}
                  value={deletePassword}
                  onChange={(e) => setDeletePassword(e.target.value)}
                  className="w-44 h-8 text-sm"
                />
                <Button
                  variant="destructive"
                  size="sm"
                  onClick={() => void handleDeleteAccount()}
                  disabled={deletingAccount || !deletePassword}
                >
                  {deletingAccount ? t("settings.deleteAccount.confirming") : t("common.confirm")}
                </Button>
                <Button variant="ghost" size="sm" onClick={() => { setShowDeleteConfirm(false); setDeletePassword(""); }}>
                  {t("common.cancel")}
                </Button>
              </div>
            ) : (
              <Button
                variant="ghost"
                size="sm"
                className="text-muted-foreground hover:text-destructive"
                onClick={() => setShowDeleteConfirm(true)}
              >
                {t("settings.deleteAccount.button")}
              </Button>
            )}
          </div>

          {/* ── Replay Guided Tour ── */}
          <Separator />

          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <RotateCcw className="size-4 text-muted-foreground" />
              <div>
                <p className="text-sm font-medium">{t("settings.replayTour")}</p>
                <p className="text-xs text-muted-foreground">{t("settings.replayTourDesc")}</p>
              </div>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                resetAllTours();
                window.location.href = "/";
              }}
            >
              {t("settings.replayTourButton")}
            </Button>
          </div>
        </CardContent>
      </Card>
    </>
  );
}

/* ── Notifications Tab ── */

function NotificationsTab({
  t,
  user,
  updateUser,
}: {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  t: any;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  user: { notification_preferences?: Record<string, any> | null; email?: string } | null;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  updateUser: (u: any) => void;
}) {
  const prefs = user?.notification_preferences ?? {};
  const [saving, setSaving] = useState(false);

  // Read new-format keys with defaults (true). Gracefully handle old format.
  const emailEnabled = prefs.email_enabled !== false;
  const popupEnabled = prefs.popup_enabled !== false;

  async function handleToggle(key: "email_enabled" | "popup_enabled", value: boolean) {
    setSaving(true);
    try {
      // Overwrite with the new notification_preferences format
      const updated = {
        email_enabled: key === "email_enabled" ? value : emailEnabled,
        popup_enabled: key === "popup_enabled" ? value : popupEnabled,
      };
      const res = await authApi.updateMe({ notification_preferences: updated });
      updateUser(res.data);
    } catch {
      // silently fail
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <Card>
        <CardContent className="pt-6 space-y-5">
          <div>
            <SectionHeading icon={<Bell className="size-5 text-amber-500" />} title={t("settings.notifications.title")} />
            <p className="text-xs text-muted-foreground mt-1 ml-7">
              {t("settings.notifications.subtitle")}
            </p>
          </div>

          {/* Email notifications — coming soon */}
          <div className="flex items-start justify-between gap-4 opacity-50">
            <div className="flex items-start gap-3">
              <Mail className="size-5 text-muted-foreground mt-0.5 shrink-0" />
              <div className="space-y-0.5">
                <div className="flex items-center gap-2">
                  <Label htmlFor="notify-email" className="text-sm font-medium">
                    {t("settings.notifications.emailToggle")}
                  </Label>
                  <span className="inline-flex items-center rounded-full bg-muted px-2 py-0.5 text-[10px] font-medium text-muted-foreground">
                    {t("common.comingSoon")}
                  </span>
                </div>
                <p className="text-[13px] text-muted-foreground">
                  {t("settings.notifications.emailDesc")}
                </p>
              </div>
            </div>
            <Switch
              id="notify-email"
              checked={false}
              disabled
            />
          </div>

          <Separator />

          {/* Login popup notifications */}
          <div className="flex items-start justify-between gap-4">
            <div className="flex items-start gap-3">
              <MessageSquare className="size-5 text-amber-500 mt-0.5 shrink-0" />
              <div className="space-y-0.5">
                <Label htmlFor="notify-popup" className="text-sm font-medium cursor-pointer">
                  {t("settings.notifications.popupToggle")}
                </Label>
                <p className="text-[13px] text-muted-foreground">
                  {t("settings.notifications.popupDesc")}
                </p>
              </div>
            </div>
            <Switch
              id="notify-popup"
              checked={popupEnabled}
              onCheckedChange={(checked) => void handleToggle("popup_enabled", checked)}
              disabled={saving}
            />
          </div>
        </CardContent>
      </Card>

      <p className="text-[13px] text-muted-foreground px-1 mt-1">
        {t("settings.notifications.footer")}
      </p>
    </>
  );
}

/* ══════════════════════════════════════════════════════════════════
   Shared Helper Components
   ══════════════════════════════════════════════════════════════════ */

function SectionHeading({
  icon,
  title,
  children,
}: {
  icon: React.ReactNode;
  title: string;
  children?: React.ReactNode;
}) {
  return (
    <div className="flex items-center gap-2">
      {icon}
      <h3 className="text-lg font-semibold text-foreground">{title}</h3>
      {children}
    </div>
  );
}

