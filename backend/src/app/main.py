import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

# Configure root logger so all app modules (scheduler, pipeline, etc.)
# have their logs visible regardless of how uvicorn is started.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from app.api.v1 import (
    reports, opportunities, sources, preferences, analyze, stats, trends,
    auth, me, schedule, facts, onboarding, notifications, admin_sources,
    interactions, admin_pipeline, admin_users, admin_data, admin_invite_codes,
    feedback_submission,
)
from app.redis import close_redis
from app.services.scheduler import init_scheduler, shutdown_scheduler

# Rate limiter (in-memory, sufficient for single-instance early stage)
limiter = Limiter(key_func=get_remote_address)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_scheduler()
    yield
    await close_redis()
    shutdown_scheduler()


app = FastAPI(title="OpportunityRadar", version="0.1.0", lifespan=lifespan)
app.state.limiter = limiter


async def _rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=429,
        content={"detail": "Too many requests. Please try again later."},
    )

app.add_exception_handler(RateLimitExceeded, _rate_limit_handler)

from app.config import settings  # noqa: E402

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

# Register API v1 routers
app.include_router(auth.router, prefix="/api/v1")
app.include_router(reports.router, prefix="/api/v1")
app.include_router(opportunities.router, prefix="/api/v1")
app.include_router(sources.router, prefix="/api/v1")
app.include_router(preferences.router, prefix="/api/v1")
app.include_router(analyze.router, prefix="/api/v1")
app.include_router(stats.router, prefix="/api/v1")
app.include_router(trends.router, prefix="/api/v1")
app.include_router(me.router, prefix="/api/v1")
app.include_router(schedule.router, prefix="/api/v1")
app.include_router(facts.router, prefix="/api/v1")
app.include_router(onboarding.router, prefix="/api/v1")
app.include_router(notifications.router, prefix="/api/v1")
app.include_router(admin_sources.router, prefix="/api/v1")
app.include_router(interactions.router, prefix="/api/v1")
app.include_router(admin_pipeline.router, prefix="/api/v1")
app.include_router(admin_users.router, prefix="/api/v1")
app.include_router(admin_data.router, prefix="/api/v1")
app.include_router(admin_invite_codes.router, prefix="/api/v1")
app.include_router(feedback_submission.router, prefix="/api/v1")


@app.get("/health")
async def health():
    return {"status": "ok"}
