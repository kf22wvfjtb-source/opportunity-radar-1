# Tracked Opportunity Refresh — Design Document

**Date**: 2026-03-10
**Status**: Approved

## Problem

"我的机会"中被追踪（starred）的 opportunity，其趋势动态数据在 pipeline 生成后就冻结了。具体表现：

1. **源帖指标冻结**：帖子的 upvotes/comments 只在采集时写入一次，之后不更新
2. **Snapshot 断档**：nightly pipeline 跳过不活跃用户时，趋势图出现空白
3. **新帖无法发现**：Stage 2 的 top-30 cluster gate 会过滤掉小众话题，导致 starred opportunity 即使有新相关帖子也无法发现
4. **data_signals 不累积**：每次 pipeline 从当次 cluster 重算，老帖子可能掉出采集窗口导致数据反降
5. **趋势图粒度低**：每天最多一个数据点

## Scope

### 刷新范围

| 刷新 | 不刷新 |
|------|--------|
| source_posts（追加新帖） | overall_score / 7 维度评分 |
| data_signals（帖子数、总赞、总评论、平台数） | action_plan / monetization_strategy |
| source_platforms | competitors / market_assessment |
| OpportunitySnapshot（每日新增） | pain_description / user_voices |
| trend_direction / occurrence_count / cross_platform_count | 源帖指标重新抓取（后续考虑） |

### 设计原则

- **不影响主 pipeline**：完全独立的异步任务，pipeline 零改动
- **不替代 opportunity**：在原有 starred opportunity 上增量更新，不做星标迁移
- **共享优先**：跨用户共享的计算（帖子 embedding）只执行一次
- **成本可控**：用 embedding 相似度匹配，不调 LLM

## Architecture

```
03:00  Nightly Pipeline（零改动）
         ↓ 完成，PipelineRun.status = "completed"

~04:30  Tracked Refresh Job（独立 APScheduler 任务）
         │
         Phase 1: 共享（执行一次）
         │  ├─ 前置检查：确认今天 pipeline 已完成
         │  ├─ raw_post_repo.get_stage1_passed(run_id) → ~150 条帖子
         │  ├─ EmbeddingProvider 批量计算帖子 embedding（已有的跳过）
         │  └─ 从 OpportunityEmbedding 表批量取所有 starred opps 的 embedding
         │
         Phase 2: 按用户并发（Semaphore=10）
         │  对每个 starred opp:
         │    ├─ cosine_similarity(opp_embedding, post_embeddings)
         │    ├─ similarity > 0.75 且不在现有 source_posts 中 → 新帖
         │    ├─ 追加新帖到 source_posts
         │    ├─ 重算 data_signals
         │    ├─ 更新 trend_direction / occurrence_count / cross_platform_count
         │    └─ 写今天的 snapshot
         │
         │  没匹配到新帖的 starred opp:
         │    └─ carry forward 上次 snapshot（趋势图不断线）
         │
         完成
```

## Detailed Design

### 1. Scheduler Integration

在现有 `scheduler.py` 中新增 APScheduler job：

- **Job ID**: `tracked_opportunity_refresh`
- **触发时间**: pipeline 完成后约 1.5 小时（可配置 `tracked_refresh_hour` / `tracked_refresh_minute`）
- **前置检查**: 查询 `pipeline_runs` 表，确认今天存在 `status = "completed"` 的 run。如不存在，跳过本次执行
- **Misfire grace**: 3600s（错过执行窗口仍可补跑）
- **失败策略**: 记录日志，不重试（等下次定时触发）

### 2. Phase 1: Shared Preparation

#### 2.1 获取今日通过帖子

```python
run = await pipeline_run_repo.get_latest_completed_today()
if not run:
    logger.info("No completed pipeline run today, skipping refresh")
    return

stage1_posts = await raw_post_repo.get_stage1_passed(run.id)
```

#### 2.2 批量计算帖子 Embedding

复用现有 `EmbeddingProvider`（DashScope text-embedding-v4, 1024 维）：

- 用 `source_text_hash` 去重，已有 embedding 的帖子跳过
- Embedding 输入文本：`post.title + " " + post.content[:500]`
- 批量处理：batch_size=10, concurrency=5（沿用现有配置）
- 结果存入内存 dict: `{source_id: np.array}`

成本：~150 条帖子 ≈ 0.02 元。

#### 2.3 收集 Starred Opportunities

```python
# 查询所有有 starred 机会的用户
users_with_starred = await opportunity_repo.get_users_with_starred()

# 批量取 starred opps 的 embedding（已在 pipeline 后由 EmbeddingService 生成）
starred_opp_ids = [opp.id for user_opps in all_starred for opp in user_opps]
opp_embeddings = await embedding_repo.get_by_opportunity_ids(starred_opp_ids)
```

### 3. Phase 2: Per-User Concurrent Refresh

用 `asyncio.Semaphore(10)` 控制用户级并发。

#### 3.1 新帖发现（向量匹配）

```python
for opp in user_starred_opps:
    opp_emb = opp_embeddings.get(opp.id)
    if not opp_emb:
        continue  # 无 embedding 的跳过

    existing_source_ids = set(opp.source_posts or [])
    new_posts = []

    for post in stage1_posts:
        post_emb = post_embeddings.get(post.source_id)
        if not post_emb:
            continue
        if post.source_id in existing_source_ids:
            continue

        sim = cosine_similarity(opp_emb, post_emb)
        if sim >= 0.75:
            new_posts.append(post)

    if new_posts:
        # 追加到 source_posts
        updated_source_posts = list(existing_source_ids) + [p.source_id for p in new_posts]
        await opportunity_repo.update_source_posts(opp.id, updated_source_posts)
```

