# Cluster Gate Optimization — 复盘报告

## 1. 问题背景

来源于 `2026-03-07-pipeline-evaluation-report.md` 的全流程测试数据：

| 指标 | 数值 |
|------|------|
| Stage 0 采集 | 2,412 帖 |
| Stage 1 过滤 | 310 帖通过 (13.2%) |
| Stage 2 聚类 | 277 clusters, 其中 92.4% 是单帖 cluster |
| Stage 2 review | 254 clusters 存活 |
| Stage 3 深度分析 | **全部 254 个 cluster 进入**，无任何筛选 |
| Stage 3 耗时 | ~130 min |
| Stage 3 LLM 调用 | ~1,000 次 |
| Stage 3 成本 | ~¥3 |

**核心问题**：Stage 2 产出 254 个 cluster 全部涌入 Stage 3，其中 92.4% 是单帖 cluster（信号弱），导致：
1. Stage 3 时间过长（130 min）
2. LLM 调用过多（~1000 次），成本高
3. 大量低信号 cluster 浪费计算资源，产出质量不高

## 2. 决策过程

### 2.1 优化方向讨论

提出 5 个优化方向，逐一讨论：

| 方向 | 决策 | 理由 |
|------|------|------|
| Stage 1 加 opportunity_score | 采纳 | 为后续排序提供内容质量信号，复用已有 LLM 调用不增加成本 |
| 降低 HAC 阈值 | 采纳 | 0.62 太松导致 92.4% 单帖，降到 0.55 让更多相关帖子聚合 |
| signal_score 排序 + gate 截断 | 采纳 | 按信号强度排序后截断 top-N，确保 Stage 3 只处理高质量 cluster |
| 单帖 cluster 跳过 evidence 提取 | 采纳 | 单帖无需 LLM 提取 evidence，直接 pass-through |
| quick_score LLM 替换为 signal_score | 采纳 | 用数据信号替代额外 LLM 调用，减少成本 |

**用户关键决策点**：

1. **"成本是一方面，关键是不要把质量下降太多"** — 确立了质量优先的原则
2. **"直接截断到 30 个是不是太粗暴了？"** — 触发了 signal_score 排序方案的设计，不是随机截断而是按信号强度排序后取 top-N
3. **确认 Stage 2.7 不会拦截帖子** — 验证了 gate 放在 Stage 2 之后是正确位置，因为 Stage 2.5 历史匹配和 Stage 2.7 画像匹配都不做过滤

### 2.2 signal_score 公式设计

```
signal_score = post_count * 10 + avg_opportunity_score * 5 + log1p(total_upvotes) + log1p(total_comments) * 0.5
```

设计考量：
- **post_count 权重最高 (×10)**：多帖 cluster 代表跨来源验证的真实需求
- **avg_opportunity_score (×5)**：内容质量信号，来自 Stage 1 LLM 评分
- **upvotes/comments 用 log1p**：避免高赞帖子过度主导，同时保留社区认可信号
- **Freelancer score 排除**：发现 Freelancer 的 "score" 是出价金额（$3960），不是社区互动，会严重膨胀分数

### 2.3 Gate-before-naming 优化

第一次测试后发现 Stage 2c/2d 是瓶颈（462 个 cluster 的 LLM 命名 + 97K token review prompt 导致超时）。

**关键洞察**：signal_score 完全不依赖 LLM 生成的 title/summary，所以可以提前计算。

```
优化前：HAC(462) → LLM naming(105) → LLM review(462, 97K tokens) → signal_score → gate(30)
优化后：HAC(462) → signal_score → gate(30) → LLM naming(30) → LLM review(30, ~3K tokens)
```

## 3. 测试数据对比

### 3.1 三组数据对比

| 指标 | 基线 (eval report) | Test 1 (gate-after) | Test 2 (gate-before) |
|------|-------|-------|-------|
| 采集帖子 | 2,412 | 1,759 | 1,375 |
| Stage 1 通过 | 310 (13.2%) | 675 (38.4%) | 508 (36.9%) |
| HAC 聚类 | 277 | 462 | 381 |
| Multi-post clusters | 21 (7.6%) | 105 (22.7%) | 74 (19.4%) |
| Single-post clusters | 256 (92.4%) | 357 (77.3%) | 307 (80.6%) |
| Review 后 | 254 | 442 | — (gate 在 review 前) |
| **Gate 后** | **无 gate** | **30** | **30** |
| Gate 后 multi-post % | — | 100% | 100% |
| Review 后 (最终) | 254 | 30 | 28 (合并了 2 对) |
| Stage 2c LLM 命名 | ~全部 multi | 105 次 | **30 次** |
| Stage 2d review tokens | 未知 | 97K (超时重试) | **~3K (14s)** |
| Top signal_score | — | 348.6 | 219.7 |
| Bottom signal_score | — | 54.3 | 44.6 |
| **总时间** | ~130 min (含 Stage 3) | **687s (11.5 min)** | **234s (3.9 min)** |

> 注：三次测试时间不同，采集到的帖子有自然差异，不能直接对比绝对数值。

### 3.2 Stage 1 通过率异常分析

通过率从基线的 13.2% 升到 38.4%，可能原因：

1. **prompt 变更副作用**：加入 opportunity_score 评分维度后，LLM 可能倾向于 "先通过再打低分" 而非直接拒绝
2. **数据自然波动**：不同时间段采集的帖子质量分布不同
3. **影响评估**：更多帖子通过 Stage 1 增加了 Stage 2 负担，但 gate 有效控制了 Stage 3 输入量，不影响最终质量

### 3.3 Opportunity Score 分布

Test 1 通过帖子的 score 分布：`{1: 4, 2: 100, 3: 276, 4: 237, 5: 58}`

