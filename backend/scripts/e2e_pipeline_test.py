"""
End-to-end pipeline test script.

Runs the full analysis pipeline for a specific user and records:
- Timing for each stage
- Errors encountered
- Post counts and source breakdown
- LLM call costs (via Langfuse if available)
"""
import asyncio
import logging
import sys
import time
import uuid
from datetime import datetime, timezone

# Setup logging to see everything
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("e2e_test")

# Reduce noise from httpx/httpcore
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("hpack").setLevel(logging.WARNING)

USER_ID = uuid.UUID("1fc383a5-a81a-4494-a440-24a56999ee16")  # demo@test.com


class StageTracker:
    """Track timing and events for each pipeline stage."""

    def __init__(self):
        self.stages: dict[str, dict] = {}
        self.current_stage = None
        self.events: list[dict] = []
        self.errors: list[str] = []
        self.start_time = None

    def start(self):
        self.start_time = time.monotonic()

    async def progress_callback(
        self, stage: str, detail: str, current: int = 0, total: int = 0,
        *, items: list[dict] | None = None,
    ):
        now = time.monotonic()
        elapsed = now - self.start_time if self.start_time else 0

        if stage != self.current_stage:
            # Close previous stage
            if self.current_stage and self.current_stage in self.stages:
                self.stages[self.current_stage]["end_time"] = now
                self.stages[self.current_stage]["duration"] = (
                    now - self.stages[self.current_stage]["start_time"]
                )

            # Open new stage
            self.current_stage = stage
            self.stages[stage] = {
                "start_time": now,
                "end_time": None,
                "duration": None,
                "last_detail": detail,
                "max_total": total,
            }
            logger.info(f">>> STAGE: {stage} | {detail}")
        else:
            self.stages[stage]["last_detail"] = detail
            if total > self.stages[stage].get("max_total", 0):
                self.stages[stage]["max_total"] = total

        # Count items by status
        item_summary = ""
        if items:
            done = sum(1 for i in items if i.get("status") == "done")
            active = sum(1 for i in items if i.get("status") == "active")
            failed = sum(1 for i in items if "failed" in str(i.get("meta", "")))
            item_summary = f" [done={done}, active={active}, failed={failed}]"

        logger.info(
            f"  [{elapsed:.1f}s] {stage}: {detail} ({current}/{total}){item_summary}"
        )

        self.events.append({
            "time": elapsed,
            "stage": stage,
            "detail": detail,
            "current": current,
            "total": total,
        })

    def finalize(self):
        now = time.monotonic()
        if self.current_stage and self.current_stage in self.stages:
            s = self.stages[self.current_stage]
            if s["end_time"] is None:
                s["end_time"] = now
                s["duration"] = now - s["start_time"]

    def print_report(self, result: dict):
        total_elapsed = time.monotonic() - self.start_time if self.start_time else 0

        print("\n" + "=" * 70)
        print("  END-TO-END PIPELINE TEST REPORT")
        print("=" * 70)

        print(f"\nTimestamp: {datetime.now(timezone.utc).isoformat()}")
        print(f"User: {USER_ID}")
        print(f"Total Duration: {total_elapsed:.1f}s ({total_elapsed/60:.1f} min)")

        print("\n--- Stage Timings ---")
        for stage_name, info in self.stages.items():
            dur = info.get("duration")
            dur_str = f"{dur:.1f}s" if dur else "N/A"
            print(f"  {stage_name:<15} {dur_str:>10}  | {info.get('last_detail', '')}")

        print("\n--- Pipeline Result ---")
        print(f"  Status:          {result.get('status', 'unknown')}")
        print(f"  Posts scanned:   {result.get('posts_scanned', 'N/A')}")
        print(f"  Posts filtered:  {result.get('posts_filtered', 'N/A')}")
        print(f"  Clusters:        {result.get('clusters', 'N/A')}")
        print(f"  Opportunities:   {result.get('opportunities', 'N/A')}")
        print(f"  Report ID:       {result.get('report_id', 'N/A')}")

        breakdown = result.get("source_breakdown", {})
        if breakdown:
            print("\n--- Source Breakdown ---")
            for platform, count in sorted(breakdown.items(), key=lambda x: -x[1]):
                print(f"  {platform:<20} {count:>5} posts")
            print(f"  {'TOTAL':<20} {sum(breakdown.values()):>5} posts")

        top_opps = result.get("top_opportunities", [])
        if top_opps:
            print("\n--- Top Opportunities ---")
            for i, opp in enumerate(top_opps, 1):
                score = opp.get("overall_score", 0)
                title = opp.get("title", "?")
                category = opp.get("category", "?")
                verdict = opp.get("verdict", "?")
                print(f"  {i}. [{score:.1f}] {title}")
                print(f"     Category: {category} | Verdict: {verdict}")

        if self.errors:
            print("\n--- ERRORS ---")
            for err in self.errors:
                print(f"  !!! {err}")

        print("\n" + "=" * 70)


async def main():
    from app.services.pipeline_factory import create_pipeline

    tracker = StageTracker()

    logger.info(f"Starting E2E pipeline test for user {USER_ID}")
    logger.info(f"Time: {datetime.now(timezone.utc).isoformat()}")

    tracker.start()
    pipeline = await create_pipeline()

    try:
        result = await pipeline.run(
            user_id=USER_ID,
            progress_callback=tracker.progress_callback,
        )
    except Exception as e:
        logger.error(f"Pipeline FAILED with exception: {e}", exc_info=True)
        tracker.errors.append(str(e))
        result = {"status": "error", "error": str(e)}

    tracker.finalize()
    tracker.print_report(result)

    # Close the DB session
    session = pipeline.source_repo.session
    await session.close()


if __name__ == "__main__":
    asyncio.run(main())
