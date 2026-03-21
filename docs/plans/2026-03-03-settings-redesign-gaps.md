# Settings Redesign Gaps — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Fix 4 functional gaps and 4 cleanup items identified by comparing the settings redesign plan/design doc against the current implementation.

**Architecture:** Backend adds 2 new preference endpoints (edit narrative, regenerate narrative) with a repo method. Frontend updates ProfileCard with Edit/Regenerate buttons, Notifications tab with email/language fields, OpportunityCard with match reason display, and cleans up stale i18n/API/type artifacts.

**Tech Stack:** FastAPI, SQLAlchemy async, React 19, TypeScript, Tailwind CSS v4, shadcn/ui, i18next

**Design Doc:** `docs/plans/2026-03-03-settings-page-redesign.md`

---

## Task 1: Backend — Narrative Summary Edit & Regenerate Endpoints

**Files:**
- Modify: `backend/src/app/repos/preference_repo.py`
- Modify: `backend/src/app/api/v1/preferences.py`

**Step 1: Add `update_narrative` method to PreferenceRepo**

In `backend/src/app/repos/preference_repo.py`, add after the `update_learned_profile` method:

```python
async def update_narrative(
    self, summary: str, user_id: uuid.UUID
) -> UserPreferenceProfile:
    """Update the narrative summary text (user edit or LLM regeneration)."""
    from datetime import datetime, timezone

    profile = await self.get_current(user_id=user_id)
    if not profile:
        profile = await self.create(
            user_id=user_id,
            narrative_summary=summary,
            narrative_generated_at=datetime.now(timezone.utc),
        )
    else:
        profile.narrative_summary = summary
        profile.narrative_generated_at = datetime.now(timezone.utc)
        await self.session.commit()
        await self.session.refresh(profile)
    return profile
```

**Step 2: Add endpoints to preferences router**

In `backend/src/app/api/v1/preferences.py`, add these imports at the top:

```python
from fastapi import APIRouter, Depends, HTTPException, status
```

Then add after the `get_learning_status` endpoint:

```python
class UpdateSummaryRequest(BaseModel):
    summary: str


@router.put("/summary")
async def update_summary(
    body: UpdateSummaryRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: PreferenceRepo = Depends(get_preference_repo),
):
    """User manually edits the narrative summary."""
    profile = await repo.update_narrative(body.summary, user_id)
    return {
        "summary": profile.narrative_summary,
        "generated_at": profile.narrative_generated_at.isoformat()
        if profile.narrative_generated_at
        else None,
    }


@router.post("/summary/generate")
async def generate_summary(
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: PreferenceRepo = Depends(get_preference_repo),
    fact_repo: FactRepo = Depends(get_fact_repo),
):
    """Regenerate narrative summary from active facts using LLM."""
    facts = await fact_repo.get_active_facts(user_id)
    if not facts:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No active facts to generate summary from",
        )

    from app.llm import get_llm_provider

    llm = get_llm_provider()
    facts_text = "\n".join(f"- {f.fact}" for f in facts)
    prompt = (
        "Based on these user preferences and facts, write a concise 2-3 sentence "
        "narrative summary describing this person's profile, interests, and what "
        "kind of opportunities would suit them. Use **bold** for key interests.\n\n"
        f"Facts:\n{facts_text}"
    )

    result = await llm.analyze(prompt=prompt, model="fast")
    summary = result.strip()

    profile = await repo.update_narrative(summary, user_id)
    return {
        "summary": profile.narrative_summary,
        "generated_at": profile.narrative_generated_at.isoformat()
        if profile.narrative_generated_at
        else None,
    }
```

Note: The existing import `from fastapi import APIRouter, Depends` needs updating to include `HTTPException, status`.

**Step 3: Verify**

Run: `cd backend && python -c "from app.api.v1.preferences import router; print('OK')"`
Expected: OK (no import errors)

**Step 4: Commit**

```bash
git add backend/src/app/repos/preference_repo.py backend/src/app/api/v1/preferences.py
git commit -m "feat: add narrative summary edit and regenerate endpoints"
```

