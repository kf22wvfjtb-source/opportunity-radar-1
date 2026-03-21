# Settings Page Redesign

**Date**: 2026-03-03
**Status**: Approved

## Context

The current Settings page has 5 tabs (Account, Data Sources, Personalization, Schedule & Notifications, System Status). After a thorough review of each tab's content, user experience, and commercial implications, we identified several issues:

- **Data Sources** exposes internal implementation details (platform, identifier, tier) and asks users to manage data pipelines—something most users neither want nor should do.
- **Personalization** has redundant components (AI Understanding + Self Description are two views of the same data) and puts analytics (PersonalizationImpact) in a configuration context.
- **Schedule & Notifications** combines two concerns and over-engineers scheduling when MVP only needs a daily auto-run.
- **System Status** has no actionable value in settings—statistics belong on the dashboard/daily report page.

## Decision: 5 Tabs → 4 Tabs

| Original Tab | Decision | New Tab |
|---|---|---|
| Account | Keep + enhance | **Account** |
| Data Sources | Reposition as channel subscription | **Channels** |
| Personalization | Redesign with unified profile card | **Personalization** |
| Schedule & Notifications | Simplify to notifications only | **Notifications** |
| System Status | **Delete** | — |

## Tab 1: Account

**Changes**: Add password change and account deletion.

### Content
- Email (read-only)
- Display name (editable)
- Language preference (zh / en)
- **Change password** (new) — requires old password + new password + confirm
- **Delete account** (new) — with confirmation flow, deletes all user data

### Not included
- Theme toggle — already in sidebar
- Avatar upload — not critical for this product type
- 2FA, session management — over-engineering for MVP

## Tab 2: Channels (formerly Data Sources)

**Core concept change**: Users don't manage data pipelines; they subscribe to information channels.

### Design
- Grid of platform cards (all 10 collectors), each with a toggle on/off
- Default enabled for new users: Reddit (curated subreddits), HN, V2EX
- Each platform card shows: icon, name, status (enabled/disabled), sub-source count
- Clicking "Manage" on a platform expands to show/edit specific sub-sources
- Advanced section at bottom: custom RSS feeds

### Supported platforms (from backend collectors)
1. Reddit
2. Hacker News
3. V2EX
4. GitHub
5. Product Hunt
6. Lobsters
7. Dev.to
8. Stack Overflow
9. Jike (即刻)
10. RSS (custom)

### What's hidden from users
- `tier` (internal priority)
- `identifier` (raw API parameter)
- `platform` string (replaced by visual cards)

### Commercial notes
- Free tier: 3-4 platforms enabled
- Pro tier: all platforms + custom RSS
- Per-platform sub-source limits by tier

## Tab 3: Personalization

**Core change**: Merge UnderstandingCard + SelfDescription into one unified "My Profile" card. Remove PersonalizationImpact (moves to daily report). Simplify MemoryManager.

### Layout: Single column, two sections

#### Section 1: My Profile Card
- **AI narrative summary** (top) — generated from facts + user description
  - Read-only by default with "Edit" and "Regenerate" buttons
  - Shows metadata: based on N facts, updated Xh ago, version
- **Separator line**
- **User's supplementary description** (bottom) — free-text area for user input
  - "Your notes" feel, clearly labeled as user input
  - Save button

#### Section 2: Memory (Facts) — Collapsed by Default
- **Collapsible section**: "▾ N memories" header to expand
- **Simplified display**: Only show fact text + delete button
  - No confidence dots
  - No priority bars
  - No evidence count
  - No source labels (learned/stated/onboarding)
- **Flat list**: No category grouping (lighter feel)
- **Add input**: Simple text input at bottom to add new facts
- **Clear all**: Available but requires confirmation

### Moved out: PersonalizationImpact
- Moves to daily report page
- Each opportunity card shows matched fact tags (e.g., "Matched: Python, AI applications")
- Click to expand for detailed boost/suppress explanation

## Tab 4: Notifications (formerly Schedule & Notifications)

**Core change**: Remove scheduling UI entirely. MVP uses fixed daily auto-run + manual trigger from daily report page.

### Content
- **Email notifications**
  - Toggle: enable/disable daily report email
  - Recipient address (default: registration email, editable)
  - Email language preference
- **In-app notifications**
  - Toggle: new report notification

### Analysis scheduling (moved out of UI)
- Backend runs analysis once daily (cron job, fixed time e.g., 2:00 AM)
- Users can manually trigger analysis from the daily report page
- No scheduling UI needed for MVP

### Future expansion (not in MVP)
- Telegram, Discord, Slack webhook notifications
- WeChat push notifications
- RSS feed output
- Multiple daily analysis runs (Pro feature)

## Deleted: System Status Tab

### Where the data goes
- **Opportunity statistics** (total, interested, building, dismissed, feedback) → daily report page header or sidebar
- **Latest report date** → already visible on daily report page

## Summary of Side Effects

1. **Daily report page gains**:
   - PersonalizationImpact on each opportunity card
   - Opportunity statistics (from deleted System Status tab)
   - Manual "Run Analysis" trigger button

2. **Backend needs**:
   - Change password API endpoint
   - Delete account API endpoint
   - Fixed daily cron job (instead of user-configurable schedule)

3. **Onboarding (noted, separate project)**:
   - New user registration should include cold-start questionnaire
   - Not part of settings page redesign
