# Personalization Page Redesign - Full Design Document

**Date**: 2026-03-02
**Status**: Draft → Pending Approval

## Overview

Redesign the Settings > Personalization page from a static bullet-list into a rich, intelligent memory management experience. The new design draws from best practices across ChatGPT Memory (priority visualization), Claude (editable narrative), Gemini (temporal metadata), Replika (categorized facts), and Elys (recommendation impact feedback).

### Core Design Principle

> Every memory should answer: "How does this make my recommendations better?"

## Current vs New: Architecture

```
CURRENT:
  ┌─ Memory (flat bullet list, colored dots) ─┐
  │  • fact 1                                  │
  │  • fact 2                                  │
  │  • ...                                     │
  ├─ Preference Config ────────────────────────┤
  │  [textarea: your description]              │
  │  [button: save]                            │
  ├─ Learning Status ──────────────────────────┤
  │  [progress bar: 0%]                        │
  └────────────────────────────────────────────┘

NEW:
  ┌─ System Understanding (narrative card) ────┐
  │  AI-generated prose about you with         │
  │  highlights + anti-highlights              │
  │  [edit] [meta: 10 facts, 3h ago, v1]      │
  │  [──── understanding depth: 50% ────]      │
  ├─ Memory Management (categorized facts) ────┤
  │  ● Interest Areas (4)                      │
  │    │ fact + source + evidence + confidence  │
  │  ● Preference Traits (3)                   │
  │  ● Skills & Background (2)                 │
  │  ● Exclusions (1)                          │
  │  [input: add new memory]                   │
  ├─ Personalization Impact ───────────────────┤
  │  因为「fact A」+「fact B」                   │
  │  → 「Opportunity X」匹配度提升到 89%        │
  ├─ Self Description ─────────────────────────┤
  │  [textarea] [save]                         │
  └────────────────────────────────────────────┘
```

## Design Sections

### Section 1: System Understanding Card

**What**: A narrative summary written from the system's perspective, synthesized from all active facts.

**Example**:
> 你是一位**全栈独立开发者**，主要技术栈是 React + Python。你正在寻找适合一个人做的 **Side Project 机会**，偏好 **B2B SaaS** 方向...你对 **AI 辅助编程**和**浏览器插件**方向持开放态度，但~~对纯移动端 App 不感兴趣~~。

**Features**:
- Key interests highlighted in gold
- Anti-patterns shown with strikethrough
- Meta info: "基于 X 条记忆合成 · Y 小时前更新 · vN"
- "编辑" button opens inline editing of the summary text
- Inline understanding depth meter (progress bar with glow cursor)

**Backend requirement**: New endpoint to generate/retrieve the narrative summary.

### Section 2: Memory Management

**What**: Facts organized by semantic category, each with rich metadata.

**Categories** (4 groups):
1. **兴趣领域** (Interest Areas) - amber dot
2. **偏好特征** (Preference Traits) - blue dot
3. **技能背景** (Skills & Background) - green dot
4. **排除项** (Exclusions) - red dot

**Per-fact display**:
- Left: Priority color bar (high=solid amber, medium=semi-transparent, low=gray)
- Content: Fact text + source tag + "N次印证 · X天前"
- Right (default): Confidence dots (5-dot system like star rating)
- Right (hover): Delete button (✕)

**Priority calculation** (for color bar):
- High: confidence_score >= 3.0
- Medium: confidence_score >= 1.0
- Low: confidence_score < 1.0

**Confidence dots mapping**:
- 5 dots: evidence_count >= 5 and no contradictions
- 4 dots: evidence_count >= 3
- 3 dots: evidence_count >= 2
- 2 dots: evidence_count >= 1
- 1 dot: new fact with no reinforcement

**Source tags**:
- "从反馈学习" (learned) - amber background
- "初始设置" (onboarding) - green background
- "你说的" (stated) - blue background

**Add memory**: Input box at bottom → POST /facts with source="stated"

**Backend requirement**: `category` field on UserFact, `confidence_score` in API response.

### Section 3: Personalization Impact

