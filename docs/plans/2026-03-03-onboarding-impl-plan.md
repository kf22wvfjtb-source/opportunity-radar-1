# Onboarding Redesign Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Replace the current 2-step onboarding wizard with a full-screen 3-step questionnaire + immersive 5-state analysis animation that transitions from cold (indigo) to warm (amber) as the AI discovers personalized opportunities.

**Architecture:** The onboarding lives as a full-screen takeover component rendered by `DailyReport.tsx` when `factCount === 0`. Steps 1-3 collect user facts via `POST /onboarding/complete`. After submission, the component auto-triggers the SSE pipeline (`/analyze/stream`) and renders a Canvas-based analysis animation. On completion, a "hook page" shows top 3 results and a CTA to enter the product.

**Tech Stack:** React 19, TypeScript, Canvas API for animations, SSE (EventSource), FastAPI, Tailwind CSS v4, i18next

**Design Doc:** `docs/plans/2026-03-03-onboarding-redesign.md`

---

## Task 1: Backend — Update onboarding endpoint

**Files:**
- Modify: `backend/src/app/api/v1/onboarding.py`

**Step 1: Update the OnboardingAnswers model and maps**

Add `goal` field, `student` situation, goal map, and expanded interests:

```python
class OnboardingAnswers(BaseModel):
    situation: str       # "solo_dev" | "founder" | "employed" | "student" | "curious"
    goal: str | None = None  # "build_fast" | "think_big" | "explore"
    interests: list[str] # ["devtools", "productivity", "ai_app", ...]
    freetext: str | None = None


SITUATION_MAP = {
    "solo_dev": "User is a solo developer looking for side project opportunities",
    "founder": "User is a full-time founder exploring product directions",
    "employed": "User is employed and looking for side income opportunities",
    "student": "User is a student exploring the tech opportunity space",
    "curious": "User is exploring the space out of curiosity, no specific commitment yet",
}

GOAL_MAP = {
    "build_fast": "User wants to quickly build and ship small projects",
    "think_big": "User wants to build a sustainable business with growth potential",
    "explore": "User is in exploration mode, open to discovering opportunities",
}

INTEREST_MAP = {
    "devtools": "developer tools",
    "productivity": "productivity tools",
    "ai_app": "AI applications",
    "saas": "SaaS products",
    "browser_extension": "browser extensions",
    "api_service": "API services",
    "automation": "automation tools",
    "data_tool": "data tools",
    "mobile_app": "mobile apps",
    "cli_tool": "CLI tools",
    "design_tool": "design tools",
    "fintech": "fintech products",
    "edtech": "education technology",
    "health_wellness": "health and wellness tools",
    "social_community": "social and community platforms",
}
```

**Step 2: Update `complete_onboarding` to handle goal**

Add goal fact creation between situation and interest blocks:

```python
    # Goal fact
    goal_text = GOAL_MAP.get(body.goal) if body.goal else None
    if goal_text:
        facts_data.append({
            "user_id": user_id,
            "fact": goal_text,
            "source": "onboarding",
        })
```

**Step 3: Run existing tests to verify no regressions**

Run: `cd backend && python -m pytest tests/api/test_onboarding.py -v`

Expected: All 5 tests PASS (goal is optional, so old payloads still work).

**Step 4: Commit**

```bash
git add backend/src/app/api/v1/onboarding.py
git commit -m "feat: add goal field and expand onboarding options"
```

---

## Task 2: Backend — Update onboarding tests

**Files:**
- Modify: `backend/tests/api/test_onboarding.py`

**Step 1: Update `test_complete_onboarding_full` to include goal**

```python
@pytest.mark.anyio
async def test_complete_onboarding_full(client, mock_fact_repo):
    """All question types (situation + goal + interests + freetext) produce facts."""
    created = [
        _make_fact(fact="User is a solo developer looking for side project opportunities"),
        _make_fact(fact="User wants to quickly build and ship small projects"),
        _make_fact(fact="User is interested in developer tools, AI applications"),
        _make_fact(fact="I want to build something for small businesses", source="stated"),
    ]
    mock_fact_repo.create_many.return_value = created

    response = await client.post(
        "/api/v1/onboarding/complete",
        json={
            "situation": "solo_dev",
            "goal": "build_fast",
            "interests": ["devtools", "ai_app"],
            "freetext": "I want to build something for small businesses",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["facts_created"] == 4
    assert len(data["facts"]) == 4

    call_args = mock_fact_repo.create_many.call_args[0][0]
    assert len(call_args) == 4
    assert call_args[0]["source"] == "onboarding"  # situation
    assert call_args[1]["source"] == "onboarding"  # goal
    assert call_args[2]["source"] == "onboarding"  # interests
    assert call_args[3]["source"] == "stated"       # freetext
```