---

## Task 2: Frontend — Add API Methods for Narrative Endpoints

**Files:**
- Modify: `frontend/src/api/endpoints.ts`

**Step 1: Add methods to `preferenceApi`**

In `frontend/src/api/endpoints.ts`, update the `preferenceApi` object:

```typescript
export const preferenceApi = {
  get: () => api.get<Preferences>("/preferences"),
  updateStated: (profile: string) =>
    api.put("/preferences/stated", { profile }),
  getLearningStatus: () => api.get("/preferences/learning-status"),
  updateSummary: (summary: string) =>
    api.put<{ summary: string; generated_at: string }>("/preferences/summary", { summary }),
  regenerateSummary: () =>
    api.post<{ summary: string; generated_at: string }>("/preferences/summary/generate"),
};
```

**Step 2: Commit**

```bash
git add frontend/src/api/endpoints.ts
git commit -m "feat: add frontend API methods for narrative edit and regenerate"
```

---

## Task 3: Frontend — ProfileCard Edit/Regenerate + Fix i18n Keys

The design doc requires the AI summary to have "Edit" and "Regenerate" buttons. The ProfileCard also uses old flat i18n keys instead of the planned `settings.profile.*` structure.

**Files:**
- Modify: `frontend/src/components/settings/ProfileCard.tsx`
- Modify: `frontend/src/pages/Settings.tsx`

**Step 1: Update ProfileCard props and add Edit/Regenerate**

Replace the full `ProfileCard.tsx` with the updated version that:
1. Adds `onSummaryUpdate` and `onRegenerate` callback props
2. Adds Edit mode with textarea for the AI summary
3. Adds Regenerate button that triggers LLM regeneration
4. Switches all i18n keys from `settings.preferenceProfile` → `settings.profile.title`, etc.

In `frontend/src/components/settings/ProfileCard.tsx`, update the interface:

```typescript
interface ProfileCardProps {
  preferences: Preferences | null;
  profileText: string;
  facts: UserFact[];
  onProfileChange: (text: string) => void;
  onProfileSave: () => Promise<void>;
  profileSaving: boolean;
  profileSaved: boolean;
  onDeleteFact: (id: string) => Promise<void>;
  onClearAll: () => Promise<void>;
  onAddFact: (text: string) => Promise<void>;
  onSummaryUpdate: (text: string) => Promise<void>;
  onRegenerate: () => Promise<void>;
}
```

Add these state variables inside the component (after existing state):

```typescript
const [editingSummary, setEditingSummary] = useState(false);
const [summaryDraft, setSummaryDraft] = useState("");
const [savingSummary, setSavingSummary] = useState(false);
const [regenerating, setRegenerating] = useState(false);
```

Replace the AI Narrative Summary section (lines 105-128 of current ProfileCard) with:

