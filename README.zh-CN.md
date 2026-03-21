<div align="center">
  <img src="docs/images/logo.svg" alt="Opportunity Radar" width="360" />
  <p>一个开源的 LLM 流水线，持续监控开发者社区，提取痛点需求，生成个性化的机会简报。</p>

  [English](README.md) · [简体中文](README.zh-CN.md)

  [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
  [![GitHub stars](https://img.shields.io/github/stars/hunterr198/opportunity-radar)](https://github.com/hunterr198/opportunity-radar/stargazers)
  [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/hunterr198/opportunity-radar/pulls)
</div>

<div align="center">
  <img src="docs/images/hero.png" alt="Opportunity Radar" width="800" />
</div>

## 什么是 Opportunity Radar？

Opportunity Radar 是一个可自托管的平台，持续扫描 20+ 个开发者社区（Reddit、Hacker News、GitHub、Product Hunt 等），将采集的帖子送入 4 阶段 LLM 分析流水线，为你生成个性化的每日机会简报。它会随着使用不断学习你的技能、兴趣和偏好，让每一份简报都更加精准。

## 功能特性

- 🔍 **多源数据采集** — 20+ 平台适配器，覆盖 Reddit、Hacker News、GitHub Trending、Product Hunt、Dev.to、V2EX、Stack Overflow、Lobsters、Mastodon 及精选 RSS 源
- 🧠 **4 阶段 LLM 流水线** — 相关性过滤、机会聚类、深度分析（含市场调研）、每日简报生成
- 📊 **个性化每日简报** — 每晚自动运行流水线，早间邮件通知 + 应用内报告推送
- 🎯 **基于事实的用户画像** — 原子化事实 + 置信度评分，根据你的技能、兴趣和偏好对机会打分
- 📈 **趋势追踪** — 跟踪机会随时间的变化，包括出现次数、评分历史和趋势快照
- ⚡ **实时进度** — 通过 SSE 将流水线各阶段进度实时推送到前端
- 🌐 **多语言支持** — 中英文界面（基于 i18next）
- 🐳 **一键自托管** — 一条 `docker compose up` 即可运行完整服务

## 界面截图

<div align="center">
  <img src="docs/images/daily-report.png" alt="每日简报" width="800" />
  <p><em>个性化机会卡片的每日简报</em></p>
</div>

<div align="center">
  <img src="docs/images/pipeline-progress.png" alt="流水线进度" width="800" />
  <p><em>实时流水线进度追踪</em></p>
</div>

## 工作原理

```
  Developer Communities          LLM Analysis Pipeline              Personalized Output
 ┌──────────────────┐    ┌──────────────────────────────┐    ┌──────────────────────┐
 │ Reddit, HN, V2EX │    │ Stage 1: Filter (relevance)  │    │ Opportunity Cards    │
 │ GitHub, Dev.to   │───>│ Stage 2: Cluster (grouping)  │───>│ Daily Briefing       │
 │ Product Hunt ... │    │ Stage 3: Deep Analysis       │    │ Trend Tracking       │
 │   (20+ sources)  │    │ Stage 4: Report Generation   │    │                      │
 └──────────────────┘    └──────────────────────────────┘    └──────────────────────┘
```

**阶段 1-2 为共享阶段** — 对所有帖子进行一次性的客观过滤和聚类。**阶段 3-4 为个人阶段** — 基于每个用户的事实画像，进行个性化评分、深度分析和报告生成。

## 快速开始

### Docker 部署（推荐）

1. **克隆仓库**

   ```bash
   git clone https://github.com/hunterr198/opportunity-radar.git
   cd opportunity-radar
   ```

2. **复制环境变量模板**

   ```bash
   cp backend/.env.example backend/.env
   ```

3. **生成 JWT 密钥**

   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

4. **编辑 `backend/.env`** — 将生成的 JWT 密钥填入 `JWT_SECRET_KEY`，并添加至少一个 LLM API Key（Qwen、DeepSeek、OpenAI 或 Gemini）

5. **启动所有服务**

   ```bash
   docker compose up -d
   ```

6. **打开应用** — 访问 [http://localhost:3000](http://localhost:3000)

启动的服务：PostgreSQL (5432)、Redis (6379)、Backend (8000)、Frontend (3000)。

### 本地开发

**后端：**

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --app-dir src
```

**前端：**

```bash
cd frontend
npm install
npm run dev
```

环境要求：Python 3.12+、Node.js 20+、PostgreSQL 16、Redis 7。

## 配置说明

### 必填项

| 变量 | 说明 |
|------|------|
| `DATABASE_URL` | PostgreSQL 连接字符串 |
| `JWT_SECRET_KEY` | JWT 签名密钥（用 `python3 -c "import secrets; print(secrets.token_urlsafe(32))"` 生成） |
| `DEFAULT_LLM_PROVIDER` | 主 LLM 提供商：`qwen`、`deepseek`、`openai` 或 `gemini` |
| LLM API Key（任选一个） | `QWEN_API_KEY`、`DEEPSEEK_API_KEY`、`OPENAI_API_KEY` 或 `GEMINI_API_KEY` |

完整的 50+ 配置项（数据源 API Key、备用 LLM、流水线调参、邮件、OAuth、定时任务等）请参考 [`backend/.env.example`](backend/.env.example)。

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | React 19, TypeScript, Vite 7, Tailwind CSS v4, shadcn/ui |
| 后端 | FastAPI, SQLAlchemy (async), PostgreSQL 16, Alembic |
| LLM | OpenAI 兼容的提供商抽象层（DeepSeek, Qwen, GPT, Gemini）支持主备自动切换 |
| 缓存 / 限流 | Redis 7 |
| 可观测性 | Langfuse（LLM 调用追踪） |
| 部署 | Docker Compose |

## 数据源

| 平台 | 类型 | 说明 |
|------|------|------|
| Reddit | API | 多个 subreddit |
| Hacker News | API | 首页 + 最新 |
| GitHub | API | 热门仓库 |
| Product Hunt | 爬取 | 每日新品 |
| Dev.to | API | 热门文章 |
| V2EX | API | 热门话题 |
| Stack Overflow | API | 热门问题 |
| Lobsters | RSS | 首页 |
| Mastodon | API | 技术实例 |
| RSS Feeds | RSS | 21 个精选源（TLDR、SaaStr、TechCrunch、Pragmatic Engineer 等） |
| 其他 | 多种 | Discourse、Hashnode、EchoJS、掘金、少数派等 |

## 项目结构

```
backend/
├── src/app/
│   ├── api/v1/          # FastAPI 路由
│   ├── models/          # SQLAlchemy ORM 模型
│   ├── repos/           # 仓库模式（异步）
│   ├── services/        # 业务逻辑（流水线、调度器、事实系统）
│   ├── collectors/      # 20+ 平台采集适配器
│   ├── analyzers/       # LLM 流水线各阶段（stage1-4）
│   ├── llm/             # 提供商抽象层（base → openai → fallback）
│   └── config.py        # Pydantic Settings 配置
├── alembic/             # 数据库迁移
└── tests/

frontend/
├── src/
│   ├── pages/           # 页面级组件
│   ├── components/      # UI 组件（shadcn/ui + 业务组件）
│   ├── api/             # 类型化的 API 客户端
│   ├── auth/            # 认证上下文 + 路由守卫
│   ├── hooks/           # 自定义 React Hooks
│   └── i18n/            # 中英文翻译文件
```

- **API 层** — 轻量 HTTP 路由，通过 FastAPI `Depends` 实现认证
- **Repos** — 每个模型一个仓库，异步 SQLAlchemy 会话，按请求创建
- **Services** — 流水线编排、调度器、事实系统、通知服务
- **Collectors** — 继承 `BaseCollector` 的平台适配器，返回 `CollectedPost` 数据类
- **Analyzers** — LLM 流水线各阶段，使用 `@observe`（Langfuse）装饰器进行调用追踪
- **LLM 提供商** — 分层模型选择（`fast`、`standard`、`premium`）+ 自动故障转移

## 开源协议

MIT — 详见 [LICENSE](LICENSE)。