**Step 2: Add test for student situation and new interests**

```python
@pytest.mark.anyio
async def test_complete_onboarding_student_with_new_interests(client, mock_fact_repo):
    """Student situation with expanded interest options."""
    created = [
        _make_fact(fact="User is a student exploring the tech opportunity space"),
        _make_fact(fact="User is in exploration mode, open to discovering opportunities"),
        _make_fact(fact="User is interested in fintech products, education technology"),
    ]
    mock_fact_repo.create_many.return_value = created

    response = await client.post(
        "/api/v1/onboarding/complete",
        json={
            "situation": "student",
            "goal": "explore",
            "interests": ["fintech", "edtech"],
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["facts_created"] == 3

    call_args = mock_fact_repo.create_many.call_args[0][0]
    assert "student" in call_args[0]["fact"]
    assert "exploration mode" in call_args[1]["fact"]
    assert "fintech" in call_args[2]["fact"]
```

**Step 3: Run all onboarding tests**

Run: `cd backend && python -m pytest tests/api/test_onboarding.py -v`

Expected: All tests PASS.

**Step 4: Commit**

```bash
git add backend/tests/api/test_onboarding.py
git commit -m "test: update onboarding tests for goal field and expanded options"
```

---

## Task 3: Frontend — Rewrite OnboardingWizard component

**Files:**
- Modify: `frontend/src/components/onboarding/OnboardingWizard.tsx`

**Step 1: Rewrite the full component**

Replace the entire file with a full-screen, 3-step questionnaire:
- Step 1: "Who are you?" — 5 single-select options (solo_dev, founder, employed, student, curious)
- Step 2: "What's your goal?" — 3 single-select options (build_fast, think_big, explore)
- Step 3: "What interests you?" — 15 multi-select chips