```tsx
{/* ── AI Narrative Summary ── */}
<div className="space-y-2">
  <div className="flex items-center justify-between">
    <Label>{t("settings.profile.aiSummary")}</Label>
    {preferences?.narrative_summary && !editingSummary && (
      <div className="flex items-center gap-2">
        <Button
          variant="ghost"
          size="sm"
          onClick={() => {
            setSummaryDraft(preferences.narrative_summary ?? "");
            setEditingSummary(true);
          }}
        >
          {t("settings.profile.edit")}
        </Button>
        <Button
          variant="ghost"
          size="sm"
          onClick={async () => {
            setRegenerating(true);
            try {
              await onRegenerate();
            } finally {
              setRegenerating(false);
            }
          }}
          disabled={regenerating}
        >
          {regenerating
            ? t("settings.profile.regenerating")
            : t("settings.profile.regenerate")}
        </Button>
      </div>
    )}
  </div>
  {editingSummary ? (
    <div className="space-y-2">
      <Textarea
        value={summaryDraft}
        onChange={(e) => setSummaryDraft(e.target.value)}
        rows={4}
        className="resize-vertical"
      />
      <div className="flex items-center gap-2">
        <Button
          onClick={async () => {
            setSavingSummary(true);
            try {
              await onSummaryUpdate(summaryDraft);
              setEditingSummary(false);
            } finally {
              setSavingSummary(false);
            }
          }}
          disabled={savingSummary}
        >
          {savingSummary ? t("settings.saving") : t("settings.profile.save")}
        </Button>
        <Button
          variant="ghost"
          onClick={() => setEditingSummary(false)}
        >
          {t("settings.profile.cancel")}
        </Button>
      </div>
    </div>
  ) : preferences?.narrative_summary ? (
    <>
      <div className="bg-background border border-border rounded-md px-4 py-3 text-sm text-foreground leading-relaxed whitespace-pre-line">
        {preferences.narrative_summary}
      </div>
      <p className="text-xs text-muted-foreground">
        {t("settings.profile.basedOnFacts", {
          count: preferences.fact_count ?? 0,
        })}
        {preferences.narrative_generated_at &&
          ` · ${t("settings.profile.updatedAgo", {
            time: formatRelativeTime(preferences.narrative_generated_at),
          })}`}
      </p>
    </>
  ) : (
    <div className="bg-muted/30 border border-dashed border-border rounded-md px-4 py-3 text-sm text-muted-foreground">
      {t("settings.profile.noSummary")}
      <p className="text-xs mt-1">{t("settings.profile.noSummaryHint")}</p>
      {facts.length > 0 && (
        <Button
          variant="outline"
          size="sm"
          className="mt-2"
          onClick={async () => {
            setRegenerating(true);
            try {
              await onRegenerate();
            } finally {
              setRegenerating(false);
            }
          }}
          disabled={regenerating}
        >
          {regenerating
            ? t("settings.profile.regenerating")
            : t("settings.profile.regenerate")}
        </Button>
      )}
    </div>
  )}
</div>
```

Also update the remaining i18n references in ProfileCard:
- `t("settings.preferenceProfile")` → `t("settings.profile.title")`
- `t("settings.yourDescription")` → `t("settings.profile.yourNotes")`
- `t("settings.preferenceDesc")` → keep or rephrase (this is a description string)
- `t("settings.whatWeKnow")` → `t("settings.profile.memories", { count: facts.length })`
- `t("settings.whatWeKnowDesc")` → remove (simplified design)
- `t("settings.factCount", ...)` → remove (already shown in header)
- `t("settings.noFactsYet")` → `t("settings.profile.noSummary")` equivalent for facts
- `t("settings.addFactPlaceholder")` → `t("settings.profile.addMemory")`
- `t("settings.clearAllFacts")` → `t("settings.profile.clearAll")`
- `t("settings.clearAllConfirm")` → `t("settings.profile.clearAllConfirm")`

**Step 2: Update Settings.tsx to pass new props**

In `frontend/src/pages/Settings.tsx`, add handlers and pass them to ProfileCard:

```typescript
/* ── Summary actions ── */
async function handleSummaryUpdate(text: string) {
  setError(null);
  try {
    const res = await preferenceApi.updateSummary(text);
    setPreferences((prev) =>
      prev
        ? {
            ...prev,
            narrative_summary: res.data.summary,
            narrative_generated_at: res.data.generated_at,
          }
        : prev,
    );
  } catch {
    setError(t("settings.errorSaveProfile"));
  }
}

async function handleRegenerate() {
  setError(null);
  try {
    const res = await preferenceApi.regenerateSummary();
    setPreferences((prev) =>
      prev
        ? {
            ...prev,
            narrative_summary: res.data.summary,
            narrative_generated_at: res.data.generated_at,
          }
        : prev,
    );
  } catch {
    setError(t("settings.errorSaveProfile"));
  }
}
```

Then update the ProfileCard JSX to pass the new props:

