"""Audit all tech-focused data sources: volume, pass rates, sample content."""
import asyncio
from app.config import settings
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text

TECH_PLATFORMS = [
    "github", "devto", "discourse", "lemmy", "lobsters",
    "stackoverflow", "juejin", "v2ex", "rss",
]

async def audit():
    engine = create_async_engine(settings.database_url)
    async with engine.connect() as conn:
        for platform in TECH_PLATFORMS:
            # Get sources
            r = await conn.execute(text(
                "SELECT name, identifier, is_active FROM sources "
                "WHERE platform = :p AND user_id IS NULL "
                "ORDER BY is_active DESC, name"
            ), {"p": platform})
            sources = r.fetchall()

            # Get volume and pass rates by community
            r2 = await conn.execute(text(
                "SELECT community, "
                "count(*) as total, "
                "sum(case when stage1_passed = true then 1 else 0 end) as passed "
                "FROM raw_posts "
                "WHERE source = :p "
                "AND collected_at > now() - interval '7 days' "
                "GROUP BY community "
                "ORDER BY total DESC"
            ), {"p": platform})
            stats = r2.fetchall()

            # Sample passed titles
            r3 = await conn.execute(text(
                "SELECT title, community "
                "FROM raw_posts "
                "WHERE source = :p "
                "AND stage1_passed = true "
                "AND collected_at > now() - interval '7 days' "
                "ORDER BY score DESC NULLS LAST "
                "LIMIT 8"
            ), {"p": platform})
            samples = r3.fetchall()

            # Sample FAILED titles (to see what's being filtered out)
            r4 = await conn.execute(text(
                "SELECT title, community "
                "FROM raw_posts "
                "WHERE source = :p "
                "AND (stage1_passed = false OR stage1_passed IS NULL) "
                "AND collected_at > now() - interval '7 days' "
                "ORDER BY score DESC NULLS LAST "
                "LIMIT 5"
            ), {"p": platform})
            failed_samples = r4.fetchall()

            total_posts = sum(s[1] for s in stats)
            total_passed = sum(s[2] for s in stats)
            pass_rate = round(100.0 * total_passed / total_posts, 1) if total_posts else 0

            print(f"\n{'='*80}")
            print(f"  {platform.upper()} — {len(sources)} sources, "
                  f"{total_posts} posts/7d, {total_passed} passed ({pass_rate}%)")
            print(f"{'='*80}")

            print("\n  Sources:")
            for name, ident, active in sources:
                status = "ON " if active else "OFF"
                print(f"    {status} {name:45s} [{ident}]")

            if stats:
                print(f"\n  Volume by community:")
                for community, total, passed in stats:
                    pr = round(100.0 * passed / total, 1) if total else 0
                    print(f"    {total:5d} posts, {passed:4d} passed ({pr:5.1f}%) | {community}")

            if samples:
                print(f"\n  Top PASSED titles:")
                for title, community in samples:
                    print(f"    + {title[:100]}")

            if failed_samples:
                print(f"\n  Top REJECTED titles:")
                for title, community in failed_samples:
                    print(f"    - {title[:100]}")

    await engine.dispose()

asyncio.run(audit())
