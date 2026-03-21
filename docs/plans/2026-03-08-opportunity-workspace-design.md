# Opportunity Workspace — 机会详情页重设计

## 背景

当前"我的机会"和"今日报告"点击机会后展示完全相同的 `OpportunityDetail` 弹窗，但两个场景用户意图不同：

- **今日报告**：发现式浏览，快速评估 → Dialog 弹窗是对的
- **我的机会**：回访追踪，关注变化和下一步行动 → 需要独立页面

核心设计理念：**分离"机会信息"和"行动指导"**，从 UI 交互层面而非内容堆叠层面实现分层。

## 方案

### 双容器策略

| 场景 | 容器 | 默认关注点 |
|---|---|---|
| 今日报告 | Dialog 弹窗（保持现状） | 评估："这是什么？值不值得关注？" |
| 我的机会 | 独立全屏页面 `OpportunityWorkspace` | 行动："有什么变化？我该做什么？" |

### 路由

新增路由：`/my-opportunities/:id` → `OpportunityWorkspace` 组件（AppLayout 内）

交互流：
- 我的机会列表 → 点击卡片 → `navigate(/my-opportunities/${id})` → 全屏页面
- 今日报告 → 点击卡片 → Dialog 弹窗 → 保持现状不变

## 页面结构

```
[ ← 返回我的机会 ]                           （sticky 导航）
[ 分数 | 标题 + 描述 + 标签 | 追踪操作 ]      （常驻头部）
[ 变化摘要横条 ]                              （delta banner）
[ 行动指南 | 机会详情 | 趋势动态 ]             （Tab 栏）
[ Tab 内容 ]
```

主内容区 `max-width: 960px` 居中，复用 AppLayout 侧边栏。

## 常驻头部

不随 Tab 切换而变化。

### 头部内容
- 左侧：分数环（`overall_score`）
- 中间：标题（`title`）+ 描述（`one_liner`）+ 标签行
- 右侧：追踪状态按钮 + 追踪时间

### 标签行
`category` · `pain_type` · `trend_direction` · `estimated_effort` · `relevance_type` · 各平台 badge（来自 `source_platforms` keys）

### 变化摘要横条（Delta Banner）

一行式横条，展示自上次查看以来的关键变化：
- 新增帖子数
- 热度变化百分比
- 新增平台
- 分数变化

首次查看时显示"首次查看此机会"。

## 新增 API

### `GET /api/v1/opportunities/{opportunity_id}/delta`

逻辑：
1. 从 `UserInteraction` 取该用户最近一次 `action='view'` 且 `opportunity_id` 匹配的记录时间 `last_viewed_at`
2. 从 `OpportunitySnapshot` 对比前后快照，计算差值
3. 对比 `source_platforms` 的 key 差异得出新增平台

响应：
```json
{
  "new_posts": 5,
  "heat_change_pct": 12.3,
  "new_platforms": ["GitHub"],
  "score_change": 0,
  "last_viewed_at": "2026-03-05T10:30:00Z"
}
```

首次查看（无 view 记录）时所有字段为 null。

## Tab 1：行动指南（默认）

用户回访时最先看到的内容，聚焦"下一步该做什么"。

### 1.1 个性化匹配理由
紫色背景卡片，展示 `preference_match_reason`。告诉用户"为什么这个机会适合你"。

### 1.2 行动方案（Effectuation 四格）
2×2 网格布局：

| 卡片 | 字段 | 色调 |
|---|---|---|
| 手中的鸟 | `action_plan.bird_in_hand` | 绿 |
| 第一步行动 | `action_plan.first_move` | 蓝 |
| 验证实验 | `action_plan.validation_experiment` | 琥珀 |
| 可承受损失 | `action_plan.affordable_loss` | 红 |

空态（旧数据无 action_plan）：显示占位提示"该机会暂无行动方案，下次分析时将自动生成"。

### 1.3 可行性快照
三列横排：
- 技术复杂度 ← `technical_complexity`
- MVP 预估 ← `estimated_effort`
- 启动成本 ← 从 `action_plan.affordable_loss` 提取金额（无则不显示）

下方展示 `mvp_scope` 文本。

### 1.4 我的笔记
文本框，数据来自 `GET /me/opportunities/{id}/notes`。
- 输入后 debounce 1.5s 自动保存（`PUT` 请求）
- placeholder："记录你的想法、进展、下一步计划..."
- 底部灰字："笔记仅自己可见，自动保存"

## Tab 2：机会详情

所有"认知性信息"，回访用户已读内容默认折叠。

### 2.1 痛点分析（默认展开）
- `pain_description` 正文
- 用户原声列表：`user_voices` 每条显示引用文本 + 来源 + 互动数据
- 元数据行：`pain_frequency` · `pain_severity` · `occurrence_count` 次 · 首次 `first_seen_at`

### 2.2 数据信号（默认展开）
横排统计卡片：帖子数 · 总 upvotes · 总评论 · 覆盖平台数。来自 `data_signals` JSONB。

### 2.3 市场分析（默认折叠）
- `market_assessment` 正文
- 两列：`target_user` · `willingness_to_pay`
- `market_size_hint`

### 2.4 竞品分析（默认折叠）
- 表格：竞品名 · 定价 · 吐槽 · 空白点（`competitors` JSONB）
- `competitive_landscape` + `differentiation_angle`

### 2.5 变现模型（默认折叠）
- `monetization_model` · `pricing_reference` · `revenue_potential`

### 2.6 维度评分（默认展开）
7 个维度横向进度条：pain · market · feasibility · competition · timing · monetization · preference_match。可展开 `scoring_reasoning` 查看评分理由。

## Tab 3：趋势动态

聚焦时间维度，回答"这个机会怎么变化"。

### 3.1 信号统计
横排四卡片：帖子总数 · 总 Upvotes · 总评论 · 覆盖平台数。来自 `data_signals`。

### 3.2 讨论热度趋势图
柱状图，X 轴日期，Y 轴帖子数/互动量。数据来自 `GET /opportunities/{id}/trend` 快照序列。当天柱子用琥珀色高亮。使用 Recharts 渲染。

### 3.3 源帖时间线
时间线布局（左侧竖线 + 圆点），按 `posted_at` 倒序。数据来自 `GET /opportunities/{id}/source-posts`。

每条显示：
- 日期标签（`posted_at > last_viewed_at` 的标记"今天新增"，琥珀色高亮）
- 帖子标题（可点击跳转原文 `url`）
- 元数据：平台 · upvotes · 评论数

### 3.4 平台分布
网格展示各平台帖子数，来自 `source_platforms` JSONB。新增平台标记 "NEW"（对比 delta 的 `new_platforms`）。

## 数据获取策略

页面加载时并行请求：
1. `GET /opportunities/{id}` — 主数据
2. `GET /opportunities/{id}/trend` — 趋势快照
3. `GET /opportunities/{id}/source-posts` — 源帖列表
4. `GET /me/opportunities/{id}/notes` — 用户笔记
5. `GET /opportunities/{id}/delta` — 变化摘要（新增 API）

## 不变的部分

- **今日报告**的 Dialog 弹窗保持现状，继续使用 `OpportunityDetail` 组件
- `OpportunityDetail` 组件不删除，继续服务于 Dialog 场景
- 后端现有 API 全部保留

## 原型

HTML 原型参见 `docs/prototypes/opportunity-detail-page.html`
