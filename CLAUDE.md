# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Opportunity Radar is a personalized opportunity discovery platform that collects posts from developer communities (Reddit, HN, V2EX, GitHub, etc.), uses LLM-powered analysis to identify pain points and opportunities, and delivers daily briefings tailored to each user's profile.

## Tech Stack

- **Frontend**: React 19 + TypeScript + Vite 7 + Tailwind CSS v4 + shadcn/ui (Radix primitives)
- **Backend**: FastAPI + SQLAlchemy async + PostgreSQL 16 + Alembic migrations
- **LLM**: OpenAI-compatible provider abstraction supporting DeepSeek, Qwen, GPT, Gemini (primary/fallback pattern)
- **Observability**: Langfuse for LLM call tracing (`@observe` decorators throughout pipeline)
- **Auth**: JWT (access + refresh tokens), bcrypt password hashing
- **i18n**: i18next with `en` and `zh` translations
- **Deployment**: Docker Compose (postgres + backend + nginx-fronted frontend)

## Development Commands

### Backend (from `backend/`)
```bash
# Activate venv
source .venv/bin/activate

# Run dev server
uvicorn app.main:app --reload --app-dir src

# Run all tests
python -m pytest tests/ -v

# Run a single test file
python -m pytest tests/collectors/test_hn_collector.py -v

# Run a single test function
python -m pytest tests/api/test_routes.py::test_health -v

# Run tests with coverage
python -m pytest tests/ --cov=app --cov-report=html

# Database migrations
cd backend && alembic upgrade head          # apply all
cd backend && alembic revision --autogenerate -m "description"  # create new
```

### Frontend (from `frontend/`)
```bash
npm run dev       # Vite dev server (port 5173)
npm run build     # tsc + vite build
npm run lint      # ESLint
npm run preview   # Preview production build
```

### Docker
```bash
docker compose up -d    # Start all services (postgres:5432, backend:8000, frontend:3000)
```

## Architecture

### Analysis Pipeline (Core Business Logic)

The pipeline is the heart of the system, implemented as a 4-stage LLM-powered process with a shared/per-user split:

```
Collectors → Stage 1 (Filter) → Stage 2 (Cluster) → Stage 3 (Deep Analysis) → Stage 4 (Report)
             ─────── shared (objective) ──────────   ────── per-user (personalized) ──────────
```

- **Collectors** (`collectors/`): 10 platform adapters inheriting `BaseCollector`. Each returns `CollectedPost` dataclasses. Keyword filters (EN/ZH) pre-screen posts.
- **Stage 1** (`analyzers/stage1_filter.py`): LLM batch-filters posts for opportunity relevance, assigns `pain_type`.
- **Stage 2** (`analyzers/stage2_cluster.py`): LLM groups filtered posts into opportunity clusters.
- **Stage 3** (`analyzers/stage3_deep_analysis.py`): LLM scores clusters against user's fact-based preference profile, produces personalized opportunity cards.
- **Stage 4** (`analyzers/stage4_report.py`): LLM generates daily briefing narrative from opportunities.

Pipeline orchestration: `services/pipeline.py` (AnalysisPipeline class) with `services/pipeline_factory.py` wiring all dependencies.

### Real-time Progress

The pipeline streams progress to the frontend via SSE (`api/v1/analyze.py`). The `/analyze/stream` endpoint starts or reconnects to a running pipeline, broadcasting `{stage, detail, current, total, items}` events. Heartbeat keepalives prevent SSE timeout.

### User Preference System

Two-layer personalization:
1. **UserFact** model: atomic facts about the user (skills, interests, pain points) with confidence scoring based on `evidence_count` and `last_reinforced_at`.
2. **Narrative summary**: LLM-generated prose summary of user's profile, auto-regenerated when facts change.

Facts are fed into Stage 3 as a ranked profile string with short ID prefixes for back-referencing matched facts on opportunities.

### Backend Layer Structure

```
api/v1/        → FastAPI routers (thin HTTP layer, auth via Depends)
api/deps.py    → Dependency injection for repos and services
auth.py        → JWT creation/verification, password hashing
models/        → SQLAlchemy ORM models (Base in models/database.py)
repos/         → Repository pattern — one per model, async session
services/      → Business logic (pipeline, scheduler, fact system, notifications)
collectors/    → Platform data collection adapters
analyzers/     → LLM-powered pipeline stages
llm/           → Provider abstraction (base.py → openai_provider.py → fallback_provider.py)
config.py      → Pydantic Settings (reads .env)
```

All API routes are versioned under `/api/v1/`. Auth uses `get_current_user_id` dependency (Bearer JWT). SSE endpoints use `get_current_user_id_from_query` (query param `?token=`).

### Frontend Structure

```
pages/         → Route-level components (lazy-loaded)
components/    → Shared + feature components
  ui/          → shadcn/ui primitives
  briefing/    → Daily report card components
  settings/    → Personalization tab components
  landing/     → Marketing page sections
api/           → Axios client (client.ts), typed endpoints (endpoints.ts), types (types.ts)
auth/          → AuthContext + RequireAuth wrapper
hooks/         → Custom hooks (use-mobile, use-theme, use-in-view, use-radar-insights)
i18n/          → en.ts + zh.ts translation files
```

The app uses `AppLayout` (sidebar + main content area) for authenticated routes. Unauthenticated users see the `Landing` page at `/`. Path alias `@/` maps to `frontend/src/`.

### LLM Provider System

All LLM calls go through `LLMProvider.analyze(prompt, model, system_prompt)` where `model` is a tier name: `"fast"`, `"standard"`, or `"premium"`. Each provider maps tiers to actual model IDs. `FallbackProvider` wraps primary+fallback with automatic retry. Configured via `DEFAULT_LLM_PROVIDER` / `FALLBACK_LLM_PROVIDER` env vars.

## Key Conventions

- Backend repos take an `AsyncSession` in their constructor and are created per-request via FastAPI `Depends`.
- All database models inherit from `Base` (in `models/database.py`) and must be imported in `alembic/env.py` for migration autogeneration.
- Frontend API calls go through typed wrappers in `api/endpoints.ts` — never call axios directly from components.
- All user-facing strings should use i18n keys (`useTranslation` hook) with entries in both `en.ts` and `zh.ts`.
- The pipeline uses `@observe` (Langfuse) decorators for LLM tracing — preserve these when modifying pipeline code.
