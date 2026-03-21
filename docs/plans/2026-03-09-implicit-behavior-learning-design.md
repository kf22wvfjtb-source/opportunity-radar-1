# Implicit Behavior Learning System Design

**Date**: 2026-03-09
**Status**: Approved

## Problem

当前 UserFact 自动学习只有一个触发点：用户对 opportunity 做显式反馈（interested/dismissed + reason）时通过 FactExtractor 后台提取。但用户很少主动做反馈，导致 fact 基本不增长。同时大量隐式行为信号（浏览、停留、点击来源链接）已经被 UserInteraction 模型追踪，却没有被利用来更新 fact。

## Solution: 双轨混合学习

采用 **高信号实时（规则引擎）+ 低信号批量（LLM 分析）** 的混合方案。

### 信号分级

| 级别 | 行为 | 处理方式 | 说明 |
|------|------|----------|------|
| 高 | click_source | 实时规则 | 探索意愿强信号 |
| 高 | star | 实时规则 | 明确正向信号 |
| 中 | dwell (>30s) | 批量 LLM | 可能感兴趣但不确定 |
| 中 | 频繁浏览某类 opportunity | 批量 LLM | 模式性信号 |
| 低 | 普通 view | 批量 LLM（辅助证据）| 噪音多，单独意义不大 |

## 1. 数据层变更

### UserInteraction 模型新增字段

```python
learning_processed_at = Column(TIMESTAMP(timezone=True), nullable=True, index=True)
```

- `NULL` 表示未处理
- 非空表示已被批量分析消费

### InteractionRepo 新增方法

```python
async def get_unprocessed_for_learning(self, user_id: UUID) -> list[UserInteraction]:
    """获取未被学习系统处理的 interaction 记录"""

async def count_unprocessed_for_learning(self, user_id: UUID) -> int:
    """计数未处理记录"""

async def mark_processed_for_learning(self, interaction_ids: list[UUID]) -> None:
    """批量标记已处理"""
```

## 2. 高信号实时路径（规则引擎，无 LLM）

### 触发时机

`POST /api/v1/interactions` 中，当 action 为 `click_source` 或 `star` 时，作为 BackgroundTask 执行。

### 逻辑

```
1. 查 opportunity → 获取 category
2. 查用户 active facts，筛选 category="interest" 且 fact 文本包含该 opportunity category 关键词
3. 匹配到 → fact_repo.reinforce(fact_id, ref={action, opportunity_title})
4. 未匹配 → 跳过（新 fact 由批量路径发现）
```

### 匹配策略

简单关键词包含匹配：opportunity.category 出现在 fact.fact 文本中。不用 LLM。

### 特性

- 零 LLM 调用，纯数据库操作
- 幂等：reinforce 多次只是 evidence_count +N
- fire-and-forget，不阻塞 API 响应

## 3. 批量深度路径（LLM 分析）

### 触发条件

未处理 interaction 数量 ≥ **10**。

### 检查时机

每次 `POST /api/v1/interactions` 后检查计数，达到阈值则加入 BackgroundTask。

### 流程

#### Step 1: 预聚合（代码层，无 LLM）

1. 取未处理 interactions + JOIN 关联的 opportunity 元数据（title, category, pain_type）
2. 按 category 分组，统计 view/dwell/click_source/dismiss 次数
3. 用 `ACTION_WEIGHTS`（view:0.3, dwell:0.7, click_source:0.7, star:1.0, dismiss:-1.0）计算各 category 净分
4. 取 top 5 最有代表性 opportunity（正/负信号各取最强）
5. 输出结构化摘要 (~200-400 tokens)

**约束**：
- Category 列表上限 top 8（by interaction count）
- 典型 opportunity 最多 5 条
- 只取最近 7 天的未处理数据

#### Step 2: LLM 分析

**模型**: fast (Qwen 3.5 Flash)

**上下文预算**:

| 部分 | 预估 tokens |
|------|------------|
| System prompt | ~50 |
| 现有 facts（≤10条） | ~200-400 |
| 预聚合行为摘要 | ~200-400 |
| 指令 + 输出格式 | ~300 |
| **总计** | **~800-1200** |

Qwen 3.5 Flash 上下文 1M tokens，输入上限 991K，完全不是瓶颈。预聚合的价值在于更少 tokens（更快+更便宜）和结构化输入（LLM 更容易识别模式）。

**Prompt 设计**:

```
## System
You analyze user browsing behavior patterns to extract preference facts.
Be specific and evidence-based. Each fact should be a single, clear statement.

## Prompt
Based on this user's recent browsing behavior, extract preference facts.

## Behavior Summary (last N interactions)
Category engagement:
- {category}: {views}v, {dwells}d, {clicks}c, {dismisses}x → score {net}
- ...

Notable opportunities:
- "{title}" ({category}) — {actions_taken}
- ...

## Existing user facts
[0] {fact_text}
[1] {fact_text}
...

Extract 0-3 NEW facts about this user's preferences. Rules:
- High positive score categories suggest interests
- Dismissed categories with reasons suggest exclusions
- Dwell + click_source on same opportunity = strong engagement signal
- Do NOT repeat or rephrase existing facts
- Categorize each fact as: interest, goal, background, or exclusion

Also identify which existing facts are supported or contradicted by the behavior.

Respond ONLY with valid JSON:
{
  "new_facts": [{"fact": "...", "category": "interest"}],
  "reinforce_indices": [0],
  "contradict_indices": []
}
```

#### Step 3: 持久化

1. 创建 new facts (source="learned", evidence_refs 包含触发的 opportunity titles)
2. reinforce / contradict 现有 facts
3. `mark_processed_for_learning(已处理的 interaction_ids)`
4. 检查 fact 总数 > 10 → 触发 `FactConsolidator.consolidate()`

### 并发安全

批量分析使用 **per-user 内存锁**（`asyncio.Lock` per user_id），避免同一用户并发触发两次批量分析。高信号实时路径是幂等的，无需加锁。

## 4. 文件结构

| 文件 | 变更类型 | 说明 |
|------|----------|------|
| `models/user_interaction.py` | 修改 | +`learning_processed_at` 字段 |
| `repos/interaction_repo.py` | 修改 | +`get_unprocessed_for_learning()`, `count_unprocessed_for_learning()`, `mark_processed_for_learning()` |
| `services/implicit_learner.py` | **新建** | 高信号规则引擎 + 批量分析编排 |
| `api/v1/interactions.py` | 修改 | 触发高信号路径 + 检查批量阈值 |
| `alembic/versions/xxx_add_learning_processed_at.py` | **新建** | migration |

## 5. Consolidation 策略

保持现有 consolidation 逻辑不变（阈值 >10 条时合并）。新增：批量分析完成后检查 fact 总数，超过阈值则触发 consolidation。这样隐式学习产生的 fact 不会无限膨胀。

## 6. 不做的事情

- **不改变现有 FactExtractor**：显式反馈（interested/dismissed + reason）仍走现有路径
- **不改变 consolidation 阈值**：10 条上限保持
- **不引入 Redis 锁**：用 asyncio 内存锁即可（单进程部署）
- **不追踪实际停留时长**：保持现有 30s 二值阈值
