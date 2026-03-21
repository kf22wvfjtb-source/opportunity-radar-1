# Settings Page Redesign — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Restructure Settings from 5 tabs to 4 tabs (Account+, Channels, Personalization, Notifications), removing System Status, redesigning Data Sources into channel cards, merging personalization components into a unified profile card, and simplifying schedule to notifications-only.

**Architecture:** Backend gets 3 new endpoints (change password, delete account, source toggle). Frontend Settings.tsx is restructured with new tab components. PersonalizationImpact moves to daily report. i18n updated for both languages.

**Tech Stack:** FastAPI, SQLAlchemy async, React 19, TypeScript, Tailwind CSS v4, shadcn/ui, i18next

**Design Doc:** `docs/plans/2026-03-03-settings-page-redesign.md`

---

## Task 1: Backend — Change Password Endpoint

**Files:**
- Modify: `backend/src/app/api/v1/auth.py`
- Test: `backend/tests/api/test_auth.py`

**Step 1: Write the failing test**

In `backend/tests/api/test_auth.py`, add:

```python
@pytest.mark.asyncio
async def test_change_password(client, auth_headers, test_user_password):
    """PUT /api/v1/auth/change-password should update password."""
    resp = await client.put(
        "/api/v1/auth/change-password",
        json={
            "current_password": test_user_password,
            "new_password": "newpass123",
        },
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "password_changed"

    # Verify new password works for login
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "test@example.com", "password": "newpass123"},
    )
    assert login_resp.status_code == 200


@pytest.mark.asyncio
async def test_change_password_wrong_current(client, auth_headers):
    """PUT /api/v1/auth/change-password should reject wrong current password."""
    resp = await client.put(
        "/api/v1/auth/change-password",
        json={
            "current_password": "wrongpassword",
            "new_password": "newpass123",
        },
        headers=auth_headers,
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_change_password_too_short(client, auth_headers, test_user_password):
    """PUT /api/v1/auth/change-password should reject short new password."""
    resp = await client.put(
        "/api/v1/auth/change-password",
        json={
            "current_password": test_user_password,
            "new_password": "abc",
        },
        headers=auth_headers,
    )
    assert resp.status_code == 422
```

**Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/api/test_auth.py -k "change_password" -v`
Expected: FAIL — endpoint does not exist

**Step 3: Write implementation**

In `backend/src/app/api/v1/auth.py`, add after the existing `UpdateProfileRequest`:

```python
class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


@router.put("/change-password")
async def change_password(
    body: ChangePasswordRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    if len(body.new_password) < 6:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Password must be at least 6 characters",
        )

    repo = UserRepo(db)
    user = await repo.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect",
        )

    await repo.update(user_id, password_hash=hash_password(body.new_password))
    return {"status": "password_changed"}
```

**Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/api/test_auth.py -k "change_password" -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/app/api/v1/auth.py backend/tests/api/test_auth.py
git commit -m "feat: add change password endpoint"
```

---

## Task 2: Backend — Delete Account Endpoint

**Files:**
- Modify: `backend/src/app/api/v1/auth.py`
- Modify: `backend/src/app/repos/user_repo.py`
- Test: `backend/tests/api/test_auth.py`

**Step 1: Write the failing test**

```python
@pytest.mark.asyncio
async def test_delete_account(client, auth_headers, test_user_password):
    """DELETE /api/v1/auth/me should delete all user data."""
    resp = await client.request(
        "DELETE",
        "/api/v1/auth/me",
        json={"password": test_user_password},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "account_deleted"

    # Verify login no longer works
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "test@example.com", "password": test_user_password},
    )
    assert login_resp.status_code == 401


@pytest.mark.asyncio
async def test_delete_account_wrong_password(client, auth_headers):
    """DELETE /api/v1/auth/me should reject wrong password."""
    resp = await client.request(
        "DELETE",
        "/api/v1/auth/me",
        json={"password": "wrongpassword"},
        headers=auth_headers,
    )
    assert resp.status_code == 401
```

**Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/api/test_auth.py -k "delete_account" -v`
Expected: FAIL

**Step 3: Write implementation**

In `backend/src/app/repos/user_repo.py`, add:

```python
async def delete_with_data(self, user_id: uuid.UUID) -> bool:
    """Hard-delete user and all related data."""
    from app.models.user_fact import UserFact
    from app.models.notification import Notification
    from app.models.opportunity_note import OpportunityNote
    from app.models.feedback import OpportunityFeedback
    from app.models.opportunity import Opportunity
    from app.models.daily_report import DailyReport
    from app.models.preference import UserPreferenceProfile
    from app.models.source import Source

    # Delete in FK-safe order
    for model in [
        Notification, OpportunityNote, UserFact, OpportunityFeedback,
        Opportunity, DailyReport, UserPreferenceProfile, Source,
    ]:
        stmt = delete(model).where(model.user_id == user_id)
        await self.session.execute(stmt)

    stmt = delete(User).where(User.id == user_id)
    result = await self.session.execute(stmt)
    await self.session.commit()
    return result.rowcount > 0
```

Add `from sqlalchemy import select, delete` at top of file.

In `backend/src/app/api/v1/auth.py`, add:

```python
class DeleteAccountRequest(BaseModel):
    password: str


@router.delete("/me")
async def delete_account(
    body: DeleteAccountRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    repo = UserRepo(db)
    user = await repo.get_by_id(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Password is incorrect",
        )

    await repo.delete_with_data(user_id)
    return {"status": "account_deleted"}
```

**Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/api/test_auth.py -k "delete_account" -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/app/api/v1/auth.py backend/src/app/repos/user_repo.py backend/tests/api/test_auth.py
git commit -m "feat: add delete account endpoint with cascade data deletion"
```

---

## Task 3: Backend — Source Toggle (Enable/Disable) Endpoint

**Files:**
- Modify: `backend/src/app/api/v1/sources.py`
- Modify: `backend/src/app/repos/source_repo.py`
- Test: `backend/tests/api/test_sources.py` (create if needed)

**Step 1: Write the failing test**

```python
@pytest.mark.asyncio
async def test_toggle_source(client, auth_headers, test_source_id):
    """PATCH /api/v1/sources/{id} should toggle is_active."""
    resp = await client.patch(
        f"/api/v1/sources/{test_source_id}",
        json={"is_active": False},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["is_active"] is False

    # Toggle back on
    resp = await client.patch(
        f"/api/v1/sources/{test_source_id}",
        json={"is_active": True},
        headers=auth_headers,
    )
    assert resp.status_code == 200
    assert resp.json()["is_active"] is True
```

**Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/api/test_sources.py -k "toggle_source" -v`
Expected: FAIL

**Step 3: Write implementation**

In `backend/src/app/repos/source_repo.py`, add:

```python
async def update(self, source_id: uuid.UUID, user_id: uuid.UUID, **kwargs) -> Source | None:
    stmt = select(Source).where(Source.id == source_id, Source.user_id == user_id)
    result = await self.session.execute(stmt)
    source = result.scalar_one_or_none()
    if not source:
        return None
    for key, value in kwargs.items():
        setattr(source, key, value)
    await self.session.commit()
    await self.session.refresh(source)
    return source
```

In `backend/src/app/api/v1/sources.py`, add:

```python
class UpdateSourceRequest(BaseModel):
    is_active: bool | None = None
    name: str | None = None


@router.patch("/{source_id}")
async def update_source(
    source_id: uuid.UUID,
    body: UpdateSourceRequest,
    user_id: uuid.UUID = Depends(get_current_user_id),
    repo: SourceRepo = Depends(get_source_repo),
):
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")

    source = await repo.update(source_id, user_id, **updates)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    return _source_response(source)
```

Note: ensure `_source_response` helper exists or inline the serialization.

**Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/api/test_sources.py -k "toggle_source" -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/app/api/v1/sources.py backend/src/app/repos/source_repo.py backend/tests/api/test_sources.py
git commit -m "feat: add source toggle (PATCH) endpoint for enable/disable"
```

---

## Task 4: Frontend — Add API Methods for New Endpoints

**Files:**
- Modify: `frontend/src/api/endpoints.ts`
- Modify: `frontend/src/api/types.ts`

**Step 1: Add types**

In `frontend/src/api/types.ts`, add:

```typescript
export interface ChangePasswordRequest {
  current_password: string;
  new_password: string;
}

export interface DeleteAccountRequest {
  password: string;
}
```

**Step 2: Add API methods**

In `frontend/src/api/endpoints.ts`, add to `authApi`:

```typescript
changePassword: (data: ChangePasswordRequest) =>
  api.put("/auth/change-password", data),
deleteAccount: (data: DeleteAccountRequest) =>
  api.delete("/auth/me", { data }),
```

Add to `sourceApi`:

```typescript
toggleActive: (id: string, isActive: boolean) =>
  api.patch(`/sources/${id}`, { is_active: isActive }),
```

**Step 3: Commit**

```bash
git add frontend/src/api/endpoints.ts frontend/src/api/types.ts
git commit -m "feat: add frontend API methods for password change, account delete, source toggle"
```

---

## Task 5: Frontend — Restructure Settings Tabs (5→4)

This is the core structural change. We remove System Status tab, rename tabs, and reorganize imports.

**Files:**
- Modify: `frontend/src/pages/Settings.tsx`
- Modify: `frontend/src/i18n/en.ts`
- Modify: `frontend/src/i18n/zh.ts`

**Step 1: Update i18n keys**

In both `en.ts` and `zh.ts`, update `settings.tabs`:

```typescript
// en.ts
tabs: {
  account: "Account",
  channels: "Channels",
  personalization: "Personalization",
  notifications: "Notifications",
},

// zh.ts
tabs: {
  account: "账号",
  channels: "信息频道",
  personalization: "个性化",
  notifications: "通知",
},
```

Add new i18n keys needed for upcoming tasks:

```typescript
// en.ts - add to settings:
changePassword: {
  title: "Change Password",
  currentPassword: "Current Password",
  newPassword: "New Password",
  confirmPassword: "Confirm New Password",
  mismatch: "Passwords do not match",
  tooShort: "Password must be at least 6 characters",
  success: "Password changed successfully",
  wrongCurrent: "Current password is incorrect",
},
deleteAccount: {
  title: "Delete Account",
  description: "Permanently delete your account and all associated data. This action cannot be undone.",
  confirmPassword: "Enter your password to confirm",
  button: "Delete My Account",
  confirming: "Deleting...",
},
channels: {
  title: "Information Channels",
  subtitle: "Choose the developer communities you want to monitor for opportunities",
  enabled: "Enabled",
  disabled: "Disabled",
  sources: "{{count}} sources",
  manage: "Manage",
  defaultLabel: "Default",
  customRss: "Custom RSS",
  customRssDesc: "Add any RSS feed as a data source",
  addRss: "Add RSS Feed",
  urlPlaceholder: "https://example.com/rss",
  namePlaceholder: "Feed name",
},
notifications: {
  title: "Notifications",
  emailToggle: "Daily report email",
  emailAddress: "Recipient email",
  emailLanguage: "Email language",
  inAppToggle: "In-app notifications",
  inAppDesc: "Get notified when a new report is ready",
},
profile: {
  title: "My Profile",
  aiSummary: "AI's Understanding",
  yourNotes: "Your Notes",
  regenerate: "Regenerate",
  regenerating: "Regenerating...",
  edit: "Edit",
  save: "Save",
  cancel: "Cancel",
  memories: "{{count}} memories",
  expandMemories: "Show memories",
  collapseMemories: "Hide memories",
  addMemory: "Tell the system about yourself...",
  addButton: "Add",
  clearAll: "Clear all",
  clearAllConfirm: "Confirm clear all?",
  noSummary: "No profile summary yet",
  noSummaryHint: "Add some memories or provide feedback to generate your profile",
  basedOnFacts: "Based on {{count}} memories",
  updatedAgo: "Updated {{time}} ago",
},
```

**Step 2: Update Settings.tsx tab structure**

In `frontend/src/pages/Settings.tsx`, update the `<Tabs>` component:
- Change `defaultValue="account"` (keep)
- Remove `status` TabsTrigger and TabsContent
- Rename `sources` → `channels`
- Rename `schedule` → `notifications`
- Update icons: Radio → Radio for channels, Clock → Bell for notifications
- Remove BarChart3 import, Stats-related state, StatusTab component

**Step 3: Remove System Status tab**

Remove: `StatusTab` component, `StatCard` component, `stats` state, `statsApi.get()` call from `fetchAll`, all stats-related i18n keys.

**Step 4: Remove old schedule state**

Remove: `schedulePrefs`, `scheduleSaving`, `scheduleSaved`, `handleScheduleChange`, `handleNotifyChange`, `computeNextRun`, `detectedTimezone`, old `ScheduleTab` component.

**Step 5: Verify app builds**

Run: `cd frontend && npm run build`
Expected: Build succeeds with no type errors

**Step 6: Commit**

```bash
git add frontend/src/pages/Settings.tsx frontend/src/i18n/en.ts frontend/src/i18n/zh.ts
git commit -m "refactor: restructure settings from 5 tabs to 4 (remove system status, rename tabs)"
```

---

## Task 6: Frontend — Account Tab Enhancement (Password + Delete)

**Files:**
- Modify: `frontend/src/pages/Settings.tsx` (AccountTab component)

**Step 1: Add password change section to AccountTab**

After the existing language select and separator, add:

```tsx
{/* Change Password */}
<Separator />
<SectionHeading
  icon={<Lock className="size-5 text-orange-500" />}
  title={t("settings.changePassword.title")}
/>
<div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
  <div className="space-y-2">
    <Label>{t("settings.changePassword.currentPassword")}</Label>
    <Input type="password" value={currentPassword} onChange={...} />
  </div>
  <div className="space-y-2">
    <Label>{t("settings.changePassword.newPassword")}</Label>
    <Input type="password" value={newPassword} onChange={...} />
  </div>
</div>
<Button onClick={handleChangePassword} disabled={changingPassword}>
  {t("settings.changePassword.title")}
</Button>
```

**Step 2: Add delete account section (danger zone)**

At the bottom of AccountTab:

```tsx
{/* Danger Zone */}
<Separator />
<div className="rounded-lg border border-destructive/20 p-4 space-y-3">
  <h4 className="text-sm font-semibold text-destructive">
    {t("settings.deleteAccount.title")}
  </h4>
  <p className="text-xs text-muted-foreground">
    {t("settings.deleteAccount.description")}
  </p>
  {showDeleteConfirm ? (
    <div className="flex items-center gap-3">
      <Input type="password" placeholder={t("settings.deleteAccount.confirmPassword")} ... />
      <Button variant="destructive" onClick={handleDeleteAccount}>
        {t("settings.deleteAccount.button")}
      </Button>
      <Button variant="ghost" onClick={() => setShowDeleteConfirm(false)}>
        {t("common.cancel")}
      </Button>
    </div>
  ) : (
    <Button variant="outline" className="text-destructive" onClick={() => setShowDeleteConfirm(true)}>
      {t("settings.deleteAccount.button")}
    </Button>
  )}
</div>
```

**Step 3: Wire up handlers**

- `handleChangePassword`: calls `authApi.changePassword()`, shows success/error
- `handleDeleteAccount`: calls `authApi.deleteAccount()`, then `logout()` from AuthContext

**Step 4: Verify**

Run: `cd frontend && npm run build`
Expected: Build succeeds

**Step 5: Commit**

```bash
git add frontend/src/pages/Settings.tsx
git commit -m "feat: add change password and delete account to Account tab"
```

---

## Task 7: Frontend — Channels Tab (Replace Data Sources)

**Files:**
- Create: `frontend/src/components/settings/ChannelGrid.tsx`
- Modify: `frontend/src/pages/Settings.tsx`

**Step 1: Create ChannelGrid component**

This is the core new component. It shows a grid of platform cards, each with a toggle.

Platform metadata (hardcoded in component):
```typescript
const PLATFORMS = [
  { id: "reddit", name: "Reddit", icon: "🟠", defaultSources: ["SaaS", "startups", "indiehackers"] },
  { id: "hn", name: "Hacker News", icon: "🔶", defaultSources: ["topstories", "askstories", "showstories"] },
  { id: "v2ex", name: "V2EX", icon: "💬", defaultSources: ["programmer", "create"] },
  { id: "github", name: "GitHub", icon: "🐙", defaultSources: [] },
  { id: "producthunt", name: "Product Hunt", icon: "🚀", defaultSources: ["today"] },
  { id: "lobsters", name: "Lobsters", icon: "🦞", defaultSources: ["hottest"] },
  { id: "devto", name: "Dev.to", icon: "📝", defaultSources: ["discuss_daily"] },
  { id: "stackoverflow", name: "Stack Overflow", icon: "📊", defaultSources: ["unanswered"] },
  { id: "jike", name: "即刻", icon: "🫧", defaultSources: [] },
  { id: "rss", name: "RSS", icon: "📡", defaultSources: [] },
] as const;
```

Each card shows:
- Platform icon + name
- Enabled/disabled badge
- Number of active sources
- Toggle switch (calls sourceApi.toggleActive or creates/deletes sources)

**Step 2: Wire into Settings.tsx**

Replace the old `SourcesTab` content with `<ChannelGrid>`.

The ChannelGrid receives `sources` and callbacks for toggling/managing.

**Step 3: Handle platform toggle logic**

When user toggles a platform ON:
- If platform has no sources for this user, create default sources for that platform
- Sources use the `defaultSources` identifiers from PLATFORMS metadata

When user toggles a platform OFF:
- Set all sources for that platform to `is_active: false` (uses new PATCH endpoint)

**Step 4: RSS custom section**

At the bottom, a simple form for adding custom RSS feeds (platform = "rss", identifier = URL).

**Step 5: Verify**

Run: `cd frontend && npm run build`
Expected: Build succeeds

**Step 6: Commit**

```bash
git add frontend/src/components/settings/ChannelGrid.tsx frontend/src/pages/Settings.tsx
git commit -m "feat: replace data sources with channel grid cards"
```

---

## Task 8: Frontend — Unified Profile Card (Personalization Tab)

**Files:**
- Create: `frontend/src/components/settings/ProfileCard.tsx`
- Modify: `frontend/src/pages/Settings.tsx`
- Delete (later): `frontend/src/components/settings/UnderstandingCard.tsx`
- Delete (later): `frontend/src/components/settings/SelfDescription.tsx`
- Delete (later): `frontend/src/components/settings/PersonalizationImpact.tsx`

**Step 1: Create ProfileCard component**

Single card with 3 sections:
1. **AI Summary** (top): narrative text with edit/regenerate buttons
2. **User Notes** (middle): textarea for user's self-description
3. **Memories** (bottom, collapsed): flat list of facts with add/delete

Props:
```typescript
interface ProfileCardProps {
  summary: NarrativeSummary | null;
  profileText: string;
  facts: UserFact[];
  onSummaryUpdate: (text: string) => Promise<void>;
  onRegenerate: () => Promise<void>;
  onProfileChange: (text: string) => void;
  onProfileSave: () => Promise<void>;
  profileSaving: boolean;
  profileSaved: boolean;
  onDeleteFact: (id: string) => Promise<void>;
  onClearAll: () => Promise<void>;
  onAddFact: (text: string) => Promise<void>;
  t: TFunction;
}
```

Design:
- Gradient border card (keep the premium feel from UnderstandingCard)
- AI summary section: rich text with **bold** and ~~strikethrough~~
- Separator line
- User notes textarea (code-editor feel from SelfDescription)
- Collapsible "▾ N memories" section
  - Flat list (no categories), just fact text + [×] button
  - Add input at bottom

**Step 2: Replace personalization tab content**

In Settings.tsx, replace the 7/5 grid layout with single `<ProfileCard>`.

**Step 3: Remove old components**

Delete the imports and files for: UnderstandingCard, SelfDescription, MemoryManager, PersonalizationImpact.

Keep the PersonalizationImpact component file for now (Task 10 will move it to daily report).

**Step 4: Verify**

Run: `cd frontend && npm run build`
Expected: Build succeeds

**Step 5: Commit**

```bash
git add frontend/src/components/settings/ProfileCard.tsx frontend/src/pages/Settings.tsx
git rm frontend/src/components/settings/UnderstandingCard.tsx
git rm frontend/src/components/settings/SelfDescription.tsx
git rm frontend/src/components/settings/MemoryManager.tsx
git commit -m "feat: unified profile card for personalization tab"
```

---

## Task 9: Frontend — Notifications Tab (Simplified)

**Files:**
- Modify: `frontend/src/pages/Settings.tsx`

**Step 1: Create NotificationsTab component**

Simple tab with:
- Email notifications section:
  - Toggle: daily report email on/off
  - Email address input (default from user.email)
  - Email language selector
- In-app notifications section:
  - Toggle: new report notifications on/off

Uses `user.notification_preferences` JSONB field for storage. Saves via `authApi.updateMe({ notification_preferences: {...} })`.

**Step 2: Wire up**

Read initial values from `user.notification_preferences`. On each toggle/change, call `authApi.updateMe` with updated preferences.

**Step 3: Remove old ScheduleTab**

Remove the `ScheduleTab` component and all schedule-related code from Settings.tsx (schedulePrefs state, scheduleApi calls, etc.).

**Step 4: Verify**

Run: `cd frontend && npm run build`
Expected: Build succeeds

**Step 5: Commit**

```bash
git add frontend/src/pages/Settings.tsx
git commit -m "feat: simplified notifications tab (remove scheduling UI)"
```

---

## Task 10: Frontend — Move PersonalizationImpact to Daily Report

**Files:**
- Modify: `frontend/src/pages/DailyReport.tsx`
- Modify: `frontend/src/components/briefing/EnhancedCard.tsx` or `CompactRow.tsx`

**Step 1: Add matched facts display to opportunity cards**

In each opportunity card (EnhancedCard/CompactRow), check if `opportunity.matched_fact_ids` exists and is non-empty. If so, display a small "Matched: fact1, fact2" tag section.

This replaces the full PersonalizationImpact panel with inline per-card context.

**Step 2: Implementation**

Add to card components:
```tsx
{opportunity.preference_match_reason && (
  <div className="flex items-center gap-1.5 text-xs text-amber-500/80">
    <Sparkles className="size-3" />
    <span>{opportunity.preference_match_reason}</span>
  </div>
)}
```

**Step 3: Clean up PersonalizationImpact**

Delete: `frontend/src/components/settings/PersonalizationImpact.tsx`
Remove: `preferenceApi.getImpact()` call from Settings.tsx fetchAll
Remove: `impacts` state from Settings.tsx

**Step 4: Verify**

Run: `cd frontend && npm run build`
Expected: Build succeeds

**Step 5: Commit**

```bash
git rm frontend/src/components/settings/PersonalizationImpact.tsx
git add frontend/src/pages/DailyReport.tsx frontend/src/components/briefing/EnhancedCard.tsx
git add frontend/src/pages/Settings.tsx
git commit -m "feat: show preference match reason inline on opportunity cards, remove PersonalizationImpact from settings"
```

---

## Task 11: i18n — Complete Chinese translations

**Files:**
- Modify: `frontend/src/i18n/zh.ts`

**Step 1: Add all new Chinese translations**

Mirror all new English keys added in Task 5 with Chinese translations:

```typescript
// zh.ts
changePassword: {
  title: "修改密码",
  currentPassword: "当前密码",
  newPassword: "新密码",
  confirmPassword: "确认新密码",
  mismatch: "两次输入的密码不一致",
  tooShort: "密码至少需要 6 个字符",
  success: "密码修改成功",
  wrongCurrent: "当前密码不正确",
},
deleteAccount: {
  title: "删除账号",
  description: "永久删除你的账号和所有相关数据。此操作不可撤销。",
  confirmPassword: "输入密码以确认",
  button: "删除我的账号",
  confirming: "删除中...",
},
channels: {
  title: "信息频道",
  subtitle: "选择你想关注的开发者社区，我们会从中发现机会",
  enabled: "已开启",
  disabled: "未开启",
  sources: "{{count}} 个源",
  manage: "管理",
  defaultLabel: "默认",
  customRss: "自定义 RSS",
  customRssDesc: "添加任意 RSS feed 作为数据源",
  addRss: "添加 RSS",
  urlPlaceholder: "https://example.com/rss",
  namePlaceholder: "Feed 名称",
},
notifications: {
  title: "通知设置",
  emailToggle: "每日日报邮件",
  emailAddress: "收件邮箱",
  emailLanguage: "邮件语言",
  inAppToggle: "站内通知",
  inAppDesc: "新日报生成时通知你",
},
profile: {
  title: "我的画像",
  aiSummary: "AI 的理解",
  yourNotes: "你的补充",
  regenerate: "重新生成",
  regenerating: "生成中...",
  edit: "编辑",
  save: "保存",
  cancel: "取消",
  memories: "{{count}} 条记忆",
  expandMemories: "展开记忆",
  collapseMemories: "收起记忆",
  addMemory: "告诉系统关于你的信息...",
  addButton: "添加",
  clearAll: "清空全部",
  clearAllConfirm: "确认清空？",
  noSummary: "还没有画像摘要",
  noSummaryHint: "添加一些记忆或提供反馈来生成你的画像",
  basedOnFacts: "基于 {{count}} 条记忆",
  updatedAgo: "{{time}} 前更新",
},
```

**Step 2: Clean up unused i18n keys**

Remove keys for deleted features: `settings.tabs.status`, `settings.tabs.sources`, `settings.tabs.schedule`, `settings.systemStatus`, all `settings.schedule.*` keys, all `settings.impact.*` keys, all `settings.understanding.*` keys, all `settings.memory.*` keys, all `settings.description.*` keys.

**Step 3: Verify**

Run: `cd frontend && npm run build`
Expected: Build succeeds, no missing translation warnings

**Step 4: Commit**

```bash
git add frontend/src/i18n/en.ts frontend/src/i18n/zh.ts
git commit -m "feat: complete i18n for settings redesign (en + zh)"
```

---

## Task 12: Final Cleanup and Verification

**Files:**
- Various cleanup across modified files

**Step 1: Remove dead code**

- Remove any unused imports in Settings.tsx
- Remove `statsApi` from imports if no longer used
- Remove unused state variables
- Remove `scheduleApi` import from endpoints.ts if schedule tab is fully removed

**Step 2: Run full build**

Run: `cd frontend && npm run build`
Expected: Build succeeds with zero errors

**Step 3: Run backend tests**

Run: `cd backend && python -m pytest tests/ -v`
Expected: All tests pass

**Step 4: Manual smoke test**

- Navigate to Settings → verify 4 tabs show correctly
- Account tab → verify change password form, delete account section
- Channels tab → verify platform cards with toggles
- Personalization tab → verify unified profile card with collapsible memories
- Notifications tab → verify email and in-app toggles

**Step 5: Final commit**

```bash
git add -A
git commit -m "chore: cleanup dead code and verify settings redesign"
```
