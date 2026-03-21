# Stage 2 重写：Embedding 聚类设计

**日期**: 2026-03-06
**状态**: 已批准

## 背景

当前 Stage 2 使用 LLM 批量聚类（BATCH_SIZE=20），存在严重缺陷：
- 批内聚类导致跨批帖子永远无法合并
- 600+ 帖子产生 500+ 簇（近 1:1），聚类形同虚设
- 合并步骤用单次 LLM 调用处理 500+ 簇，效果极差

## 设计方案

用 Embedding 向量 + 层次聚类算法替代纯 LLM 聚类，再用 LLM 做命名和审查兜底。

### 流程

```
Stage 1 过滤后的帖子（800-1200）
    ↓
2a. Embedding — DashScope text-embedding-v4, dim=1024, batch=10
    ↓
2b. HAC 聚类 — 余弦相似度, 阈值=0.55, average-linkage
    ↓
2c. LLM 命名 — 给每个多帖簇生成标题+摘要（批量调用）
    ↓
2d. LLM 审查 — 审查所有簇名称，合并"不同工具同一痛点"的簇
    ↓
输出 list[OpportunityCluster] → Stage 3
```

### 参数

| 参数 | 值 | 依据 |
|------|-----|------|
| Embedding 模型 | text-embedding-v4 (Qwen3-Embedding) | MTEB 多语言 #1 |
| 维度 | 1024 | 实验验证 512≈1024，1024 保留更多语义 |
| API 批量大小 | 10 | DashScope API 限制 |
| 并发请求数 | 5 | 避免触发限流 |
| HAC 阈值 | 0.55 | 实验验证，语义正确无误合并 |
| 链接方式 | average-linkage | 对噪声鲁棒 |
| Embedding 输入 | title + filter_keywords + pain_type + content[:300] | 聚焦痛点语义，提高跨工具匹配率 |
| max_deep_analyze | 30 | Beel 2019 研究（最优 5-6 项）× 三层分块 × 1.5 余量 |

### 设计决策

**Decision 1: 保留 quick_score，max_deep_analyze=30**
- 总是使用 quick_score 门控，从所有簇中选 top-30 进入深度分析
- 依据：信息过载研究（Beel 2019 最优 5-6 项），乘以三层分块和余量得出 30

**Decision 2: 保留单帖簇**
- 单帖簇不丢弃，交给 quick_score 自然筛选
- 有些独特痛点只出现一次但可能很有价值

**Decision 3: 相似度阈值 0.55**
- 基于 182 帖真实数据实验（DashScope text-embedding-v4, dim=512/1024, 阈值 0.55-0.80）
- 0.55 下所有多帖簇语义正确，无误合并
- 更高阈值（0.60+）多帖簇数量骤降，聚类效果不足
- 纯 embedding 无法捕捉"不同工具同一痛点"，由 Stage 2d LLM 审查兜底

**Decision 4: 简单配置方式**
- config.py 新增 `EMBEDDING_MODEL` 和 `EMBEDDING_DIM` 两个环境变量
- 复用现有 `qwen_api_key` 和 DashScope base_url，无需新增密钥

### 代码变更

1. **新增** `llm/embedding_provider.py` — 封装 DashScope embedding 调用（batch=10, semaphore=5）
2. **重写** `analyzers/stage2_cluster.py` — embedding + HAC + LLM 命名 + LLM 审查
3. **修改** `services/pipeline_factory.py` — 注入 EmbeddingProvider
4. **修改** `config.py` — 新增 EMBEDDING_MODEL、EMBEDDING_DIM
5. **修改** `pyproject.toml` — 添加 numpy、scipy 依赖

### 接口兼容

输出仍为 `list[OpportunityCluster]`，Stage 3（deep analysis）和 pipeline.py 无需改动。

### 成本估算

DashScope text-embedding-v4 定价 ¥0.0005/千 tokens。
- 1000 帖 × ~200 tokens/帖 = 200k tokens ≈ ¥0.1
- 远低于当前 Stage 2 的 LLM 聚类成本
