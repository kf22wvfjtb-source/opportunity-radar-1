# Onboarding Redesign

## Overview

Post-registration onboarding flow that solves the cold-start personalization problem and delivers the user's first AI-generated report in a single, immersive experience.

## Problem

New users have 0 UserFacts. Stage 3 deep analysis scores all opportunities at neutral 5.0, making the first report feel generic and unhelpful. We need to collect enough signal at registration to produce a meaningfully personalized first report.

## Flow

```
Registration → Step 1 (Who) → Step 2 (Goal) → Step 3 (Interests) → Analysis Animation (5 states) → Product
```

## Steps 1-3: Onboarding Questions

Full-screen, step-by-step, monochrome (black/white/gray). One question per screen.

### Step 1 — "Who are you?"

Single-select. Maps to UserFact with `source="onboarding"`.

| Key | Label | UserFact |
|-----|-------|----------|
| `solo_dev` | Solo developer looking for side projects | "User is a solo developer looking for side project opportunities" |
| `founder` | Full-time founder exploring directions | "User is a full-time founder exploring product directions" |
| `employed` | Employed, looking for side income | "User is employed and looking for side income opportunities" |
| `student` | Student exploring the space | "User is a student exploring the tech opportunity space" |
| `curious` | Just curious, exploring | "User is exploring the space out of curiosity" |

### Step 2 — "What's your goal?"

Single-select.

| Key | Label | UserFact |
|-----|-------|----------|
| `build_fast` | Build something fast — ship a weekend project | "User wants to quickly build and ship small projects" |
| `think_big` | Think big — build a real business | "User wants to build a sustainable business with growth potential" |
| `explore` | Explore — see what's out there | "User is in exploration mode, open to discovering opportunities" |

### Step 3 — "What directions interest you?"

Multi-select (pick any). Each selected item becomes a UserFact.

| Key | Label |
|-----|-------|
| `devtools` | Developer tools |
| `productivity` | Productivity tools |
| `ai_app` | AI applications |
| `saas` | SaaS products |
| `browser_extension` | Browser extensions |
| `api_service` | API services |
| `automation` | Automation tools |
| `data_tool` | Data tools |
| `mobile_app` | Mobile apps |
| `cli_tool` | CLI tools |
| `design_tool` | Design tools |
| `fintech` | Fintech |
| `edtech` | Education tech |
| `health_wellness` | Health & wellness |
| `social_community` | Social & community |

Selected interests are combined into a single UserFact: "User is interested in {comma-joined labels}".

## Steps 4: Analysis Animation

After Step 3, the pipeline auto-triggers. The user sees a full-screen immersive animation showing the AI working in real-time. 5 states, driven by SSE progress events from `/analyze/stream`.

### Design System (shared across all 5 states)

- **Background**: #0a0a0a
- **Apple Intelligence border**: Subtle flowing rainbow gradient (~3px, 12% opacity) along screen edges
- **Progress bar**: Top center, horizontal row of 5 labels with dots/checkmarks
- **Status bar**: Bottom, left = action text, right = stats, both #a3a3a3
- **Font**: Inter
- **Mood**: Dark, cinematic, sci-fi, clean

### Color Story: Cold → Warm Arc

The animation tells an emotional story through color:

| Phase | Color | Emotion |
|-------|-------|---------|
| States 1-2 | Cool indigo (#818cf8) | Analytical, precise, machine-like |
| State 3 | Indigo → amber transition | Opportunity being born |
| States 4-5 | Warm amber (#f59e0b) | Discovery, excitement, "found gold" |

### State 1 — "Collecting" (cool)

**Visual**: Radar screen with concentric circle grid (#1e293b). A rotating indigo sweep line discovers data points. Each dot carries a platform badge + post title micro-label.

**Status**: "Scanning developer communities..." | "247 posts discovered"

**SSE mapping**: `stage: "collecting"` events

### State 2 — "Filtering" (cool)

**Visual**: Wireframe funnel. Dense particles enter from top. An indigo filter beam sweeps downward — relevant particles glow and pass through, irrelevant dissolve into mist.

**Status**: "Filtering for opportunity signals..." | "52 of 247 posts passed AI screening"

**SSE mapping**: `stage: "stage1_filter"` events

### State 3 — "Clustering" (transitional)

**Visual**: Particles actively merging into 4-5 tight nebula-like clusters via gravity. Cluster halos are indigo with amber hints bleeding through at edges. Labels: "AI DevTools", "API Services", etc.

**Status**: "Grouping related opportunities..." | "52 posts → 8 clusters"

**SSE mapping**: `stage: "stage2_cluster"` events

### State 4 — "Matching" (warm)

**Visual**: Left-to-right flow. User Profile card (amber border glow) → golden connection lines → scored opportunity cards. High-match cards glow amber with large scores (9.2). Low-match cards fade out. Floating labels explain matches.

**Status**: "Matching opportunities to your profile..." | "12 scored · 4 high-relevance matches"

**SSE mapping**: `stage: "stage3_analysis"` events

### State 5 — "Complete" (warm)

**Visual**: Hook page. Headline "Your first radar scan is complete" + stats summary. Top 3 opportunity cards with amber score badges, partially revealed (bottom fades to dark). "...and 5 more opportunities waiting". Amber CTA button "View Full Report →". Golden stardust settling.

**Status**: Below CTA: "Your daily scans run automatically at 8:00 AM"

**SSE mapping**: `stage: "complete"` event. CTA navigates to `/today` (daily briefing page).

## Post-Completion Behavior

1. Clicking "View Full Report →" navigates to the daily briefing page (`/today`)
2. Onboarding status is marked complete (user has facts)
3. Subsequent visits skip onboarding entirely

## Backend Changes

### Updated onboarding options

- Add `student` to SITUATION_MAP
- Expand INTEREST_MAP to 15 options (add cli_tool, design_tool, fintech, edtech, health_wellness, social_community)
- Add `build_fast`, `think_big`, `explore` goal options → create corresponding UserFacts

### Auto-trigger pipeline

- After `POST /onboarding/complete`, the frontend calls `/analyze/stream` to start the pipeline
- No changes needed to the pipeline itself — it reads the newly created UserFacts naturally

## Stitch Reference

Project ID: `17730169706599345865`

| State | Screen ID |
|-------|-----------|
| 1 Collecting | `6f06b10d53ef49bd8e0305aa6bec874a` |
| 2 Filtering | `ddc12ec411464ea4b9597a6dac7c4d6b` |
| 3 Clustering | `1c17f02e05804c058e0e1d17ae47ac33` |
| 4 Matching | `36a86da5a42f41188d3e88a746471e06` |
| 5 Complete | `6d7cd894daac4aa2862f8e2a603985cc` |