**What**: Shows exactly how your memories influenced recent recommendations. Answers "what do these memories actually do?"

**Format**: List of cause→effect cards:
```
↑ 因为「偏好 B2B SaaS」+「一人可完成 MVP」
  上次报告中「AI 驱动的客户反馈分析工具」被提升到推荐列表前列

↑ 因为「关注 AI 辅助编程」+「跨平台热度」
  「开源代码审查 AI 助手」匹配度从 72% 提升到 89%

↓ 因为「不感兴趣移动端 App」
  「跨平台移动端健身追踪 App」被从推荐列表中降低优先级
```

**Memory refs are clickable** → scrolls to the referenced fact in section 2.

**Empty state**: When no reports exist yet, show "完成首次分析后，你将看到个性化如何影响推荐结果"

**Backend requirement**: Stage 3 analyzer needs to return structured `matched_facts` alongside `preference_match_reason`.

### Section 4: Self Description

**What**: Simplified textarea for user's self-description (unchanged functionality, improved visual).

**Changes from current**:
- Cleaner visual hierarchy (section title + hint + textarea + save)
- Hint text: "用你自己的话描述你的背景、技能和感兴趣的方向。这会直接影响机会推荐的匹配度。"
- Footer note: "修改后系统会重新分析你的偏好"

## Backend Changes

### 1. UserFact Model: Add `category` field

```python
# New field
category: Mapped[str | None] = mapped_column(String(32), nullable=True)
# Values: "interest", "preference", "skill", "exclusion"
```

- Migration: Add column with nullable default
- Backfill: Run LLM categorization on existing facts (one-time script)
- Going forward: LLM extracts category during `fact_extractor.extract_from_feedback()`

### 2. Facts API: Enhanced response + new endpoints

**Enhanced `GET /facts` response** - add computed fields:
```json
{
  "id": "...",
  "fact": "对 B2B SaaS 产品有强烈兴趣",
  "source": "learned",
  "category": "interest",
  "evidence_count": 5,
  "contradict_count": 0,
  "last_reinforced_at": "2026-03-01T10:00:00Z",
  "confidence_score": 4.5,
  "priority": "high",
  "is_active": true
}
```

**New `PATCH /facts/{id}`** - edit a fact's text or category:
```json
{ "fact": "updated text", "category": "preference" }
```

### 3. New Endpoint: Narrative Summary

**`GET /preferences/summary`** - returns the AI-generated narrative:
```json
{
  "summary": "你是一位全栈独立开发者...",
  "generated_at": "2026-03-02T10:00:00Z",
  "fact_count": 10,
  "version": 1
}
```

**`PUT /preferences/summary`** - user edits the summary:
```json
{ "summary": "edited text..." }
```

**Generation logic**:
- Triggered when: new fact added, fact deleted, fact consolidated, or manually requested
- Uses LLM to synthesize all active facts into a coherent paragraph
- Stores result in `UserPreferenceProfile.narrative_summary` (new field)
- Caches result; only regenerates if facts changed since last generation

### 4. New Endpoint: Personalization Impact

**`GET /preferences/impact`** - returns recent examples of how preferences affected recommendations:
```json
{
  "impacts": [
    {
      "type": "boost",
      "opportunity_title": "AI 驱动的客户反馈分析工具",
      "matched_facts": ["偏好 B2B SaaS", "一人可完成 MVP"],
      "matched_fact_ids": ["uuid1", "uuid2"],
      "score_change": "+17%",
      "report_date": "2026-03-01"
    },
    {
      "type": "suppress",
      "opportunity_title": "跨平台移动端健身追踪 App",
      "matched_facts": ["不感兴趣移动端 App"],
      "matched_fact_ids": ["uuid3"],
      "score_change": "-25%",
      "report_date": "2026-03-01"
    }
  ]
}
```

### 5. Stage 3 Analyzer: Return structured fact matches

Current: `preference_match_reason` is free-text
New: Additionally return `matched_fact_ids` array

Update the LLM prompt to include fact IDs in the input:
```
User preference facts:
[F1] B2B SaaS 产品有强烈兴趣 (5 evidence, recent)
[F2] AI 辅助编程和自动化 (4 evidence, recent)
...
```

