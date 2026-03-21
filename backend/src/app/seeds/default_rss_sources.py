"""Seed script to add default RSS data sources for Chinese content.

Run with: python -m app.seeds.default_rss_sources
"""

import asyncio
import uuid

from sqlalchemy import select

from app.models.database import async_session
from app.models.source import Source


DEFAULT_RSS_SOURCES = [
    {
        "platform": "rss",
        "name": "少数派",
        "identifier": "https://sspai.com/feed",
        "config": {"hot_limit": 30, "language": "zh"},
    },
    {
        "platform": "rss",
        "name": "IT之家",
        "identifier": "https://www.ithome.com/rss/",
        "config": {"hot_limit": 30, "language": "zh"},
    },
    {
        "platform": "rss",
        "name": "36kr",
        "identifier": "36kr/newsflash",
        "config": {"hot_limit": 30, "language": "zh"},
    },
    {
        "platform": "rss",
        "name": "虎嗅",
        "identifier": "huxiu/channel/104",
        "config": {"hot_limit": 30, "language": "zh"},
    },
    {
        "platform": "rss",
        "name": "掘金",
        "identifier": "juejin/trending/all/weekly",
        "config": {"hot_limit": 30, "language": "zh"},
    },
]


async def seed_rss_sources():
    """Add default RSS sources (skips if already exist)."""
    async with async_session() as session:
        added = 0
        for src in DEFAULT_RSS_SOURCES:
            # Check if already exists (global source, user_id=None)
            stmt = select(Source).where(
                Source.platform == src["platform"],
                Source.identifier == src["identifier"],
                Source.user_id.is_(None),
            )
            existing = (await session.execute(stmt)).scalar_one_or_none()
            if existing:
                print(f"  Skip (exists): {src['name']}")
                continue

            session.add(Source(
                id=uuid.uuid4(),
                user_id=None,
                platform=src["platform"],
                name=src["name"],
                identifier=src["identifier"],
                config=src["config"],
                tier=1,
                is_active=True,
            ))
            added += 1
            print(f"  Added: {src['name']}")

        await session.commit()
        print(f"\nDone: {added} new RSS sources added.")


if __name__ == "__main__":
    asyncio.run(seed_rss_sources())
