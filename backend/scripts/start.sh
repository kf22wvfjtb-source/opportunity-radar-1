#!/bin/bash
set -e

cd /app

# Check if this is a fresh database (no alembic_version table)
echo "Checking database state..."
FRESH_DB=$(PYTHONPATH=src python -c "
import asyncio
from app.models.database import engine
from sqlalchemy import text, inspect

async def check():
    async with engine.connect() as conn:
        result = await conn.execute(text(
            \"SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'alembic_version')\"
        ))
        has_alembic = result.scalar()
        if has_alembic:
            result2 = await conn.execute(text('SELECT count(*) FROM alembic_version'))
            count = result2.scalar()
            print('existing' if count > 0 else 'fresh')
        else:
            print('fresh')
    await engine.dispose()

asyncio.run(check())
" 2>/dev/null || echo "fresh")

if [ "$FRESH_DB" = "fresh" ]; then
    echo "Fresh database detected. Creating schema from models..."
    PYTHONPATH=src python -c "
import asyncio
from app.models.database import engine, Base
from sqlalchemy import text
# Import all models so they register with Base
from app.models import user, raw_post, source, opportunity, daily_report, feedback
from app.models import opportunity_link, preference, user_fact, notification
from app.models import pipeline_run, user_interaction, opportunity_embedding, opportunity_snapshot
from app.models import translation, opportunity_note, xhs_draft

async def create_all():
    async with engine.begin() as conn:
        await conn.execute(text('CREATE EXTENSION IF NOT EXISTS vector'))
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()
    print('Schema created successfully.')

asyncio.run(create_all())
"
    echo "Stamping alembic to head..."
    PYTHONPATH=src alembic stamp head
else
    echo "Existing database. Running migrations..."
    PYTHONPATH=src alembic upgrade head
fi

# Seed default data
echo "Seeding default data..."
PYTHONPATH=src python -c "
import asyncio
from app.services.seed import seed_sources
asyncio.run(seed_sources())
"

# Start the application
echo "Starting OpportunityRadar..."
PYTHONPATH=src uvicorn app.main:app --host 0.0.0.0 --port 8000
