"""
Reset all pipeline-generated data for a fresh start.

Deletes: raw_posts, opportunities (+ snapshots/embeddings/links),
         daily_reports, pipeline_runs, user_runs, interactions,
         feedback, notes, notifications, translations.

Preserves: users, user_facts, user_preference_profiles, sources.

Usage:
    cd backend && python scripts/reset_pipeline_data.py
"""
import asyncio
import sys

sys.path.insert(0, "src")

from sqlalchemy import text

from app.models.database import async_session

# Tables to truncate, in dependency-safe order.
# TRUNCATE ... CASCADE handles FK deps automatically,
# but listing explicitly for clarity.
TABLES_TO_TRUNCATE = [
    "translations",
    "opportunity_notes",
    "opportunity_feedback",
    "user_interactions",
    "opportunity_links",
    "opportunity_embeddings",
    "opportunity_snapshots",
    "daily_reports",
    "opportunities",
    "pipeline_user_runs",
    "pipeline_runs",
    "raw_posts",
    "notifications",
]

# Tables we keep untouched
PRESERVED_TABLES = [
    "users",
    "user_facts",
    "user_preference_profiles",
    "sources",
    "alembic_version",
]


async def main():
    table_list = ", ".join(TABLES_TO_TRUNCATE)

    print("=" * 60)
    print("Pipeline Data Reset")
    print("=" * 60)
    print()
    print("Will TRUNCATE (delete all rows):")
    for t in TABLES_TO_TRUNCATE:
        print(f"  - {t}")
    print()
    print("Will PRESERVE:")
    for t in PRESERVED_TABLES:
        print(f"  + {t}")
    print()

    confirm = input("Type 'yes' to confirm: ").strip().lower()
    if confirm != "yes":
        print("Aborted.")
        return

    async with async_session() as session:
        # Single TRUNCATE statement is atomic
        await session.execute(
            text(f"TRUNCATE TABLE {table_list} RESTART IDENTITY CASCADE")
        )
        await session.commit()

        # Verify
        print()
        for t in TABLES_TO_TRUNCATE:
            result = await session.execute(text(f"SELECT COUNT(*) FROM {t}"))
            count = result.scalar()
            print(f"  {t}: {count} rows")

    print()
    print("Done! Database is clean and ready for tonight's pipeline run.")


if __name__ == "__main__":
    asyncio.run(main())
