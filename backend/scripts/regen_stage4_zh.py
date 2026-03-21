"""Regenerate Stage 4 briefing in Chinese for today's report.

Usage: cd backend && python scripts/regen_stage4_zh.py
"""
import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from datetime import date

async def main():
    from app.models.database import async_session
    from app.models.opportunity import Opportunity
    from app.models.daily_report import DailyReport
    from app.api.serializers import serialize_opportunity
    from app.analyzers.stage4_report import ReportGenerator
    from app.llm import get_llm_provider
    from sqlalchemy import select
    import uuid

    user_id = uuid.UUID("8cbc0645-ec17-45ce-95e1-eb9f64684757")

    async with async_session() as session:
        # 1. Get today's report
        stmt = select(DailyReport).where(
            DailyReport.user_id == user_id,
            DailyReport.report_date == date.today(),
        )
        result = await session.execute(stmt)
        report = result.scalar_one_or_none()

        if not report:
            print("No report found for today. Trying most recent report...")
            stmt = (
                select(DailyReport)
                .where(DailyReport.user_id == user_id)
                .order_by(DailyReport.report_date.desc())
                .limit(1)
            )
            result = await session.execute(stmt)
            report = result.scalar_one_or_none()

        if not report:
            print("No reports found at all.")
            return

        print(f"Found report: {report.report_date} (id={report.id})")

        # 2. Collect all opportunity IDs from the report
        all_ids = []
        for id_list in [
            report.high_priority_ids or [],
            report.notable_ids or [],
            report.low_priority_ids or [],
        ]:
            all_ids.extend([uuid.UUID(i) for i in id_list if i])

        print(f"Opportunity IDs: {len(all_ids)}")

        if not all_ids:
            print("No opportunities in report.")
            return

        # 3. Load opportunities via ORM
        stmt = select(Opportunity).where(Opportunity.id.in_(all_ids))
        result = await session.execute(stmt)
        opps_orm = result.scalars().all()
        print(f"Loaded {len(opps_orm)} opportunities from DB")

        # 4. Serialize to dicts (same format Stage 4 expects)
        opp_dicts = [serialize_opportunity(o) for o in opps_orm]

        # 5. Build pipeline_stats from report's funnel_stats
        pipeline_stats = {
            "posts_collected": (report.funnel_stats or {}).get("total_posts", 0),
            "platform_count": (report.funnel_stats or {}).get("platform_count", 0),
            "stage1_passed": (report.funnel_stats or {}).get("stage1_passed", 0),
            "clusters_formed": (report.funnel_stats or {}).get("clusters_formed", 0),
            "source_breakdown": report.source_breakdown,
        }

        # 6. Get user narrative
        from app.models.preference import UserPreferenceProfile
        stmt = (
            select(UserPreferenceProfile)
            .where(UserPreferenceProfile.user_id == user_id)
            .order_by(UserPreferenceProfile.generated_at.desc())
            .limit(1)
        )
        result = await session.execute(stmt)
        profile = result.scalar_one_or_none()
        narrative = profile.narrative_summary if profile else None

        # 7. Generate new briefing in Chinese
        llm = get_llm_provider()
        generator = ReportGenerator(llm=llm)

        print("Generating Chinese briefing...")
        report_data = await generator.generate(
            opportunities=opp_dicts,
            pipeline_stats=pipeline_stats,
            user_narrative=narrative,
            language="zh",
        )

        new_briefing = report_data["briefing"]
        print(f"\n--- New Briefing (zh) ---\n{new_briefing}\n---\n")

        # 8. Update in DB
        report.briefing = new_briefing
        await session.commit()
        print("Updated report briefing in database. Reload the page to see it.")


if __name__ == "__main__":
    asyncio.run(main())
