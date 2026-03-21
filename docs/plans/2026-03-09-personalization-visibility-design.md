# Personalization Visibility Design

**Date**: 2026-03-09
**Status**: Approved

## Problem

后端有完整的个性化数据（fact 来源、证据强度、matched_fact_ids），但前端几乎完全不可见。用户无法感知系统在为他学习和个性化推荐——白做了一半。

具体痛点：
- `preference_match_reason` 文字太笼统（"与你的兴趣匹配"），不引用具体 fact
- 设置页记忆列表中 learned/stated/onboarding 来源的 fact 视觉上完全相同
- `matched_fact_ids` 后端已有数据但前端从未展示

## Solution

两处改动，让用户感知到系统的个性化工作。

### A. 机会卡片 — preference_match_reason 溯源

**改动位置**: Stage 3 deep analysis + synthesis 的 LLM prompt

**现状**: prompt 要求 "1-2 sentence explanation of which user facts influenced"，LLM 输出模糊文字。

**改为**: 要求 LLM 直接引用匹配的 fact 原文，用「」引号标记。

**Prompt 指令**:
```
"preference_match_reason": "Must directly quote matched user facts using 「」brackets.
Format: '因为你「<fact原文>」，所以这个机会...'
Example: '因为你「对开发者工具链感兴趣」且「有 SaaS 创业经验」，这个机会直接契合你的核心方向'
If no facts matched, write '这是一个值得关注的新领域探索'"
```

**效果对比**:
- 之前: "This opportunity aligns with your interest in developer tools"
- 之后: "因为你「对 devtools 工具链感兴趣」且「关注 SaaS 定价模式」，这个机会直接匹配你的核心方向"

**前端不需要改动** — 现有展示位置（HighlightCard, OpportunityCard, OpportunityPreview, ActionGuideTab）保持不变，只是内容更具体。

**改动文件**:
- `backend/src/app/analyzers/stage3_deep_analysis.py` — 修改 DEEP_ANALYSIS_PROMPT 中 preference_match_reason 的说明
- `backend/src/app/analyzers/stage3_synthesis.py` — 修改 SYNTHESIS_PROMPT 中 preference_match_reason 的说明

### B. 设置页 — 记忆来源标签

**改动位置**: ProfileCard.tsx 记忆列表

**视觉效果**:
```
• 对开发者工具链感兴趣                        ← stated，无标签
• 关注 SaaS 定价和变现策略   [AI 学到的]       ← learned，带标签
• 有全栈开发背景                              ← onboarding，无标签
```

**标签样式**:
- 小型 badge：`text-xs text-muted-foreground bg-muted rounded-full px-2`
- 不抢视觉焦点，低对比度
- Hover tooltip 显示 "系统从你的浏览行为中学习到"

**i18n keys**:
- `settings.profile.learnedBadge`: "AI 学到的" / "AI learned"
- `settings.profile.learnedTooltip`: "系统从你的浏览行为中学习到" / "Learned from your browsing behavior"

**改动文件**:
- `frontend/src/components/settings/ProfileCard.tsx` — 记忆列表项添加来源标签
- `frontend/src/i18n/en.ts` — 新增 i18n keys
- `frontend/src/i18n/zh.ts` — 新增 i18n keys

## 不做的事情

- **不做主动通知** — 不弹 toast 告知用户 "我们学到了新东西"
- **不显示 evidence_count** — 对普通用户意义不大
- **不按 category 分组** — 当前 fact 数量不多，分组反而碎片化
- **不改变 matched_fact_ids 的前端展示** — prompt 改进后 match_reason 本身已足够具体
- **不给 onboarding 来源加标签** — 和 stated 视觉一致即可
