"""
Real end-to-end test: run the actual pipeline and verify run tracking works.

1. Trigger pipeline for a real user
2. Monitor pipeline_runs table during execution
3. After completion, verify all tracking data is present
"""
import asyncio
import uuid
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sqlalchemy import select, text, func
from app.models.database import async_session
from app.models.pipeline_run import PipelineRun, PipelineUserRun
from app.models.raw_post import RawPost
from app.models.opportunity import Opportunity
from app.models.daily_report import DailyReport
from app.services.pipeline_factory import run_pipeline_for_user

USER_ID = uuid.UUID("8cbc0645-ec17-45ce-95e1-eb9f64684757")


def ok(msg):
    print(f"  ✅ {msg}")


def fail(msg):
    print(f"  ❌ {msg}")


def section(msg):
    print(f"\n{'─'*60}")
    print(f"  {msg}")
    print(f"{'─'*60}")


async def main():
    print("\n🚀 Real Pipeline Run — Tracking Verification\n")

    # Record state before run
    async with async_session() as session:
        before_runs = (await session.execute(
            select(func.count()).select_from(PipelineRun)
        )).scalar()
        before_opps = (await session.execute(
            select(func.count()).select_from(Opportunity).where(Opportunity.user_id == USER_ID)
        )).scalar()
        print(f"  Before: {before_runs} pipeline_runs, {before_opps} opportunities for user")

    # ── Run the real pipeline ──
    section("Running real pipeline (this may take a few minutes)")

    async def progress(stage, detail, current=0, total=0, **kwargs):
        print(f"    [{stage}] {detail} ({current}/{total})")

    try:
        result = await run_pipeline_for_user(
            USER_ID, progress_callback=progress
        )
        print(f"\n  Pipeline result: status={result.get('status')}")
        print(f"    posts_scanned={result.get('posts_scanned')}")
        print(f"    posts_filtered={result.get('posts_filtered')}")
        print(f"    clusters={result.get('clusters')}")
        print(f"    opportunities={result.get('opportunities')}")
        print(f"    report_id={result.get('report_id')}")
    except Exception as e:
        print(f"\n  Pipeline failed with: {e}")
        print("  (This is OK — we can still check if failure was tracked)")

    # ── Verify tracking data ──
    async with async_session() as session:

        section("1. Check PipelineRun was created")
        latest_run = (await session.execute(
            select(PipelineRun).order_by(PipelineRun.started_at.desc()).limit(1)
        )).scalar_one_or_none()

        if not latest_run:
            fail("No PipelineRun found!")
            return

        ok(f"PipelineRun created: id={latest_run.id}")
        print(f"      status={latest_run.status}")
        print(f"      started_at={latest_run.started_at}")
        print(f"      posts_collected={latest_run.posts_collected}")
        print(f"      posts_filtered={latest_run.posts_filtered}")
        print(f"      clusters_formed={latest_run.clusters_formed}")

        section("2. Check stage timestamps")
        if latest_run.collection_done_at:
            ok(f"collection_done_at = {latest_run.collection_done_at}")
        else:
            fail("collection_done_at is None")

        if latest_run.stage1_done_at:
            ok(f"stage1_done_at = {latest_run.stage1_done_at}")
        else:
            fail("stage1_done_at is None (stage1 may not have completed)")

        if latest_run.stage2_done_at:
            ok(f"stage2_done_at = {latest_run.stage2_done_at}")
        else:
            fail("stage2_done_at is None (stage2 may not have completed)")

        if latest_run.completed_at:
            ok(f"completed_at = {latest_run.completed_at}")

        section("3. Check source_breakdown JSONB")
        if latest_run.source_breakdown:
            ok(f"source_breakdown has {len(latest_run.source_breakdown)} platforms")
            for platform, count in sorted(latest_run.source_breakdown.items(), key=lambda x: -x[1])[:5]:
                print(f"      {platform}: {count} posts")
        else:
            fail("source_breakdown is None")

        section("4. Check stage2_clusters JSONB snapshot")
        if latest_run.stage2_clusters:
            ok(f"stage2_clusters has {len(latest_run.stage2_clusters)} clusters")
            for c in latest_run.stage2_clusters[:3]:
                print(f"      - {c.get('title', '?')} ({len(c.get('posts', []))} posts)")
        else:
            if latest_run.status == "failed" and latest_run.failed_stage in ("collecting", "filtering"):
                print("      (expected: pipeline failed before stage2)")
            else:
                fail("stage2_clusters is None")

        section("5. Check stage1 results cached on raw_posts")
        cached = (await session.execute(
            select(func.count()).select_from(RawPost).where(
                RawPost.stage1_run_id == latest_run.id
            )
        )).scalar()
        passed = (await session.execute(
            select(func.count()).select_from(RawPost).where(
                RawPost.stage1_run_id == latest_run.id,
                RawPost.stage1_passed == True  # noqa
            )
        )).scalar()
        if cached > 0:
            ok(f"{cached} posts evaluated, {passed} passed stage1")
        else:
            fail("No raw_posts have stage1_run_id set")

        section("6. Check PipelineUserRun")
        user_run = (await session.execute(
            select(PipelineUserRun).where(
                PipelineUserRun.run_id == latest_run.id,
                PipelineUserRun.user_id == USER_ID,
            )
        )).scalar_one_or_none()

        if user_run:
            ok(f"PipelineUserRun created: id={user_run.id}")
            print(f"      status={user_run.status}")
            print(f"      opportunities_created={user_run.opportunities_created}")
            if user_run.stage2_5_done_at:
                ok(f"stage2_5_done_at = {user_run.stage2_5_done_at}")
            if user_run.stage2_7_done_at:
                ok(f"stage2_7_done_at = {user_run.stage2_7_done_at}")
            if user_run.stage3_done_at:
                ok(f"stage3_done_at = {user_run.stage3_done_at}")
            if user_run.completed_at:
                ok(f"completed_at = {user_run.completed_at}")
            if user_run.stage2_5_historical:
                ok(f"stage2_5_historical has {len(user_run.stage2_5_historical)} entries")
            if user_run.stage2_7_prematch:
                ok(f"stage2_7_prematch has {len(user_run.stage2_7_prematch)} entries")
            if user_run.failed_stage:
                fail(f"User run failed at stage: {user_run.failed_stage}")
                print(f"      error: {user_run.error_message[:200] if user_run.error_message else 'none'}")
        else:
            fail("No PipelineUserRun found for this run+user")

        section("7. Check run_id on opportunities")
        opps_with_run = (await session.execute(
            select(func.count()).select_from(Opportunity).where(
                Opportunity.run_id == latest_run.id,
                Opportunity.user_id == USER_ID,
            )
        )).scalar()
        if opps_with_run > 0:
            ok(f"{opps_with_run} opportunities have run_id set")
        else:
            if latest_run.status == "failed":
                print("      (expected: pipeline failed before creating opportunities)")
            else:
                fail("No opportunities have run_id set")

        section("8. Check run_id on daily_reports")
        reports_with_run = (await session.execute(
            select(func.count()).select_from(DailyReport).where(
                DailyReport.run_id == latest_run.id,
                DailyReport.user_id == USER_ID,
            )
        )).scalar()
        if reports_with_run > 0:
            ok(f"{reports_with_run} daily_report has run_id set")
        else:
            if latest_run.status == "failed":
                print("      (expected: pipeline failed before creating report)")
            else:
                fail("No daily_reports have run_id set")

        section("9. If failed — check failure tracking")
        if latest_run.status == "failed":
            ok(f"Failed stage recorded: {latest_run.failed_stage}")
            ok(f"Error message: {latest_run.error_message[:200] if latest_run.error_message else 'none'}")
            print(f"\n  💡 You can resume this run with run_id={latest_run.id}")
        elif latest_run.status == "completed":
            ok("Pipeline completed successfully — all tracking verified!")

    print(f"\n{'═'*60}")
    print(f"  Done!")
    print(f"{'═'*60}\n")


if __name__ == "__main__":
    asyncio.run(main())