Design specs:
- Full-screen dark background (#0a0a0a via `bg-[#0a0a0a]`)
- White text, monochrome. One question per screen.
- Selected option: white border + white text. Unselected: gray border + gray text.
- Minimal progress dots at top (3 dots, active = white, inactive = #333)
- "Next" button at bottom right, "Back" at bottom left (from step 2)
- Step 3 has "Start Analysis" button with sparkle icon
- Submits to `onboardingApi.complete()` with `{situation, goal, interests}` payload
- Calls `onComplete()` callback after successful submission

Key props remain: `onComplete: () => void`

The component should use `onboardingApi.complete()` from `@/api/endpoints` (not `factApi.create`), since the backend handles fact mapping.

**Step 2: Verify it renders correctly**

Run: `cd frontend && npm run build`

Expected: Build succeeds with no TypeScript errors.

**Step 3: Commit**

```bash
git add frontend/src/components/onboarding/OnboardingWizard.tsx
git commit -m "feat: rewrite OnboardingWizard as full-screen 3-step flow"
```

---

## Task 4: Frontend — Update API types for new onboarding schema

**Files:**
- Modify: `frontend/src/api/types.ts`

**Step 1: Update OnboardingAnswers interface**

Find and update:

```typescript
interface OnboardingAnswers {
  situation: string;
  goal?: string;
  interests: string[];
  freetext?: string;
}
```

**Step 2: Commit**

```bash
git add frontend/src/api/types.ts
git commit -m "feat: add goal field to OnboardingAnswers type"
```

---

## Task 5: Frontend — Create AnalysisAnimation component

**Files:**
- Create: `frontend/src/components/onboarding/AnalysisAnimation.tsx`

This is the most complex component. It renders a full-screen immersive animation driven by SSE events.

**Step 1: Create the component shell**

Component structure:
```typescript
interface AnalysisAnimationProps {
  onComplete: () => void;  // called when user clicks "View Full Report"
}

// SSE stage names → animation state mapping
const STAGE_MAP: Record<string, number> = {
  collecting: 0,
  filtering: 1,    // maps from SSE "stage1_filter" → renamed in component
  clustering: 2,   // maps from SSE "stage2_cluster"
  analyzing: 3,    // maps from SSE "stage3_analysis" / "analyzing"
  report: 4,       // maps from SSE "report"
};
```

The component:
1. Connects to `/analyze/stream` SSE endpoint on mount
2. Maps SSE `stage` events to animation states 0-4
3. Tracks `current`/`total` from SSE for stats display
4. On `complete` event, shows State 5 (hook page)

**Step 2: Implement the 5-state layout**

Shared chrome (always visible):
- **Top progress bar** (MUST match reference design exactly):
  - 5 labels in a horizontal row: "Collecting — Filtering — Clustering — Matching — Complete"
  - Labels connected by thin horizontal lines (`border-top` or `<hr>` segments, ~1px, #333)
  - **Completed stage**: lighter gray text (#a3a3a3) + a small filled circle-check icon (✓) to the RIGHT of the label text
  - **Active stage**: WHITE BOLD text + a small glowing dot BELOW the label (indigo #818cf8 for stages 0-2, amber #f59e0b for stages 3-4). The dot has a subtle glow/bloom effect.
  - **Future stage**: dim gray text (#666), no icon or dot
  - Centered horizontally with generous top padding (~24px)
- **Bottom status bar**: Left = action text, Right = stats. Text in #a3a3a3.
- **Background**: Full-screen #0a0a0a
- **Apple Intelligence border**: CSS `border-image` with animated conic-gradient at 12% opacity

Center visualization area switches based on current state:
- **State 0 (Collecting)**: `<RadarCanvas />` — Canvas with concentric circles (#1e293b), rotating indigo sweep line, data points appearing. Accent: #818cf8.
- **State 1 (Filtering)**: `<FunnelCanvas />` — CSS/SVG wireframe funnel with particles entering top, filter beam, particles emerging bottom. Accent: #818cf8.
- **State 2 (Clustering)**: `<ClusterCanvas />` — Particles aggregating into labeled groups. Halos: indigo with amber hints (#818cf8 → #f59e0b at 30%).
- **State 3 (Matching)**: `<MatchingView />` — Profile card left, connection lines center, scored opportunity cards right. Accent: #f59e0b amber.
- **State 4 (Complete)**: `<HookPage />` — Headline + top 3 cards (partially revealed) + CTA button. Accent: #f59e0b amber.

Implementation approach for Canvas animations:
- Use a single `<canvas>` element with `requestAnimationFrame` loop
- Each state has a render function that draws its visualization
- Transitions between states use a fade-out/fade-in (300ms)
- Particles are simple objects: `{x, y, vx, vy, label, platform, opacity, size}`
- Keep particle count reasonable (50-100) for performance

**Step 3: Implement State 4 (Complete / Hook Page)**

This is a React component (not Canvas):
- Headline: "Your first radar scan is complete" (i18n key)
- Stats: "Scanned {total} posts · {filtered} filtered · {clusters} clusters · {matched} match your profile"
- Top 3 opportunity cards in horizontal row: dark surface (#1a1a1a), amber score badge, title, 1-line description, 2 tags, bottom half fades to dark
- "...and N more opportunities waiting"
- CTA button: amber (#f59e0b) background, dark text, "View Full Report →"
- Below CTA: "Your daily scans run automatically at 8:00 AM"
- Calls `onComplete()` on CTA click

Stats values come from accumulated SSE events (collecting total, filtering passed count, cluster count, match count).

**Step 4: Verify build**

Run: `cd frontend && npm run build`

Expected: Build succeeds.

**Step 5: Commit**

```bash
git add frontend/src/components/onboarding/AnalysisAnimation.tsx
git commit -m "feat: add immersive analysis animation with cold-to-warm color arc"
```

---

## Task 6: Frontend — Integrate into DailyReport

**Files:**
- Modify: `frontend/src/pages/DailyReport.tsx`

**Step 1: Add analysis animation state**

Add state to track whether we're in the onboarding analysis flow:

```typescript
const [showOnboardingAnimation, setShowOnboardingAnimation] = useState(false);
```

**Step 2: Update OnboardingWizard completion handler**

When onboarding completes, instead of calling `connectToStream()` directly, set `showOnboardingAnimation = true`. The `AnalysisAnimation` component handles its own SSE connection internally.

```typescript
if (!report && !loading && !triggering && factCount === 0 && !showOnboardingAnimation) {
  return (
    <OnboardingWizard
      onComplete={() => {
        setShowOnboardingAnimation(true);
        void onboardingApi.status().then(res => setFactCount(res.data.fact_count)).catch(() => {});
      }}
    />
  );
}

if (showOnboardingAnimation) {
  return (
    <AnalysisAnimation
      onComplete={() => {
        setShowOnboardingAnimation(false);
        void fetchReport();
      }}
    />
  );
}
```

**Step 3: Verify build**

Run: `cd frontend && npm run build`

Expected: Build succeeds.

**Step 4: Commit**

```bash
git add frontend/src/pages/DailyReport.tsx
git commit -m "feat: integrate onboarding animation flow into DailyReport"
```

---

## Task 7: Frontend — i18n strings

**Files:**
- Modify: `frontend/src/i18n/en.ts`
- Modify: `frontend/src/i18n/zh.ts`

**Step 1: Add onboarding strings to en.ts**

Add under the `onboarding` key:

```typescript
onboarding: {
  // Progress
  step: "Step {{current}} of {{total}}",

  // Step 1
  whoAreYou: "Who are you?",
  whoAreYouDesc: "This helps us find opportunities that fit your situation.",
  situation: {
    solo_dev: "Solo Developer",
    solo_dev_desc: "Looking for side project opportunities",
    founder: "Founder",
    founder_desc: "Exploring product directions full-time",
    employed: "Employed Developer",
    employed_desc: "Looking for side income opportunities",
    student: "Student",
    student_desc: "Exploring the tech opportunity space",
    curious: "Just Curious",
    curious_desc: "Exploring out of curiosity",
  },

  // Step 2
  yourGoal: "What's your goal?",
  yourGoalDesc: "We'll prioritize opportunities that match your ambition.",
  goal: {
    build_fast: "Build Fast",
    build_fast_desc: "Ship a weekend project, validate quickly",
    think_big: "Think Big",
    think_big_desc: "Build a real business with growth potential",
    explore: "Just Explore",
    explore_desc: "See what's out there, no commitment",
  },

  // Step 3
  yourInterests: "What directions interest you?",
  yourInterestsDesc: "Pick as many as you like. We'll scan for these.",
  interests: {
    devtools: "Developer Tools",
    productivity: "Productivity",
    ai_app: "AI Apps",
    saas: "SaaS",
    browser_extension: "Browser Extensions",
    api_service: "API Services",
    automation: "Automation",
    data_tool: "Data Tools",
    mobile_app: "Mobile Apps",
    cli_tool: "CLI Tools",
    design_tool: "Design Tools",
    fintech: "Fintech",
    edtech: "EdTech",
    health_wellness: "Health & Wellness",
    social_community: "Social & Community",
  },

  // Navigation
  next: "Next",
  back: "Back",
  startAnalysis: "Start Analysis",
  skip: "Skip",

  // Analysis animation
  analysis: {
    collecting: "Collecting",
    filtering: "Filtering",
    clustering: "Clustering",
    matching: "Matching",
    complete: "Complete",
    scanningCommunities: "Scanning developer communities...",
    postsDiscovered: "{{count}} posts discovered",
    filteringSignals: "Filtering for opportunity signals...",
    filteringStats: "{{passed}} of {{total}} posts passed AI screening",
    groupingOpportunities: "Grouping related opportunities...",
    clusterStats: "{{posts}} posts → {{clusters}} clusters identified",
    matchingProfile: "Matching opportunities to your profile...",
    matchingStats: "{{scored}} scored · {{matched}} high-relevance matches",
    scanComplete: "Your first radar scan is complete",
    scanStats: "Scanned {{total}} posts · {{filtered}} filtered · {{clusters}} clusters · {{matched}} match your profile",
    moreWaiting: "...and {{count}} more opportunities waiting",
    viewFullReport: "View Full Report",
    dailyScansAuto: "Your daily scans run automatically at 8:00 AM",
  },
},
```

**Step 2: Add corresponding zh.ts translations**

Same structure with Chinese translations:

```typescript
onboarding: {
  step: "第 {{current}} 步，共 {{total}} 步",
  whoAreYou: "你是谁？",
  whoAreYouDesc: "帮助我们找到适合你情况的机会。",
  situation: {
    solo_dev: "独立开发者",
    solo_dev_desc: "寻找副业项目机会",
    founder: "创业者",
    founder_desc: "全职探索产品方向",
    employed: "在职开发者",
    employed_desc: "寻找额外收入机会",
    student: "学生",
    student_desc: "探索技术机会领域",
    curious: "随便看看",
    curious_desc: "出于好奇探索一下",
  },
  yourGoal: "你的目标是什么？",
  yourGoalDesc: "我们会优先推荐符合你目标的机会。",
  goal: {
    build_fast: "快速上手",
    build_fast_desc: "做个周末项目，快速验证",
    think_big: "做大做强",
    think_big_desc: "打造有增长潜力的正经生意",
    explore: "先看看",
    explore_desc: "看看有什么机会，不急着动手",
  },
  yourInterests: "你对哪些方向感兴趣？",
  yourInterestsDesc: "随便选，我们会帮你扫描这些方向。",
  interests: {
    devtools: "开发者工具",
    productivity: "效率工具",
    ai_app: "AI 应用",
    saas: "SaaS 产品",
    browser_extension: "浏览器插件",
    api_service: "API 服务",
    automation: "自动化工具",
    data_tool: "数据工具",
    mobile_app: "移动应用",
    cli_tool: "命令行工具",
    design_tool: "设计工具",
    fintech: "金融科技",
    edtech: "教育科技",
    health_wellness: "健康与养生",
    social_community: "社交与社区",
  },
  next: "下一步",
  back: "返回",
  startAnalysis: "开始分析",
  skip: "跳过",
  analysis: {
    collecting: "采集数据",
    filtering: "AI 过滤",
    clustering: "聚类分析",
    matching: "个性化匹配",
    complete: "完成",
    scanningCommunities: "正在扫描开发者社区...",
    postsDiscovered: "已发现 {{count}} 条帖子",
    filteringSignals: "正在过滤机会信号...",
    filteringStats: "{{total}} 条中 {{passed}} 条通过 AI 筛选",
    groupingOpportunities: "正在归类相关机会...",
    clusterStats: "{{posts}} 条帖子 → {{clusters}} 个机会集群",
    matchingProfile: "正在将机会与你的画像匹配...",
    matchingStats: "{{scored}} 个已评分 · {{matched}} 个高相关匹配",
    scanComplete: "你的第一次雷达扫描完成了",
    scanStats: "扫描 {{total}} 条帖子 · 过滤 {{filtered}} 条 · {{clusters}} 个集群 · {{matched}} 个匹配你",
    moreWaiting: "...还有 {{count}} 个机会等你发现",
    viewFullReport: "查看完整报告",
    dailyScansAuto: "每日扫描将在早上 8:00 自动运行",
  },
},
```

**Step 3: Verify build**

Run: `cd frontend && npm run build`

Expected: Build succeeds.

**Step 4: Commit**

```bash
git add frontend/src/i18n/en.ts frontend/src/i18n/zh.ts
git commit -m "feat: add onboarding redesign i18n strings (en + zh)"
```

---

## Task 8: Integration test — Full flow smoke test

**Step 1: Manual verification checklist**

1. Register a new account
2. Verify Step 1 (Who) renders full-screen with 5 options
3. Select "Solo Developer" → verify "Next" button enables
4. Step 2 (Goal) renders with 3 options
5. Select "Build Fast" → "Next"
6. Step 3 (Interests) renders with 15 chips
7. Select 3 interests → "Start Analysis"
8. Verify analysis animation starts with State 0 (Collecting, indigo radar)
9. Verify stages progress through 1→2→3→4 with color shift
10. Verify State 5 hook page shows top 3 cards + CTA
11. Click "View Full Report" → verify navigation to daily report
12. Refresh page → verify onboarding does NOT show again

**Step 2: Commit any fixes**

```bash
git commit -m "fix: onboarding integration fixes"
```

---

## Implementation Order

```
Task 1 (backend endpoint) → Task 2 (backend tests) → Task 4 (API types) → Task 7 (i18n)
                                                                             ↓
                                                    Task 3 (wizard) → Task 5 (animation) → Task 6 (integration) → Task 8 (smoke test)
```

Tasks 1-2 (backend) and Tasks 3-4 (frontend types) can run in parallel.
Task 5 (animation) is the critical path — it's the most complex component.
Task 7 (i18n) should be done before Task 3 since the wizard uses i18n keys.