```tsx
<ProfileCard
  preferences={preferences}
  profileText={profileText}
  facts={facts}
  onProfileChange={(text) => {
    setProfileText(text);
    setProfileSaved(false);
  }}
  onProfileSave={handleSaveProfile}
  profileSaving={savingProfile}
  profileSaved={profileSaved}
  onDeleteFact={handleDeleteFact}
  onClearAll={handleClearAllFacts}
  onAddFact={handleAddFact}
  onSummaryUpdate={handleSummaryUpdate}
  onRegenerate={handleRegenerate}
/>
```

**Step 3: Verify**

Run: `cd frontend && npm run build`
Expected: Build succeeds with no type errors

**Step 4: Commit**

```bash
git add frontend/src/components/settings/ProfileCard.tsx frontend/src/pages/Settings.tsx
git commit -m "feat: add edit/regenerate buttons for AI summary in ProfileCard"
```

---

## Task 4: Frontend — Notifications Tab Email Address & Language

The design doc requires editable email address and email language selector. Current implementation only has toggles.

**Files:**
- Modify: `frontend/src/pages/Settings.tsx`

**Step 1: Add email/language fields to Notifications tab**

Replace the email notifications section in the Notifications `TabsContent` (current lines 586-601 in Settings.tsx) with:

```tsx
{/* Email notifications */}
<div className="space-y-3">
  <div className="flex items-center justify-between gap-4">
    <div className="space-y-0.5">
      <Label htmlFor="notify-email" className="cursor-pointer">
        {t("settings.notifications.emailToggle")}
      </Label>
    </div>
    <Switch
      id="notify-email"
      checked={notifyPrefs.email}
      onCheckedChange={(checked) => void handleNotifyToggle("email", checked)}
    />
  </div>

  {notifyPrefs.email && (
    <div className="pl-0 space-y-3">
      <div className="space-y-1.5">
        <Label className="text-xs text-muted-foreground">
          {t("settings.notifications.emailAddress")}
        </Label>
        <Input
          type="email"
          value={user?.notification_preferences?.email_address ?? user?.email ?? ""}
          onChange={(e) => {
            void handleNotifyMeta("email_address", e.target.value);
          }}
          className="max-w-sm"
        />
      </div>
      <div className="space-y-1.5">
        <Label className="text-xs text-muted-foreground">
          {t("settings.notifications.emailLanguage")}
        </Label>
        <Select
          value={user?.notification_preferences?.email_language ?? user?.language ?? "zh"}
          onValueChange={(val) => void handleNotifyMeta("email_language", val)}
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
    </div>
  )}
</div>
```

**Step 2: Add `handleNotifyMeta` handler**

Add this handler after the existing `handleNotifyToggle` function:

```typescript
async function handleNotifyMeta(key: string, value: string) {
  setError(null);
  try {
    const res = await authApi.updateMe({
      notification_preferences: {
        ...(user?.notification_preferences ?? {}),
        [key]: value,
      },
    });
    updateUser(res.data);
  } catch {
    setError(t("settings.errorLoad"));
  }
}
```

**Step 3: Add missing imports if needed**

The `Select`, `SelectTrigger`, `SelectValue`, `SelectContent`, `SelectItem` are already imported. The `Input` is already imported. No new imports needed.

**Step 4: Verify**

Run: `cd frontend && npm run build`
Expected: Build succeeds

**Step 5: Commit**

```bash
git add frontend/src/pages/Settings.tsx
git commit -m "feat: add email address and language fields to notifications tab"
```

---

## Task 5: Frontend — Show Preference Match Reason on Opportunity Cards

The design doc says preference match reason should appear inline on opportunity cards in the daily report, not just in the detail view.

**Files:**
- Modify: `frontend/src/components/opportunity-card.tsx`

**Step 1: Add match reason display**

In `frontend/src/components/opportunity-card.tsx`, add `Sparkles` to the lucide-react import:

```typescript
import { Star, Sparkles } from "lucide-react";
```

Then, after the badges row (after line 134, before the star/skip action row), add:

```tsx
{/* Preference match reason */}
{opp.preference_match_reason && (
  <div className="flex items-center gap-1.5 mt-2 text-xs text-amber-500/80">
    <Sparkles className="size-3 shrink-0" />
    <span className="line-clamp-1">{opp.preference_match_reason}</span>
  </div>
)}
```

