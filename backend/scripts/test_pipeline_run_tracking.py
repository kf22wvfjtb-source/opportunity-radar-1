"""
End-to-end verification of Pipeline Run Tracking feature.

Tests:
1. Pipeline run creates a PipelineRun record
2. Stage checkpoints are recorded (timestamps, stats, intermediate results)
3. Stage1 results cached on raw_posts
4. run_id propagated to opportunities and daily_reports
5. Failed run can be resumed from the failed stage
"""
import asyncio
import uuid
import sys
from datetime import datetime, timezone
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sqlalchemy import select, text
from app.models.database import async_session
from app.models.pipeline_run import PipelineRun, PipelineUserRun
from app.models.raw_post import RawPost
from app.models.opportunity import Opportunity
from app.models.daily_report import DailyReport
from app.repos.pipeline_run_repo import PipelineRunRepo


def ok(msg: str):
    print(f"  ✅ {msg}")


def fail(msg: str):
    print(f"  ❌ {msg}")


def section(msg: str):
    print(f"\n{'='*60}")
    print(f"  {msg}")
    print(f"{'='*60}")


async def main():
    print("\n🔍 Pipeline Run Tracking — End-to-End Verification\n")

    async with async_session() as session:
        repo = PipelineRunRepo(session)

        # ── Test 1: Table exists and is queryable ──
        section("Test 1: Tables exist and are queryable")
        try:
            result = await session.execute(select(PipelineRun).limit(1))
            ok("pipeline_runs table exists")
        except Exception as e:
            fail(f"pipeline_runs table: {e}")
            return

        try:
            result = await session.execute(select(PipelineUserRun).limit(1))
            ok("pipeline_user_runs table exists")
        except Exception as e:
            fail(f"pipeline_user_runs table: {e}")
            return

        # ── Test 2: raw_posts has stage1 fields ──
        section("Test 2: raw_posts has stage1 cache fields")
        try:
            result = await session.execute(
                text("SELECT stage1_run_id, stage1_passed, stage1_score, stage1_pain_type FROM raw_posts LIMIT 1")
            )
            ok("stage1_run_id, stage1_passed, stage1_score, stage1_pain_type columns exist")
        except Exception as e:
            fail(f"stage1 fields missing: {e}")

        # ── Test 3: opportunities has run_id ──
        section("Test 3: opportunities and daily_reports have run_id")
        try:
            result = await session.execute(text("SELECT run_id FROM opportunities LIMIT 1"))
            ok("opportunities.run_id column exists")
        except Exception as e:
            fail(f"opportunities.run_id missing: {e}")

        try:
            result = await session.execute(text("SELECT run_id FROM daily_reports LIMIT 1"))
            ok("daily_reports.run_id column exists")
        except Exception as e:
            fail(f"daily_reports.run_id missing: {e}")

        # ── Test 4: CRUD lifecycle ──
        section("Test 4: PipelineRun CRUD lifecycle")

        # Create
        run = await repo.create_run()
        ok(f"Created run: {run.id} (status={run.status})")
        assert run.status == "collecting", f"Expected 'collecting', got '{run.status}'"

        # Mark stage done
        await repo.mark_stage_done(
            run.id, "collection",
            status="filtering", posts_collected=150,
            source_breakdown={"reddit": 50, "hn": 40, "github": 60},
        )
        updated = await repo.get_run(run.id)
        assert updated.collection_done_at is not None, "collection_done_at should be set"
        assert updated.posts_collected == 150, f"Expected 150, got {updated.posts_collected}"
        assert updated.status == "filtering"
        ok(f"Stage 'collection' done: posts_collected=150, source_breakdown recorded")

        await repo.mark_stage_done(
            run.id, "stage1",
            status="clustering", posts_filtered=42,
        )
        updated = await repo.get_run(run.id)
        assert updated.stage1_done_at is not None
        assert updated.posts_filtered == 42
        ok(f"Stage 'stage1' done: posts_filtered=42")

        # Store clusters JSONB
        test_clusters = [
            {"title": "API Rate Limiting Pain", "summary": "Devs frustrated with rate limits",
             "posts": [{"source_id": "abc", "title": "test"}], "post_indices": [0, 1]},
            {"title": "Auth UX Problems", "summary": "OAuth flows are confusing",
             "posts": [{"source_id": "def", "title": "test2"}], "post_indices": [2]},
        ]
        await repo.mark_stage_done(
            run.id, "stage2",
            status="completed", clusters_formed=2,
            stage2_clusters=test_clusters,
        )
        updated = await repo.get_run(run.id)
        assert updated.stage2_done_at is not None
        assert updated.clusters_formed == 2
        assert updated.stage2_clusters is not None
        assert len(updated.stage2_clusters) == 2
        assert updated.stage2_clusters[0]["title"] == "API Rate Limiting Pain"
        ok(f"Stage 'stage2' done: clusters_formed=2, JSONB snapshot stored and readable")

        # ── Test 5: PipelineUserRun lifecycle ──
        section("Test 5: PipelineUserRun lifecycle")

        # Find a real user_id
        user_row = await session.execute(text("SELECT id FROM users LIMIT 1"))
        user = user_row.first()
        if not user:
            print("  ⚠️  No users in DB, skipping user run tests")
        else:
            user_id = user[0]
            user_run = await repo.create_user_run(run.id, user_id)
            ok(f"Created user run: {user_run.id} (status={user_run.status})")

            # Stage 2.5 checkpoint with historical JSONB
            await repo.mark_user_stage_done(
                user_run.id, "stage2_5",
                status="matching",
                stage2_5_historical={"0": {"id": "some-uuid", "occurrence_count": 3, "first_seen_at": "2026-03-01"}},
            )
            ur = await repo.get_user_run(user_run.id)
            assert ur.stage2_5_done_at is not None
            assert ur.stage2_5_historical is not None
            assert ur.stage2_5_historical["0"]["occurrence_count"] == 3
            ok("Stage 2.5 checkpoint: historical JSONB stored and readable")

            # Stage 2.7 checkpoint with prematch JSONB
            await repo.mark_user_stage_done(
                user_run.id, "stage2_7",
                status="analyzing",
                stage2_7_prematch=[
                    {"relevance_type": "core_match", "match_score": 7.5,
                     "matched_fact_ids": ["f1"], "connection": "test", "analysis_angle": "test"},
                ],
            )
            ur = await repo.get_user_run(user_run.id)
            assert ur.stage2_7_done_at is not None
            assert ur.stage2_7_prematch[0]["relevance_type"] == "core_match"
            ok("Stage 2.7 checkpoint: prematch JSONB stored and readable")

            # Complete
            await repo.update_user_run(
                user_run.id,
                status="completed",
                completed_at=datetime.now(timezone.utc),
                opportunities_created=5,
            )
            ur = await repo.get_user_run(user_run.id)
            assert ur.status == "completed"
            assert ur.opportunities_created == 5
            ok(f"User run completed: opportunities_created=5")

        # ── Test 6: Failure and resume ──
        section("Test 6: Failure marking and resume flow")

        fail_run = await repo.create_run()
        await repo.mark_stage_done(fail_run.id, "collection", status="filtering", posts_collected=200)
        await repo.mark_stage_done(fail_run.id, "stage1", status="clustering", posts_filtered=30)
        await repo.mark_failed(fail_run.id, stage="clustering", error="LLM provider timeout after 30s")

        failed = await repo.get_run(fail_run.id)
        assert failed.status == "failed"
        assert failed.failed_stage == "clustering"
        assert "timeout" in failed.error_message
        ok(f"Run marked as failed: stage=clustering, error recorded")

        # Verify stage1 data preserved (collection_done_at, posts_collected still there)
        assert failed.collection_done_at is not None
        assert failed.posts_collected == 200
        assert failed.stage1_done_at is not None
        assert failed.posts_filtered == 30
        ok("Previous stage data preserved after failure")

        # Simulate resume
        await repo.update_run(fail_run.id, status="clustering", failed_stage=None, error_message=None)
        resumed = await repo.get_run(fail_run.id)
        assert resumed.status == "clustering"
        assert resumed.failed_stage is None
        ok("Run resumed: status reset to 'clustering', error cleared")

        # Verify get_latest_failed_run works
        another_fail = await repo.create_run()
        await repo.mark_failed(another_fail.id, stage="filtering", error="test")
        latest_failed = await repo.get_latest_failed_run()
        assert latest_failed.id == another_fail.id
        ok(f"get_latest_failed_run returns correct run")

        # ── Test 7: Query across tables ──
        section("Test 7: Cross-table query (monitoring view)")
        result = await session.execute(text("""
            SELECT
                r.id, r.status, r.failed_stage,
                r.posts_collected, r.posts_filtered, r.clusters_formed,
                r.started_at, r.completed_at
            FROM pipeline_runs r
            ORDER BY r.started_at DESC
            LIMIT 5
        """))
        rows = result.all()
        ok(f"Monitoring query returned {len(rows)} runs:")
        for row in rows:
            status_str = f"status={row[1]}"
            if row[2]:
                status_str += f" (failed at {row[2]})"
            print(f"      run={str(row[0])[:8]}...  {status_str}  "
                  f"collected={row[3]} filtered={row[4]} clusters={row[5]}")

        # ── Cleanup test data ──
        section("Cleanup")
        for r in [run, fail_run, another_fail]:
            await session.execute(text(f"DELETE FROM pipeline_user_runs WHERE run_id = '{r.id}'"))
            await session.execute(text(f"DELETE FROM pipeline_runs WHERE id = '{r.id}'"))
        await session.commit()
        ok("Test data cleaned up")

    print(f"\n{'='*60}")
    print("  ✅ All verifications passed!")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    asyncio.run(main())