**阈值选择**：0.75 是 text-embedding-v4 在语义相似度任务上的常用阈值。过低会引入噪声，过高会遗漏相关帖子。可通过配置调整。

#### 3.2 重算 data_signals

```python
all_source_ids = opp.source_posts  # 含新追加的
all_posts = await raw_post_repo.get_by_source_ids(all_source_ids)

data_signals = {
    "post_count": len(all_posts),
    "total_upvotes": sum(p.score for p in all_posts),
    "total_comments": sum(p.num_comments for p in all_posts),
    "platform_count": len(set(p.source for p in all_posts)),
    "platforms": Counter(p.source for p in all_posts),
}

await opportunity_repo.update_data_signals(opp.id, data_signals)
```

#### 3.3 更新趋势字段

```python
# source_platforms
source_platforms = dict(Counter(p.source for p in all_posts))
await opportunity_repo.update_source_platforms(opp.id, source_platforms)

# cross_platform_count
cross_platform_count = len(source_platforms)

# occurrence_count: 如果今天发现了新帖，递增
if new_posts:
    occurrence_count = (opp.occurrence_count or 1) + 1
else:
    occurrence_count = opp.occurrence_count or 1

# trend_direction: 基于 occurrence_count
if occurrence_count >= 4:
    trend_direction = "rising"
elif occurrence_count >= 2:
    trend_direction = "stable"
else:
    trend_direction = "new"

await opportunity_repo.update_trend_fields(
    opp.id, occurrence_count, trend_direction, cross_platform_count,
    last_seen_at=datetime.now(timezone.utc) if new_posts else opp.last_seen_at,
)
```

#### 3.4 写 Snapshot

```python
if new_posts:
    # 有新数据：写真实 snapshot
    snapshot = OpportunitySnapshot(
        opportunity_id=opp.id,
        run_id=run.id,
        snapshot_date=date.today(),
        overall_score=opp.overall_score,  # 不变
        post_count=data_signals["post_count"],
        total_upvotes=data_signals["total_upvotes"],
        total_comments=data_signals["total_comments"],
        platform_count=data_signals["platform_count"],
    )
else:
    # 无新数据：carry forward 上次 snapshot
    last_snapshot = await snapshot_repo.get_latest(opp.id)
    if last_snapshot and last_snapshot.snapshot_date < date.today():
        snapshot = OpportunitySnapshot(
            opportunity_id=opp.id,
            run_id=run.id,
            snapshot_date=date.today(),
            overall_score=last_snapshot.overall_score,
            post_count=last_snapshot.post_count,
            total_upvotes=last_snapshot.total_upvotes,
            total_comments=last_snapshot.total_comments,
            platform_count=last_snapshot.platform_count,
        )
    else:
        snapshot = None  # 今天已有 snapshot，跳过

if snapshot:
    await snapshot_repo.create(snapshot)
```

### 4. New Code Artifacts

| 文件 | 类型 | 职责 |
|------|------|------|
| `services/tracked_refresher.py` | 新增 | `TrackedRefresher` 类，Phase 1 + Phase 2 全流程 |
| `scheduler.py` | 修改 | 新增 `_add_tracked_refresh_job()` |
| `repos/opportunity_repo.py` | 修改 | 新增 `get_users_with_starred()`、`update_source_posts()`、`update_data_signals()`、`update_source_platforms()`、`update_trend_fields()` |
| `repos/opportunity_snapshot_repo.py` | 修改 | 新增 `get_latest(opportunity_id)` |
| `repos/raw_post_repo.py` | 无改动 | 已有 `get_stage1_passed()`、`get_by_source_ids()` |
| `config.py` | 修改 | 新增 `tracked_refresh_hour`、`tracked_refresh_minute`、`tracked_refresh_similarity_threshold` 配置 |

### 5. Configuration

```python
# config.py 新增
tracked_refresh_hour: int = 4          # 默认 04:30 执行
tracked_refresh_minute: int = 30
tracked_refresh_concurrency: int = 10  # 用户级并发数
tracked_refresh_similarity_threshold: float = 0.75  # 向量匹配阈值
```

### 6. Error Handling

- **Pipeline 未完成**：跳过本次刷新，记录 info 日志
- **单个用户失败**：catch exception，记录 error，继续处理其他用户
- **单个 opportunity 失败**：catch exception，记录 error，继续处理该用户的其他 opp
- **Embedding 计算失败**：跳过无 embedding 的帖子/机会
- **Snapshot 唯一约束冲突**：on_conflict_do_nothing（今天已有 snapshot 则跳过）

### 7. Observability

- Langfuse `@observe` 装饰器用于 TrackedRefresher 主方法
- 日志记录：用户数、starred opp 数、新帖发现数、snapshot 创建数
- 执行时间记录：Phase 1 耗时、Phase 2 总耗时

### 8. Future Extensions（不在本次范围）

- **源帖指标刷新**：按平台重新抓取 upvotes/comments，更新 raw_posts
- **Overall score 轻量重算**：基于 data_signals 变化幅度做公式修正
- **日内刷新**：调高 TrackedRefreshJob 频率（如每 6 小时一次）
- **全量 opportunity 趋势改善**：重构 opportunity 身份体系，跨 run 追踪
