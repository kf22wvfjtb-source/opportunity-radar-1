# 探索页重设计

## 概述

将探索页从"starred 机会的简单搜索"重构为"全量历史机会的语义搜索档案库"，采用列表 + 右侧预览面板布局，支持 pgvector 语义搜索和无限滚动。

## 页面定位

- **探索** = 全量发现与检索（所有历史机会，所有状态）
- **我的机会** = starred 机会的趋势追踪（保持不变）
- 两个页面数据源不同，定位不重叠

## 设计决策记录

| 决策 | 选择 | 理由 |
|------|------|------|
| 数据范围 | 所有机会（含 new/starred/skipped/dismissed） | 全量档案库，不遗漏 |
| 搜索方式 | pgvector 语义搜索 | 搜 "AI Agent" 能匹配所有相关机会，非文本精确匹配 |
| 筛选深度 | 搜索 + 轻量筛选（类别 chips + 排序） | 平衡功能与简洁 |
| 布局 | 列表 + 右侧预览面板 | "扫→判断→下一个"高频循环最优，不丢列表位置 |
| 滚动方式 | 无限滚动 | 探索场景更像"刷"而非"查"，连续流比翻页更合适 |
| 少结果处理 | 语义推荐补充 | 放宽相似度阈值，底部显示"你可能也感兴趣"，避免死胡同 |
| 操作范围 | 仅收藏和跳过 | 保持浏览节奏，深度管理留给"我的机会" |
| Embedding 架构 | 独立表 + 异步生成 | 不影响 Pipeline 主流程 |
| Embedding 模型 | DashScope text-embedding-v4（1024 维） | 项目已有 EmbeddingProvider，直接复用 |

## 页面布局

```
┌─ Sidebar ─┬─────────────────────────────────────────────┐
│           │ [🔍 搜索框 (语义搜索)]          共 147 个机会 │
│  今日简报  │ [全部] [SaaS] [API] [工具] ...    排序: ▼   │
│  我的机会  ├──────────────────┬──────────────────────────┤
│  探索 ←   │                  │                          │
│  数据源   │   机会列表        │    详情预览面板            │
│  流水线   │   (无限滚动)      │    (选中项完整信息)        │
│           │   每项: 分数+标题  │    评分/痛点/竞品/TLDR    │
│           │   +摘要+标签+状态  │    收藏/跳过 操作         │
│           │                  │                          │
└───────────┴──────────────────┴──────────────────────────┘
                               ↑↓ 键盘导航  / 聚焦搜索
```

## 搜索系统

### 语义搜索流程

```
用户输入 "AI Agent"
  → 300ms 防抖
  → POST /api/v1/opportunities/search { q: "AI Agent", limit: 50 }
  → 后端: EmbeddingProvider.embed([query]) → query_vec
  → pgvector: ORDER BY embedding <=> query_vec LIMIT 50
  → 返回结果 + similarity_score
```

### 少结果补充

- 搜索结果 < 5 条时，放宽相似度阈值（如从 0.3 → 0.5）
- 补充结果标记 `is_recommendation: true`
- 前端在主结果下方分隔显示："你可能也感兴趣"

### 降级策略

- Embedding 缺失的老数据，fallback 到 PostgreSQL `ILIKE` 文本匹配（title + one_liner + pain_description）
- 两种结果合并去重后返回

## 后端 API

### 新增：搜索端点

```
GET /api/v1/opportunities/search
  ?q=AI+Agent        # 搜索词，空则返回全量列表
  &category=SaaS     # 可选，类别过滤
  &status=starred    # 可选，状态过滤
  &min_score=60      # 可选，最低分
  &sort_by=score     # score | date | trend | match（q 非空时默认 similarity）
  &sort_desc=true
  &limit=30
  &offset=0

Response: {
  items: [{ ...opportunity, similarity_score?, is_recommendation? }],
  total: 147,
  has_more: true
}
```

### 新增：类别列表

```
GET /api/v1/opportunities/categories

Response: ["SaaS", "API 服务", "开发者工具", "插件/扩展", ...]
```

### 现有 API 不变

- `GET /opportunities/{id}` — 详情
- `PATCH /opportunities/{id}` — 状态更新（收藏/跳过）
- `GET /opportunities/starred` — 我的机会页继续使用

## Embedding 异步生成

### 新表：opportunity_embeddings

```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE opportunity_embeddings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    opportunity_id UUID NOT NULL UNIQUE REFERENCES opportunities(id) ON DELETE CASCADE,
    embedding vector(1024) NOT NULL,
    model_name VARCHAR(100) NOT NULL DEFAULT 'text-embedding-v4',
    source_text_hash VARCHAR(64) NOT NULL,  -- SHA-256，用于判断是否需要重算
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_opp_embeddings_vec ON opportunity_embeddings
    USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
```

### Embedding 内容拼接

```python
source_text = f"{title}\n{one_liner}\n{pain_description}\n{category}"
```

### 触发时机

- Pipeline Stage 3 完成后，异步任务为本次 run 的新机会批量生成 embedding
- 调用现有 `EmbeddingProvider.embed(texts)` 批量处理
- 生成前检查 `source_text_hash`，内容未变则跳过

### Backfill

- 提供一次性脚本，为已有的无 embedding 机会补充生成

## 前端交互

### 搜索框

- 占位文本："搜索机会点… 支持语义搜索，如 'AI Agent'、'开发者工具'"
- 300ms 防抖，输入后自动搜索
- 右侧显示结果总数

### 筛选栏

- 类别 filter chips：从 `GET /categories` 动态加载，支持单选
- 排序下拉：综合分 / 时间 / 趋势 / 匹配度
- 搜索模式下默认按相似度排序

### 左侧列表

- 无限滚动，每次加载 30 条
- 按时间分组（本周 / 更早），搜索模式下不分组
- 每项：分数（颜色编码 ≥70 绿 / ≥40 黄 / <40 红）+ 标题 + 一行摘要 + 类别标签 + 状态标签 + 趋势方向 + 日期
- 选中项左边框高亮

### 右侧详情面板

- 未选中时显示空状态引导
- 选中后展示：
  - 标题 + 分数 + 标签（类别、匹配类型、趋势、来源平台）
  - 操作按钮：收藏 / 跳过
  - 个人匹配说明
  - 6 维评分条形图（痛点/市场/竞争/可行性/时机/变现）
  - 痛点分析
  - 用户声音（引用卡片）
  - 竞品分析
  - TLDR 速览（6 格网格）
  - 来源平台

### 键盘快捷键

| 按键 | 功能 |
|------|------|
| `↑` `↓` | 列表导航 |
| `/` | 聚焦搜索框 |
| `Esc` | 清除搜索 |
| `Enter` | 收藏/取消收藏 |

## 原型

交互原型：`docs/prototypes/explore-redesign.html`
