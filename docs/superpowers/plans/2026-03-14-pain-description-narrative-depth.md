# Pain Description Narrative Depth Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `pain_description` output vivid and scenario-based instead of report-like, by updating prompt instructions and adding bilingual few-shot style guides.

**Architecture:** Add `_PAIN_STYLE_GUIDE` and `_PAIN_DESCRIPTION_INSTRUCTION` bilingual dicts to both Stage 3 modules. Replace hardcoded `pain_description` lines in prompt templates with language-interpolated placeholders. Append style guide to system prompts.

**Tech Stack:** Python, prompt engineering (no new dependencies)

**Spec:** `docs/superpowers/specs/2026-03-14-pain-description-narrative-depth-design.md`

---

## Chunk 1: Production path (stage3_synthesis.py)

### Task 1: Add bilingual pain dicts to stage3_synthesis.py

**Files:**
- Modify: `backend/src/app/analyzers/stage3_synthesis.py:34-52` (after `_LANG_INSTRUCTIONS`)
- Modify: `backend/src/app/analyzers/stage3_synthesis.py:91-99` (`_SYSTEM_LANG_SUFFIX` and `_get_system_prompt`)
- Modify: `backend/src/app/analyzers/stage3_synthesis.py:189` (`pain_description` line in `SYNTHESIS_PROMPT`)
- Modify: `backend/src/app/analyzers/stage3_synthesis.py:462-474` (`synthesize()` prompt formatting)

- [ ] **Step 1: Add `_PAIN_STYLE_GUIDE` dict after `_PREFERENCE_MATCH_TEMPLATE` (around line 68)**

```python
_PAIN_STYLE_GUIDE = {
    "zh": (
        "\n\nPAIN DESCRIPTION STYLE GUIDE (pain_description 写作指南):\n\n"
        "BAD — 太笼统，像咨询报告:\n"
        '"开发者在多项目间的依赖管理上面临重大挑战。版本冲突导致大量时间损耗和挫败感。'
        '用户反映经常花费数小时调试兼容性问题，严重影响生产力。"\n\n'
        "GOOD — 有画面感，像在讲一个真实的故事:\n"
        '"一个开发者周五下午更新了 monorepo 里的一个包——他确信这只是个小补丁。'
        '十五分钟后，三个服务的 CI 全红了。接下来两个小时，他都在拆解那些昨天还好好的包之间突然冒出来的版本冲突。'
        'HN 上有人说自己直接回滚了一整周的代码，因为根本找不到是哪个间接依赖炸的。'
        '这不是偶发的极端案例——多个帖子都描述了同样的「周五依赖地狱」模式。"'
    ),
    "en": (
        "\n\nPAIN DESCRIPTION STYLE GUIDE:\n\n"
        "BAD (too generic, report-like):\n"
        '"Many developers struggle with dependency management across multiple projects. '
        "This causes significant time loss and frustration when versions conflict. "
        'Users report spending hours debugging compatibility issues, leading to reduced productivity."\n\n'
        "GOOD (vivid, scenario-based, feels real):\n"
        '"A developer updates one package in their monorepo on a Friday afternoon — confident '
        "it's a minor patch. Fifteen minutes later, CI is red across three services. They spend "
        "the next two hours untangling version conflicts between packages that worked fine yesterday. "
        "One user on HN described reverting the entire week's work because they couldn't figure out "
        "which transitive dependency broke. This isn't a rare edge case: multiple posts describe the "
        "same 'dependency hell Friday' pattern.\""
    ),
}
```

- [ ] **Step 2: Add `_PAIN_DESCRIPTION_INSTRUCTION` dict right after `_PAIN_STYLE_GUIDE`**

```python
_PAIN_DESCRIPTION_INSTRUCTION = {
    "zh": (
        '"pain_description": "3-5 句话（不超过 150 字），描绘一个让读者感同身受的真实场景。'
        '从帖子中选一个具体的人、一个具体的时刻：他遇到了什么、试了什么、为什么失败了、心里什么感受。'
        '像跟朋友聊天一样写，不要写成分析报告。不要用项目符号。'
        'BANNED words: 闭环, 断裂, 维度, 赋能, 协同, 链路, 矩阵, 割裂, 生态, 抓手, 壁垒, 颗粒度.",'
    ),
    "en": (
        '"pain_description": "In 3-5 sentences (MAX 80 words), paint one vivid scene that makes '
        "the reader FEEL the pain. Pick ONE concrete moment from the posts: a real person hitting "
        "this wall. What did they try? Why did it fail? How did it feel? Write like you're telling "
        "a friend, not writing a report. Ground it in the source posts. NO bullet points, "
        """NO jargon like 'channel-aware workflows' or 'causes inefficiency'.","""
    ),
}
```

- [ ] **Step 3: Update `_get_system_prompt()` to accept and append style guide**

