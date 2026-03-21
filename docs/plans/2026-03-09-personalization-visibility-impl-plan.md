# Personalization Visibility Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Make implicit learning visible to users — fact-referencing match reasons on opportunity cards + source labels on learned facts in settings.

**Architecture:** Two independent changes: (1) Backend prompt modification in Stage 3 deep analysis + synthesis to require 「」-quoted fact references in preference_match_reason; (2) Frontend ProfileCard.tsx adds "AI learned" badge next to learned facts + i18n keys.

**Tech Stack:** Python (FastAPI, LLM prompts), React + TypeScript + Tailwind CSS, i18next

---

### Task 1: Update Stage 3 Deep Analysis prompt for fact-referencing match reason

**Files:**
- Modify: `backend/src/app/analyzers/stage3_deep_analysis.py:111` — preference_match_reason instruction
- Test: `backend/tests/analyzers/test_stage3.py` — verify prompt contains new instruction

**Step 1: Write the test**

In `backend/tests/analyzers/test_stage3.py`, add:

```python
def test_deep_analysis_prompt_requires_fact_quoting():
    """preference_match_reason prompt must instruct LLM to quote facts with 「」."""
    from app.analyzers.stage3_deep_analysis import DEEP_ANALYSIS_PROMPT
    assert "「" in DEEP_ANALYSIS_PROMPT
    assert "」" in DEEP_ANALYSIS_PROMPT
    assert "preference_match_reason" in DEEP_ANALYSIS_PROMPT
```

**Step 2: Run test to verify it fails**

Run: `cd backend && source .venv/bin/activate && python -m pytest tests/analyzers/test_stage3.py::test_deep_analysis_prompt_requires_fact_quoting -v`
Expected: FAIL — current prompt doesn't contain 「」

**Step 3: Update the prompt**

In `backend/src/app/analyzers/stage3_deep_analysis.py`, replace line 111:

```python
# OLD (line 111):
  "preference_match_reason": "1-2 sentence explanation of which user facts influenced this score and why",

# NEW:
  "preference_match_reason": "Must directly quote matched user facts using 「」brackets. Format: '因为你「<fact text>」，...' Example: '因为你「对开发者工具链感兴趣」且「有 SaaS 创业经验」，这个机会直接契合你的核心方向'. If no facts matched, write '这是一个值得关注的新领域探索'",
```

Also update the SCORING GUIDE section at line 126-128, replace:

```python
# OLD (lines 126-128):
- preference_match_score: How well does this match the user's known preferences?
  Consider ALL listed facts. (10 = perfect match to known preferences, 5 = neutral if no facts available, 0 = directly contradicts preferences)
- matched_fact_ids: The [ID] prefixes from the user preference facts that influenced the preference_match_score. Return only the 8-character IDs (e.g. ["a1b2c3d4", "e5f6g7h8"]). If no facts were relevant, return an empty list.

# NEW:
- preference_match_score: How well does this match the user's known preferences?
  Consider ALL listed facts. (10 = perfect match to known preferences, 5 = neutral if no facts available, 0 = directly contradicts preferences)
- matched_fact_ids: The [ID] prefixes from the user preference facts that influenced the preference_match_score. Return only the 8-character IDs (e.g. ["a1b2c3d4", "e5f6g7h8"]). If no facts were relevant, return an empty list.
- preference_match_reason MUST quote the actual matched fact text inside 「」brackets. Do NOT write generic phrases like "matches your interests".
```

**Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/analyzers/test_stage3.py::test_deep_analysis_prompt_requires_fact_quoting -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/app/analyzers/stage3_deep_analysis.py backend/tests/analyzers/test_stage3.py
git commit -m "feat: require fact quoting in Stage 3 deep analysis preference_match_reason"
```

---

### Task 2: Update Stage 3 Synthesis prompt for fact-referencing match reason

**Files:**
- Modify: `backend/src/app/analyzers/stage3_synthesis.py:208` — preference_match_reason instruction
- Test: `backend/tests/analyzers/test_stage3_synthesis.py` — verify prompt contains new instruction

**Step 1: Write the test**

In `backend/tests/analyzers/test_stage3_synthesis.py`, add:

```python
def test_synthesis_prompt_requires_fact_quoting():
    """preference_match_reason prompt must instruct LLM to quote facts with 「」."""
    from app.analyzers.stage3_synthesis import SYNTHESIS_PROMPT
    assert "「" in SYNTHESIS_PROMPT
    assert "」" in SYNTHESIS_PROMPT