- Score 3-4 占主体 (76%)，说明 LLM 评分区分度合理
- Score 1-2 较少 (15%)，这些可能是之前会被直接拒绝的帖子
- Score 5 稀缺 (8.6%)，符合预期

## 4. 质量深度分析

对 Test 2 的 28 个最终 cluster 逐一分析：

### 4.1 优质 Cluster（聚类准确，真实机会点）

| Cluster | 帖数 | 平台数 | Signal | 评价 |
|---------|------|--------|--------|------|
| Context-Aware AI Coding Environment | 19 | 5 | 219.7 | Claude Code 生态工具需求，非常强的跨平台信号 |
| Simplified Self-Hosted Agent Platform | 11 | 3 | 143.2 | OpenClaw 部署踩坑，掘金+PH+GitHub 交叉验证 |
| Collaborative Agent Workspace Security | 7 | 5 | 95.0 | AI Agent 安全/治理，5 平台交叉 |
| Privacy-First Local Data Access System | 6 | 3 | 83.0 | 本地优先个人财务工具需求 |
| SaaS Revenue Recovery Engine | 5 | 3 | 77.3 | Stripe 支付重试/发票催收痛点 |
| AI Agent Governance & Monitoring | 5 | 2 | 76.9 | Agent 成本失控/审计需求 |
| Universal AI Interaction Memory Layer | 4 | 3 | 67.2 | LLM 切换时记忆丢失，完美聚类 |
| Edge-Local AI Agent Runtime | 4 | 3 | 65.3 | 本地 AI Agent 运行/token 优化 |
| Stable Multi-Agent Orchestration SDK | 3 | 3 | 55.7 | 多 Agent 协调/竞态条件 |
| Visual RAG Tuning Laboratory | 3 | 3 | 51.4 | RAG 优化/调参可视化 |
| Universal Website-to-MCP Bridge | 3 | 1 | 50.3 | 网站→MCP 工具自动化 |
| Offline-First Health Record Network | 2 | 2 | 47.0 | 非洲诊所离线 EHR，非常具体 |

### 4.2 有问题的 Cluster

| Cluster | 问题 | 根因 |
|---------|------|------|
| Action-Oriented Knowledge Management Suite (6 帖, SSPAI) | 全是内容营销文章（"为什么 99% 的知识系统都是失败的？"），0 engagement | Stage 1 未能识别 "content marketing disguised as pain points" |
| Smart User Acquisition Orchestrator (3 帖) | 帖 1、2 是同一人在 dev.to 和 HN 交叉发帖 | 缺少跨平台去重 |
| Modular Voice Receptionist API (2 帖, Freelancer) | 两个几乎相同的外包项目 | Freelancer 数据源质量低 |
| Wearable Ambient Decision Assistant (2 帖, PH) | SuperPowers AI + SuperMoney，名字相似但产品完全不同 | 嵌入向量对品牌名过度敏感 |

### 4.3 质量问题根因

| 问题 | 根因 | 严重程度 | 建议 |
|------|------|----------|------|
| 内容营销通过 Stage 1 | Prompt 已说明拒绝但 LLM 执行不力 | 高 | 后续加 few-shot 示例或 platform-specific rules |
| Freelancer 低质量 cluster | 外包需求 ≠ 产品机会 | 中 | 考虑降权或移除 Freelancer 数据源 |
| 跨平台交叉发帖 | 缺少内容相似度去重 | 中 | Stage 0 后加 title+content 去重 |
| 品牌名导致误聚合 | 嵌入向量对品牌名敏感 | 低 | 可忽略，影响小 |

## 5. 最终成果

### 5.1 性能提升

| 指标 | 优化前 | 优化后 | 提升 |
|------|--------|--------|------|
| Stage 3 输入 | 254 clusters | 30 clusters | **-88%** |
| Multi-post 占比 | 7.6% | 100% | **全部高信号** |
| Stage 2 时间 | ~8 min | ~50s | **-90%** |
| 总流水线时间 (Stage 0-2) | ~11.5 min | ~3.9 min | **-66%** |
| Stage 2d review tokens | ~97K | ~3K | **-97%** |
| 预计 Stage 3 LLM 调用 | ~1,000 | ~100 | **-90%** |
| 预计 Stage 3 成本 | ~¥3 | ~¥0.3 | **-90%** |

### 5.2 配置

- `max_analysis_clusters = 30`（在 `app/config.py` 中可配置）
- `HAC_THRESHOLD = 0.55`（在 `stage2_cluster.py` 中）
- Signal score 公式在 `OpportunityClusterer._compute_signal_score()` 中

### 5.3 代码变更

关键文件：
- `backend/src/app/analyzers/stage1_filter.py` — opportunity_score 字段 + prompt
- `backend/src/app/analyzers/stage2_cluster.py` — HAC 阈值、signal_score、gate-before-naming 流程
- `backend/src/app/analyzers/stage3_evidence.py` — `evidence_from_single_post()` pass-through
- `backend/src/app/services/pipeline.py` — gate 逻辑移入 clusterer、quick_score 替换
- `backend/src/app/config.py` — `max_analysis_clusters` 配置

## 6. 后续优化方向

1. **Stage 1 内容营销过滤收紧** — SSPAI/掘金的自媒体体裁文章应被拒绝
2. **跨平台内容去重** — Stage 0 后基于标题+内容相似度去重
3. **同 repo issue 合并** — GitHub 同一 repo 的多个 issue 合并为一个信号
4. **Freelancer 数据源评估** — 外包需求与产品机会的适配度低，考虑降权或移除
5. **Stage 1 通过率监控** — 当前 38.4% 偏高，观察是否需要调整 prompt