Replace:
```python
def _get_system_prompt(language: str) -> str:
    return _SYNTHESIS_SYSTEM_BASE + _SYSTEM_LANG_SUFFIX.get(language, "")
```

With:
```python
def _get_system_prompt(language: str) -> str:
    return (
        _SYNTHESIS_SYSTEM_BASE
        + _SYSTEM_LANG_SUFFIX.get(language, "")
        + _PAIN_STYLE_GUIDE.get(language, _PAIN_STYLE_GUIDE["en"])
    )
```

- [ ] **Step 4: Replace hardcoded `pain_description` line in `SYNTHESIS_PROMPT`**

Replace line 189:
```
  "pain_description": "Describe the pain point in plain, conversational language. 2-3 sentences, each ≤30 characters. Imagine explaining to a non-technical friend. BANNED words: 闭环, 断裂, 维度, 赋能, 协同, 链路, 矩阵, 割裂, 生态, 抓手, 壁垒, 颗粒度.",
```

With placeholder:
```
  {pain_description_instruction}
```

- [ ] **Step 5: Interpolate pain instruction in `synthesize()` method**

In the `prompt = SYNTHESIS_PROMPT.format(...)` call (around line 462), add the new parameter:

```python
pain_description_instruction=_PAIN_DESCRIPTION_INSTRUCTION.get(
    language, _PAIN_DESCRIPTION_INSTRUCTION["en"]
),
```

- [ ] **Step 6: Run existing tests to verify nothing breaks**

Run: `cd backend && python -m pytest tests/analyzers/ -v -k "stage3 or synthesis" --no-header`
Expected: All existing tests PASS

- [ ] **Step 7: Commit**

```bash
git add backend/src/app/analyzers/stage3_synthesis.py
git commit -m "feat(prompt): add narrative-style pain_description with bilingual few-shot guide

Replace report-like pain_description instruction with scene-based narrative
requirement. Add BAD/GOOD style guide examples to system prompt. Preserve
existing BANNED words list. Both zh and en versions follow _PREFERENCE_MATCH_TEMPLATE pattern."
```

---

## Chunk 2: Legacy fallback (stage3_deep_analysis.py)

### Task 2: Add bilingual pain dicts to stage3_deep_analysis.py

**Files:**
- Modify: `backend/src/app/analyzers/stage3_deep_analysis.py:14-43` (constants area)
- Modify: `backend/src/app/analyzers/stage3_deep_analysis.py:84` (`pain_description` line in `STAGE3_PROMPT`)
- Modify: `backend/src/app/analyzers/stage3_deep_analysis.py:194-219` (`analyze_cluster()` prompt/system_prompt building)

- [ ] **Step 1: Add `_PAIN_STYLE_GUIDE` and `_PAIN_DESCRIPTION_INSTRUCTION` after `_PREFERENCE_MATCH_TEMPLATE` (around line 31)**

Use the same dict values as Task 1 Steps 1-2. Copy them (don't import — these two files are independent modules).

- [ ] **Step 2: Replace hardcoded `pain_description` line in `STAGE3_PROMPT`**

Replace line 84:
```
  "pain_description": "Detailed 3-5 sentence description of the pain point. Don't just summarize - explain the full context of WHY this is painful and WHAT impact it has on users' work.",
```

With placeholder:
```
  {pain_description_instruction}
```

- [ ] **Step 3: Interpolate pain instruction in `analyze_cluster()`**

In the `prompt = STAGE3_PROMPT.format(...)` call (around line 194), add:

```python
pain_description_instruction=_PAIN_DESCRIPTION_INSTRUCTION.get(
    language, _PAIN_DESCRIPTION_INSTRUCTION["en"]
),
```

- [ ] **Step 4: Append style guide to system prompt in `analyze_cluster()`**

After line 219 (`system_prompt += _lang_instruction(language)`), add:

```python
system_prompt += _PAIN_STYLE_GUIDE.get(language, _PAIN_STYLE_GUIDE["en"])
```

Note: this should be outside the `if language and language != "en":` block so English also gets the style guide.

- [ ] **Step 5: Run existing tests**

Run: `cd backend && python -m pytest tests/analyzers/ -v -k "stage3 or deep" --no-header`
Expected: All existing tests PASS

- [ ] **Step 6: Commit**

```bash
git add backend/src/app/analyzers/stage3_deep_analysis.py
git commit -m "feat(prompt): add narrative pain_description to legacy stage3 fallback

Mirror the same bilingual few-shot style guide and scene-based instruction
added to stage3_synthesis.py."
```

---

## Chunk 3: Cleanup

### Task 3: Remove test script

**Files:**
- Delete: `backend/scripts/compare_pain_description.py`

- [ ] **Step 1: Delete the comparison script**

```bash
rm backend/scripts/compare_pain_description.py
```

- [ ] **Step 2: Commit**

```bash
git commit -m "chore: remove pain_description A/B comparison script"
```
