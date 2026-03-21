<div align="center">
  <img src="docs/images/logo.svg" alt="Opportunity Radar" width="360" />
  <p>An open-source LLM pipeline that monitors developer communities, extracts pain points, and delivers personalized opportunity briefings.</p>

  [English](README.md) · [简体中文](README.zh-CN.md)

  [![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
  [![GitHub stars](https://img.shields.io/github/stars/hunterr198/opportunity-radar)](https://github.com/hunterr198/opportunity-radar/stargazers)
  [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/hunterr198/opportunity-radar/pulls)
</div>

<div align="center">
  <img src="docs/images/hero.png" alt="Opportunity Radar" width="800" />
</div>

## What is Opportunity Radar?

Opportunity Radar is a self-hostable platform that continuously scans 20+ developer communities (Reddit, Hacker News, GitHub, Product Hunt, and more), runs collected posts through a 4-stage LLM-powered analysis pipeline, and produces personalized daily briefings highlighting the most relevant opportunities for you. It learns your skills, interests, and preferences over time, so every briefing gets more tailored.

## Features

- 🔍 **Multi-source collection** — 20+ platform adapters including Reddit, Hacker News, GitHub Trending, Product Hunt, Dev.to, V2EX, Stack Overflow, Lobsters, Mastodon, and curated RSS feeds
- 🧠 **4-stage LLM pipeline** — relevance filtering, opportunity clustering, deep analysis with market research, and daily briefing generation
- 📊 **Personalized daily briefings** — automated nightly pipeline with morning email notifications and in-app reports
- 🎯 **Fact-based user profiles** — atomic facts with confidence scoring; opportunities scored against your skills, interests, and preferences
- 📈 **Trend tracking** — track opportunities over time with occurrence counting, score history, and trend snapshots
- ⚡ **Real-time progress** — SSE streaming of pipeline stages to the frontend with live progress updates
- 🌐 **Multi-language** — English and Chinese UI (i18n via i18next)
- 🐳 **Self-hostable** — single `docker compose up` to run the full stack

## Screenshots

<div align="center">
  <img src="docs/images/daily-report.png" alt="Daily Briefing" width="800" />
  <p><em>Daily briefing with personalized opportunity cards</em></p>
</div>

<div align="center">
  <img src="docs/images/pipeline-progress.png" alt="Pipeline Progress" width="800" />
  <p><em>Real-time pipeline progress tracking</em></p>
</div>

## How It Works

```
  Developer Communities          LLM Analysis Pipeline              Personalized Output
 ┌──────────────────┐    ┌──────────────────────────────┐    ┌──────────────────────┐
 │ Reddit, HN, V2EX │    │ Stage 1: Filter (relevance)  │    │ Opportunity Cards    │
 │ GitHub, Dev.to   │───>│ Stage 2: Cluster (grouping)  │───>│ Daily Briefing       │
 │ Product Hunt ... │    │ Stage 3: Deep Analysis       │    │ Trend Tracking       │
 │   (20+ sources)  │    │ Stage 4: Report Generation   │    │                      │
 └──────────────────┘    └──────────────────────────────┘    └──────────────────────┘
```

**Stages 1-2 are shared** — objective filtering and clustering that run once across all posts. **Stages 3-4 are per-user** — personalized scoring, deep analysis, and report generation based on each user's fact profile.

## Quick Start

### Docker (recommended)

1. **Clone the repository**

   ```bash
   git clone https://github.com/hunterr198/opportunity-radar.git
   cd opportunity-radar
   ```

2. **Copy the environment template**

   ```bash
   cp backend/.env.example backend/.env
   ```

3. **Generate a JWT secret**

   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

4. **Edit `backend/.env`** — paste the generated JWT secret into `JWT_SECRET_KEY` and add at least one LLM API key (Qwen, DeepSeek, OpenAI, or Gemini)

5. **Start all services**

   ```bash
   docker compose up -d
   ```

6. **Open the app** at [http://localhost:3000](http://localhost:3000)

Services started: PostgreSQL (5432), Redis (6379), Backend (8000), Frontend (3000).

### Local Development

**Backend:**

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --app-dir src
```

**Frontend:**

```bash
cd frontend
npm install
npm run dev
```

Prerequisites: Python 3.12+, Node.js 20+, PostgreSQL 16, Redis 7.

## Configuration

### Required

| Variable | Description |
|----------|-------------|
| `DATABASE_URL` | PostgreSQL connection string |
| `JWT_SECRET_KEY` | JWT signing secret (generate with `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`) |
| `DEFAULT_LLM_PROVIDER` | Primary LLM provider: `qwen`, `deepseek`, `openai`, or `gemini` |
| One LLM API key | `QWEN_API_KEY`, `DEEPSEEK_API_KEY`, `OPENAI_API_KEY`, or `GEMINI_API_KEY` |

See [`backend/.env.example`](backend/.env.example) for 50+ configuration options including data source API keys, fallback LLM, pipeline tuning, email, OAuth, and scheduling.

## Tech Stack

| Layer | Technology |
|-------|------------|
| Frontend | React 19, TypeScript, Vite 7, Tailwind CSS v4, shadcn/ui |
| Backend | FastAPI, SQLAlchemy (async), PostgreSQL 16, Alembic |
| LLM | OpenAI-compatible provider abstraction (DeepSeek, Qwen, GPT, Gemini) with primary/fallback |
| Cache / Rate Limiting | Redis 7 |
| Observability | Langfuse (LLM call tracing) |
| Deployment | Docker Compose |

## Data Sources

| Platform | Type | Details |
|----------|------|---------|
| Reddit | API | Multiple subreddits |
| Hacker News | API | Front page + new |
| GitHub | API | Trending repos |
| Product Hunt | Scraping | Daily launches |
| Dev.to | API | Top posts |
| V2EX | API | Hot topics |
| Stack Overflow | API | Trending questions |
| Lobsters | RSS | Front page |
| Mastodon | API | Tech instances |
| RSS Feeds | RSS | 21 curated sources (TLDR, SaaStr, TechCrunch, Pragmatic Engineer, etc.) |
| Others | Various | Discourse, Hashnode, EchoJS, Juejin, SSPAI, and more |

## Architecture

```
backend/
├── src/app/
│   ├── api/v1/          # FastAPI routers
│   ├── models/          # SQLAlchemy ORM models
│   ├── repos/           # Repository pattern (async)
│   ├── services/        # Business logic (pipeline, scheduler, facts)
│   ├── collectors/      # 20+ platform adapters
│   ├── analyzers/       # LLM pipeline stages (stage1-4)
│   ├── llm/             # Provider abstraction (base → openai → fallback)
│   └── config.py        # Pydantic Settings
├── alembic/             # Database migrations
└── tests/

frontend/
├── src/
│   ├── pages/           # Route-level components
│   ├── components/      # UI components (shadcn/ui + feature components)
│   ├── api/             # Typed API client and endpoints
│   ├── auth/            # AuthContext + RequireAuth
│   ├── hooks/           # Custom React hooks
│   └── i18n/            # en.ts + zh.ts translations
```

- **API layer** — thin HTTP routers with auth via FastAPI `Depends`
- **Repos** — one per model, async SQLAlchemy sessions, created per-request
- **Services** — pipeline orchestration, scheduler, fact system, notifications
- **Collectors** — platform adapters inheriting `BaseCollector`, returning `CollectedPost` dataclasses
- **Analyzers** — LLM pipeline stages with `@observe` (Langfuse) decorators for tracing
- **LLM providers** — tier-based model selection (`fast`, `standard`, `premium`) with automatic fallback

## License

MIT — see [LICENSE](LICENSE).