LLM returns:
```json
{
  "preference_match_score": 8.5,
  "preference_match_reason": "...",
  "matched_fact_ids": ["F1", "F2"]
}
```

Store `matched_fact_ids` in the Opportunity model (new JSONB field).

### 6. Opportunity Model: Add `matched_fact_ids`

```python
matched_fact_ids: Mapped[list | None] = mapped_column(JSONB, nullable=True)
```

### 7. Fact Extractor: Add category extraction

Update the extraction prompt to also return a category:
```json
{
  "fact": "对 B2B SaaS 产品有强烈兴趣",
  "category": "interest"
}
```

Categories: "interest" | "preference" | "skill" | "exclusion"

### 8. UserPreferenceProfile Model: Add `narrative_summary`

```python
narrative_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
narrative_generated_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)
```

## Frontend Changes

### Settings.tsx: Rewrite PersonalizationTab

Replace the current flat layout with 4 sections:

1. **UnderstandingCard** component - narrative display + depth meter
2. **MemoryManager** component - categorized facts + add input
3. **PersonalizationImpact** component - cause→effect cards
4. **SelfDescription** component - simplified textarea

### New API calls needed:
- `GET /preferences/summary` → for understanding card
- `PUT /preferences/summary` → for editing the summary
- `GET /preferences/impact` → for impact section
- `PATCH /facts/{id}` → for editing individual facts
- Enhanced `GET /facts` → now returns `confidence_score`, `priority`, `category`

### i18n additions:
- `settings.understanding.title`: "系统对你的理解" / "System Understanding"
- `settings.understanding.edit`: "编辑" / "Edit"
- `settings.understanding.depth`: "理解深度" / "Understanding Depth"
- `settings.understanding.depthHint`: "再提供 {{count}} 条反馈..." / "Provide {{count}} more..."
- `settings.memory.title`: "记忆" / "Memory"
- `settings.memory.addPlaceholder`: "告诉系统关于你的新偏好..." / "Tell the system about..."
- `settings.memory.addButton`: "添加记忆" / "Add Memory"
- `settings.memory.categories.interest`: "兴趣领域" / "Interest Areas"
- `settings.memory.categories.preference`: "偏好特征" / "Preference Traits"
- `settings.memory.categories.skill`: "技能背景" / "Skills & Background"
- `settings.memory.categories.exclusion`: "排除项" / "Exclusions"
- `settings.memory.sourceLabels.learned`: "从反馈学习" / "Learned"
- `settings.memory.sourceLabels.stated`: "你说的" / "You said"
- `settings.memory.sourceLabels.onboarding`: "初始设置" / "Setup"
- `settings.memory.evidenceCount`: "{{count}} 次印证" / "{{count}} evidence"
- `settings.impact.title`: "个性化如何影响你的推荐" / "How personalization affects..."
- `settings.impact.because`: "因为" / "Because"
- `settings.impact.boost`: "被提升" / "Boosted"
- `settings.impact.suppress`: "被降低" / "Suppressed"
- `settings.impact.empty`: "完成首次分析后..." / "After your first analysis..."
- `settings.description.title`: "自我描述" / "Self Description"
- `settings.description.hint`: "用你自己的话描述..." / "Describe yourself..."
- `settings.description.saveNote`: "修改后系统会重新分析你的偏好" / "System will re-analyze..."

## Migration Plan

1. **Database migration**: Add `category` to user_facts, `matched_fact_ids` to opportunities, `narrative_summary` + `narrative_generated_at` to user_preference_profiles
2. **Backfill script**: Categorize existing facts using LLM (one-time)
3. **Backend API changes**: New endpoints + enhanced existing
4. **LLM prompt updates**: Fact extractor adds category, Stage 3 returns matched_fact_ids
5. **Frontend rewrite**: PersonalizationTab → 4 new components
6. **i18n**: Add all new translation keys

## Visual Reference

See mockup at: `docs/plans/personalization-v2-mockup.html`