**Step 2: Verify**

Run: `cd frontend && npm run build`
Expected: Build succeeds

**Step 3: Commit**

```bash
git add frontend/src/components/opportunity-card.tsx
git commit -m "feat: show preference match reason inline on opportunity cards"
```

---

## Task 6: Cleanup — Fix subtitle, Remove Stale i18n Keys

**Files:**
- Modify: `frontend/src/i18n/en.ts`
- Modify: `frontend/src/i18n/zh.ts`

**Step 1: Fix `settings.subtitle`**

In `en.ts`, change:
```typescript
subtitle: "Manage data sources, preferences, and view system status.",
```
to:
```typescript
subtitle: "Manage your account, channels, and preferences.",
```

In `zh.ts`, change:
```typescript
subtitle: "管理数据源、偏好和查看系统状态。",
```
to:
```typescript
subtitle: "管理你的账号、频道和偏好设置。",
```

**Step 2: Remove stale i18n keys from en.ts**

Remove these keys from `en.ts` settings section:
- `systemStatus`, `totalOpportunities`, `latestReport`, `noStats` (System Status tab — deleted)
- `dataSources`, `noSources`, `platformLabel`, `identifierLabel`, `tierLabel`, `inactive` (old Data Sources tab)
- `factSourceStated`, `factSourceLearned`, `factSourceOnboarding`, `evidenceCount` (old MemoryManager)
- The entire `schedule: { ... }` block (old Schedule tab)

**Step 3: Remove stale i18n keys from zh.ts**

Remove the same set of keys from `zh.ts`.

**Step 4: Verify**

Run: `cd frontend && npm run build`
Expected: Build succeeds (no code references these removed keys)

**Step 5: Commit**

```bash
git add frontend/src/i18n/en.ts frontend/src/i18n/zh.ts
git commit -m "chore: fix settings subtitle, remove stale i18n keys"
```

---

## Task 7: Cleanup — Remove Stale API & Type Artifacts

**Files:**
- Modify: `frontend/src/api/endpoints.ts`
- Modify: `frontend/src/api/types.ts`

**Step 1: Remove `scheduleApi` from endpoints.ts**

Delete the entire `scheduleApi` block (lines 182-185):

```typescript
// DELETE THIS:
export const scheduleApi = {
  get: () => api.get<SchedulePreferences>("/schedule").then(r => r.data),
  update: (prefs: SchedulePreferences) => api.put<SchedulePreferences>("/schedule", prefs).then(r => r.data),
};
```

Also remove `SchedulePreferences` from the import list at the top.

**Step 2: Remove stale types from types.ts**

Delete these interfaces (lines 184-199):

```typescript
// DELETE THIS:
export interface ScheduleConfig {
  enabled: boolean;
  hour: number;
  minute: number;
  timezone: string;
}

export interface SchedulePreferences {
  schedule: ScheduleConfig;
  notify: NotifyConfig;
}
```

Keep `NotifyConfig` — it may still be used.

**Step 3: Verify no code references the deleted exports**

Run: `cd frontend && npm run build`
Expected: Build succeeds. If any file references `scheduleApi` or `SchedulePreferences`, the build will fail and we fix those references.

**Step 4: Commit**

```bash
git add frontend/src/api/endpoints.ts frontend/src/api/types.ts
git commit -m "chore: remove stale scheduleApi and schedule types"
```

---

## Task 8: Final Verification

**Step 1: Full frontend build**

Run: `cd frontend && npm run build`
Expected: Build succeeds with zero errors

**Step 2: Backend import check**

Run: `cd backend && python -c "from app.main import app; print('OK')"`
Expected: OK

**Step 3: Review all changes**

Run: `git diff --stat`
Expected: All modified files accounted for, no unexpected changes

**Step 4: Final commit (if any leftover fixes)**

```bash
git add -A
git commit -m "chore: final cleanup for settings redesign gaps"
```
