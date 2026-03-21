# Pain Description Narrative Depth Optimization

**Date**: 2026-03-14
**Status**: Pending approval
**Scope**: Prompt-only change, no DB migration or frontend changes

## Problem

Current `pain_description` output reads like a consulting report — abstract, jargon-heavy, and lacking emotional resonance. Example:

> "独立开发者和微型SaaS创始人在产品功能完备、验证了用户留存后，陷入'无人知晓'的真空期：他们缺乏系统化、可复用的方法论和工具..."

Users want to **feel** the pain, not read an analysis of it.

## Code Path Context

The pipeline has two Stage 3 code paths:

- **Production path** (`stage3_synthesis.py`, `DeepSynthesizer`): Used when the 3-step pipeline is configured (evidence → research → synthesis). This is what runs in production.
- **Legacy fallback** (`stage3_deep_analysis.py`, `DeepAnalyzer`): Used when the 3-step pipeline components are not available.

Both files need updating, but `stage3_synthesis.py` is the primary target.

### Current production prompt (stage3_synthesis.py:189)

```
"pain_description": "Describe the pain point in plain, conversational language.
2-3 sentences, each ≤30 characters. Imagine explaining to a non-technical friend.
BANNED words: 闭环, 断裂, 维度, 赋能, 协同, 链路, 矩阵, 割裂, 生态, 抓手, 壁垒, 颗粒度.",
```

This is already partway to the goal (conversational, banned jargon), but the 30-char-per-sentence limit is too tight, forcing the LLM to compress into dense abstract phrases.

### Current legacy prompt (stage3_deep_analysis.py:84)

```
"pain_description": "Detailed 3-5 sentence description of the pain point.
Don't just summarize - explain the full context of WHY this is painful
and WHAT impact it has on users' work.",
```

## Solution

**Approach**: Prompt tuning + bilingual few-shot examples (no DB/frontend changes).

### 1. Replace `pain_description` field instruction (both files)

The instruction is made language-aware via a dict, following the existing `_PREFERENCE_MATCH_TEMPLATE` pattern.

Chinese version:
```
"pain_description": "3-5 句话（不超过 150 字），描绘一个让读者感同身受的真实场景。
从帖子中选一个具体的人、一个具体的时刻：他遇到了什么、试了什么、为什么失败了、心里什么感受。
像跟朋友聊天一样写，不要写成分析报告。不要用项目符号。
BANNED words: 闭环, 断裂, 维度, 赋能, 协同, 链路, 矩阵, 割裂, 生态, 抓手, 壁垒, 颗粒度, 面临挑战, 导致效率低下.",
```

English version:
```
"pain_description": "In 3-5 sentences (MAX 80 words), paint one vivid scene that makes
the reader FEEL the pain. Pick ONE concrete moment from the posts: a real person hitting
this wall. What did they try? Why did it fail? How did it feel? Write like you're telling
a friend, not writing a report. Ground it in the source posts. NO bullet points,
NO jargon like 'channel-aware workflows' or 'causes inefficiency'.",
```

### 2. Add pain description style guide to system prompt (both files)

A bilingual `_PAIN_STYLE_GUIDE` dict with BAD/GOOD contrast examples, appended to the system prompt.

Chinese version:
```
PAIN DESCRIPTION STYLE GUIDE (pain_description 写作指南):

BAD — 太笼统，像咨询报告:
"开发者在多项目间的依赖管理上面临重大挑战。版本冲突导致大量时间损耗和挫败感。用户反映经常花费数小时调试兼容性问题，严重影响生产力。"

GOOD — 有画面感，像在讲一个真实的故事:
"一个开发者周五下午更新了 monorepo 里的一个包——他确信这只是个小补丁。十五分钟后，三个服务的 CI 全红了。接下来两个小时，他都在拆解那些昨天还好好的包之间突然冒出来的版本冲突。HN 上有人说自己直接回滚了一整周的代码，因为根本找不到是哪个间接依赖炸的。这不是偶发的极端案例——多个帖子都描述了同样的'周五依赖地狱'模式。"
```