```

**Step 2: Run test to verify it fails**

Run: `cd backend && python -m pytest tests/analyzers/test_stage3_synthesis.py::test_synthesis_prompt_requires_fact_quoting -v`
Expected: FAIL

**Step 3: Update the prompt**

In `backend/src/app/analyzers/stage3_synthesis.py`, replace line 208:

```python
# OLD (line 208):
  "preference_match_reason": "1-2 sentence explanation of which user profile aspects influenced this opportunity's relevance",

# NEW:
  "preference_match_reason": "Must directly quote matched user facts using 「」brackets. Format: '因为你「<fact text>」，...' Example: '因为你「对开发者工具链感兴趣」且「有 SaaS 创业经验」，这个机会直接契合你的核心方向'. If no facts matched, write '这是一个值得关注的新领域探索'",
```

**Step 4: Run test to verify it passes**

Run: `cd backend && python -m pytest tests/analyzers/test_stage3_synthesis.py::test_synthesis_prompt_requires_fact_quoting -v`
Expected: PASS

**Step 5: Commit**

```bash
git add backend/src/app/analyzers/stage3_synthesis.py backend/tests/analyzers/test_stage3_synthesis.py
git commit -m "feat: require fact quoting in Stage 3 synthesis preference_match_reason"
```

---

### Task 3: Add i18n keys for learned fact badge

**Files:**
- Modify: `frontend/src/i18n/en.ts` — add `learnedBadge` and `learnedTooltip` under `settings.profile`
- Modify: `frontend/src/i18n/zh.ts` — add same keys in Chinese

**Step 1: Add English keys**

In `frontend/src/i18n/en.ts`, inside the `settings.profile` object (after the `updatedAgo` line), add:

```typescript
        updatedAgo: "Updated {{time}} ago",
        learnedBadge: "AI learned",
        learnedTooltip: "Learned from your browsing behavior",
```

**Step 2: Add Chinese keys**

In `frontend/src/i18n/zh.ts`, inside the `settings.profile` object (after the `updatedAgo` line), add:

```typescript
        updatedAgo: "{{time}} 前更新",
        learnedBadge: "AI 学到的",
        learnedTooltip: "系统从你的浏览行为中学习到",
```

**Step 3: Verify build**

Run: `cd frontend && npm run build`
Expected: Build succeeds with no errors

**Step 4: Commit**

```bash
git add frontend/src/i18n/en.ts frontend/src/i18n/zh.ts
git commit -m "feat: add i18n keys for learned fact badge"
```

---

### Task 4: Add "AI learned" badge to ProfileCard memory list

**Files:**
- Modify: `frontend/src/components/settings/ProfileCard.tsx:369-372` — fact list item rendering

**Step 1: Add the badge**

In `frontend/src/components/settings/ProfileCard.tsx`, find the fact rendering block (lines 369-372):

```tsx
// OLD:
                    <div className="flex-1 min-w-0 flex items-center gap-3">
                      <span className="text-muted-foreground shrink-0">•</span>
                      <span className="text-sm text-foreground">{fact.fact}</span>
                    </div>
```

Replace with:

```tsx
// NEW:
                    <div className="flex-1 min-w-0 flex items-center gap-3">
                      <span className="text-muted-foreground shrink-0">•</span>
                      <span className="text-sm text-foreground">{fact.fact}</span>
                      {fact.source === "learned" && (
                        <span
                          className="shrink-0 text-[11px] text-muted-foreground bg-muted rounded-full px-2 py-0.5"
                          title={t("settings.profile.learnedTooltip")}
                        >
                          {t("settings.profile.learnedBadge")}
                        </span>
                      )}
                    </div>
```

**Step 2: Verify build**

Run: `cd frontend && npm run build`
Expected: Build succeeds with no errors

**Step 3: Visual verification**

Run: `cd frontend && npm run dev`
Open Settings > Profile > expand Memory section. If there are any `source: "learned"` facts, they should show the "AI 学到的" badge. Manually added facts should have no badge.

**Step 4: Commit**

```bash
git add frontend/src/components/settings/ProfileCard.tsx
git commit -m "feat: show 'AI learned' badge on learned facts in memory list"
```