English version:
```
PAIN DESCRIPTION STYLE GUIDE:

BAD (too generic, report-like):
"Many developers struggle with dependency management across multiple projects. This causes significant time loss and frustration when versions conflict. Users report spending hours debugging compatibility issues, leading to reduced productivity."

GOOD (vivid, scenario-based, feels real):
"A developer updates one package in their monorepo on a Friday afternoon — confident it's a minor patch. Fifteen minutes later, CI is red across three services. They spend the next two hours untangling version conflicts between packages that worked fine yesterday. One user on HN described reverting the entire week's work because they couldn't figure out which transitive dependency broke. This isn't a rare edge case: multiple posts describe the same 'dependency hell Friday' pattern."
```

## Implementation Details

### stage3_synthesis.py (production path)

Language handling follows the existing pattern in this file:
- `_LANG_INSTRUCTIONS` dict (line 34): per-language prompt instructions
- `_SYSTEM_LANG_SUFFIX` dict (line 91): per-language system prompt suffixes
- `_get_system_prompt(language)` (line 98): builds system prompt

Changes:
1. Add `_PAIN_STYLE_GUIDE` dict (`"zh"` / `"en"`)
2. Add `_PAIN_DESCRIPTION_INSTRUCTION` dict (`"zh"` / `"en"`)
3. In `SYNTHESIS_PROMPT`: replace the hardcoded `pain_description` line with a `{pain_description_instruction}` placeholder
4. In `synthesize()`: interpolate `_PAIN_DESCRIPTION_INSTRUCTION` by language into the prompt, and append `_PAIN_STYLE_GUIDE` by language to the system prompt via `_get_system_prompt()`

### stage3_deep_analysis.py (legacy fallback)

Language handling follows a different pattern:
- `_lang_instruction(language)` function appended to system prompt
- `_PREFERENCE_MATCH_TEMPLATE` dict for language-specific content

Changes:
1. Add same `_PAIN_STYLE_GUIDE` dict (can import or duplicate)
2. Add same `_PAIN_DESCRIPTION_INSTRUCTION` dict
3. In `STAGE3_PROMPT`: replace hardcoded `pain_description` line with `{pain_description_instruction}` placeholder
4. In `analyze_cluster()`: interpolate instruction by language, append style guide to system prompt

### What does NOT change

- **Database model**: `pain_description` stays as `Text`, no migration needed
- **Frontend**: `opportunity-detail.tsx` already renders `pain_description` as `<p>`, longer/shorter text auto-adapts
- **Other prompt fields**: `user_voices`, `pain_frequency`, `pain_severity`, scoring, etc. untouched
- **BANNED words**: preserved and extended in the new instruction

## Token cost impact

| Component | Delta |
|-----------|-------|
| System prompt (style guide) | +~120 tokens |
| Field instruction | +~30 tokens |
| Output `pain_description` | ~50 → ~100 tokens (+50) |
| **Per opportunity total** | **+~200 tokens** |
| **25 opportunities/run** | **+~5000 tokens (~$0.01)** |

## Verified A/B comparison

Tested against real cluster data ("零到千用户增长") using `qwen-plus` model.

**Old output** (280 chars, report-like):
> 独立开发者和微型SaaS创始人在产品功能完备、验证了用户留存后，陷入'无人知晓'的真空期：他们缺乏系统化、可复用的方法论和工具...

**New output** (193 chars, narrative):
> 一个独立开发者刚熬了6个月，把产品打磨到用户愿意反复回来用——但这些用户全是他自己蹲在Facebook小组和Nextdoor上手动扒出来的...他想扩大规模，可冷邮件石沉大海，DM没人回，连房地产中介都懒得理他...

Note: A/B test used the legacy prompt as baseline. The production prompt is already partway to the goal (bans jargon, requests conversational tone), so the delta in production may be smaller but the narrative depth improvement should still be significant since the core issue (no scene-based narrative requirement, no few-shot example) applies equally to both paths.

## Files to modify

1. `backend/src/app/analyzers/stage3_synthesis.py` — **primary target** (production path): add `_PAIN_STYLE_GUIDE`, `_PAIN_DESCRIPTION_INSTRUCTION` dicts, update `SYNTHESIS_PROMPT` and `_get_system_prompt()`/`synthesize()`
2. `backend/src/app/analyzers/stage3_deep_analysis.py` — legacy fallback: same pattern of changes

## Cleanup

- Delete test script `backend/scripts/compare_pain_description.py` after implementation is confirmed
