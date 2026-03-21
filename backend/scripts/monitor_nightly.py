#!/usr/bin/env python3
"""
Nightly Pipeline Monitor
========================
Polls the database to monitor the 03:00 AM nightly pipeline run.
After completion, evaluates content quality and writes a report.

Usage: python scripts/monitor_nightly.py
Output: scripts/nightly_report_YYYY-MM-DD.md
"""

import asyncio
import sys
import os
from datetime import datetime, timezone, timedelta
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import text

DB_URL = "postgresql+asyncpg://songping@localhost:5432/opportunity_radar"
BEIJING_TZ = timezone(timedelta(hours=8))
POLL_INTERVAL = 30  # seconds
REPORT_DIR = Path(__file__).parent
MAX_WAIT_HOURS = 6  # max hours to wait for pipeline to start

from sqlalchemy.pool import NullPool

engine = create_async_engine(DB_URL, poolclass=NullPool)
async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

# ──────────────── Logging ────────────────

log_lines = []

def log(msg: str):
    ts = datetime.now(BEIJING_TZ).strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    log_lines.append(line)


# ──────────────── Database Queries ────────────────

async def get_latest_run(session):
    r = await session.execute(text("""
        SELECT id, status, failed_stage, error_message, error_class,
               started_at, collection_done_at, stage1_done_at, stage2_done_at,
               evidence_done_at, research_done_at, completed_at,
               posts_collected, posts_filtered, clusters_formed,
               source_breakdown
        FROM pipeline_runs ORDER BY started_at DESC LIMIT 1
    """))
    return r.mappings().fetchone()


async def get_user_runs(session, run_id):
    r = await session.execute(text("""
        SELECT id, user_id, status, failed_stage, error_message,
               started_at, stage2_5_done_at, stage2_7_done_at, stage3_done_at, completed_at,
               opportunities_created
        FROM pipeline_user_runs WHERE run_id = :run_id ORDER BY started_at
    """), {"run_id": run_id})
    return r.mappings().fetchall()


async def get_opportunities(session, run_id, user_id):
    r = await session.execute(text("""
        SELECT id, title, one_liner, category, pain_type, relevance_type,
               overall_score, pain_score, market_score, feasibility_score,
               competition_score, timing_score, monetization_score,
               preference_match_score, preference_match_reason,
               matched_fact_ids, trend_direction, occurrence_count,
               evidence_summary, market_size_evidence, competitor_names,
               action_plan, risks, barriers,
               source_posts
        FROM opportunities
        WHERE run_id = :run_id AND user_id = :user_id
        ORDER BY overall_score DESC
    """), {"run_id": str(run_id), "user_id": str(user_id)})
    return r.mappings().fetchall()


async def get_daily_report(session, run_id, user_id):
    r = await session.execute(text("""
        SELECT id, report_date, briefing, status, error_message,
               high_priority_ids, notable_ids, low_priority_ids,
               stats, source_breakdown, funnel_stats,
               started_at, completed_at
        FROM daily_reports
        WHERE run_id = :run_id AND user_id = :user_id
        ORDER BY created_at DESC LIMIT 1
    """), {"run_id": str(run_id), "user_id": str(user_id)})
    return r.mappings().fetchone()


async def get_user_facts(session, user_id):
    r = await session.execute(text("""
        SELECT id, content, category, confidence, evidence_count
        FROM user_facts WHERE user_id = :user_id AND is_active = true
        ORDER BY confidence DESC
    """), {"user_id": str(user_id)})
    return r.mappings().fetchall()


# ──────────────── Phase 1: Wait for Pipeline ────────────────

async def wait_for_new_run():
    """Poll until a new pipeline run starts (status != completed/failed)."""
    log("Waiting for nightly pipeline to start...")

    # Record the latest run ID so we can detect a NEW run
    async with async_session() as s:
        latest = await get_latest_run(s)
        last_known_id = str(latest["id"]) if latest else None

    log(f"Last known run: {last_known_id}")

    start_wait = datetime.now(BEIJING_TZ)
    while True:
        await asyncio.sleep(POLL_INTERVAL)

        elapsed = (datetime.now(BEIJING_TZ) - start_wait).total_seconds() / 3600
        if elapsed > MAX_WAIT_HOURS:
            log(f"ERROR: Waited {MAX_WAIT_HOURS}h, no new pipeline run detected. Aborting.")
            return None

        async with async_session() as s:
            latest = await get_latest_run(s)
            if not latest:
                continue

            current_id = str(latest["id"])
            if current_id != last_known_id:
                log(f"New pipeline run detected! ID: {current_id}, status: {latest['status']}")
                return current_id

        now = datetime.now(BEIJING_TZ)
        if now.minute % 10 == 0 and now.second < POLL_INTERVAL:
            log(f"Still waiting... (Beijing time: {now.strftime('%H:%M')})")


# ──────────────── Phase 2: Monitor Stages ────────────────

async def monitor_run(run_id: str):
    """Monitor pipeline stages until completion or failure."""
    log(f"Monitoring pipeline run: {run_id}")

    stage_log = {}  # stage -> timestamp when detected
    last_status = None
    user_run_logged = set()

    while True:
        await asyncio.sleep(POLL_INTERVAL)

        async with async_session() as s:
            run = await get_latest_run(s)
            if not run or str(run["id"]) != run_id:
                log("WARNING: Run disappeared from latest query")
                continue

            status = run["status"]

            # Log status transitions
            if status != last_status:
                log(f"Stage transition: {last_status} -> {status}")
                stage_log[status] = datetime.now(BEIJING_TZ)
                last_status = status

                # Log metrics at key transitions
                if run["posts_collected"] and "collected" not in stage_log:
                    log(f"  Posts collected: {run['posts_collected']}")
                    stage_log["collected"] = True
                if run["posts_filtered"] and "filtered" not in stage_log:
                    log(f"  Posts filtered: {run['posts_filtered']} (pass rate: {run['posts_filtered']/max(run['posts_collected'],1)*100:.1f}%)")
                    stage_log["filtered"] = True
                if run["clusters_formed"] and "clustered" not in stage_log:
                    log(f"  Clusters formed: {run['clusters_formed']}")
                    stage_log["clustered"] = True

            # Check stage completion timestamps
            for stage_col, label in [
                ("collection_done_at", "Collection"),
                ("stage1_done_at", "Stage 1 (Filter)"),
                ("stage2_done_at", "Stage 2 (Cluster)"),
                ("evidence_done_at", "Evidence Extraction"),
                ("research_done_at", "Market Research"),
            ]:
                val = run[stage_col]
                if val and stage_col not in stage_log:
                    stage_log[stage_col] = val
                    log(f"  {label} completed at {val}")

            # Monitor user runs
            if status in ("completed", "failed") or run["research_done_at"]:
                user_runs = await get_user_runs(s, run_id)
                for ur in user_runs:
                    uid = str(ur["user_id"])
                    ur_status = ur["status"]
                    key = f"{uid}:{ur_status}"
                    if key not in user_run_logged:
                        user_run_logged.add(key)
                        if ur_status == "completed":
                            log(f"  User {uid[:8]}... completed: {ur['opportunities_created']} opportunities")
                        elif ur_status == "failed":
                            log(f"  User {uid[:8]}... FAILED at {ur['failed_stage']}: {(ur['error_message'] or '')[:200]}")
                        else:
                            log(f"  User {uid[:8]}... status: {ur_status}")

            # Terminal states
            if status == "completed":
                started = run["started_at"]
                completed = run["completed_at"]
                duration = (completed - started).total_seconds() / 60 if completed and started else 0
                log(f"Pipeline COMPLETED in {duration:.1f} minutes")
                return run

            if status == "failed":
                log(f"Pipeline FAILED at stage: {run['failed_stage']}")
                log(f"  Error class: {run['error_class']}")
                log(f"  Error: {(run['error_message'] or '')[:500]}")
                return run


# ──────────────── Phase 3: Quality Evaluation ────────────────

async def evaluate_quality(run_id: str):
    """Evaluate the quality of generated content."""
    log("\n" + "="*60)
    log("QUALITY EVALUATION")
    log("="*60)

    async with async_session() as s:
        run = await get_latest_run(s)
        user_runs = await get_user_runs(s, run_id)

        if not user_runs:
            log("No user runs found - nothing to evaluate")
            return {}

        results = {}

        for ur in user_runs:
            user_id = str(ur["user_id"])
            log(f"\n--- Evaluating user: {user_id[:8]}... ---")

            if ur["status"] != "completed":
                log(f"  Skipping - user run status: {ur['status']}")
                continue

            # Get opportunities
            opps = await get_opportunities(s, run_id, user_id)
            report = await get_daily_report(s, run_id, user_id)
            facts = await get_user_facts(s, user_id)

            eval_result = evaluate_opportunities(opps, facts)
            eval_result["report"] = evaluate_report(report, opps)
            eval_result["user_run"] = dict(ur)
            results[user_id] = eval_result

        return results


def evaluate_opportunities(opps, facts):
    """Evaluate opportunity quality."""
    if not opps:
        log("  No opportunities generated!")
        return {"score": 0, "issues": ["No opportunities"]}

    log(f"  Total opportunities: {len(opps)}")

    issues = []
    warnings = []
    good_points = []

    # --- Score Distribution ---
    scores = [float(o["overall_score"]) for o in opps if o["overall_score"] is not None]
    if scores:
        avg_score = sum(scores) / len(scores)
        min_score = min(scores)
        max_score = max(scores)
        log(f"  Score distribution: avg={avg_score:.2f}, min={min_score:.2f}, max={max_score:.2f}")

        if avg_score < 3.0:
            warnings.append(f"Low average score ({avg_score:.2f})")
        if max_score - min_score < 1.0:
            warnings.append(f"Narrow score range ({min_score:.2f}-{max_score:.2f}) - differentiation may be weak")
        if avg_score > 3.5 and max_score > 5.0:
            good_points.append(f"Healthy score distribution (avg={avg_score:.2f})")

    # --- Category Diversity ---
    categories = [o["category"] for o in opps if o["category"]]
    unique_cats = set(categories)
    log(f"  Categories ({len(unique_cats)} unique): {', '.join(sorted(unique_cats))}")
    if len(unique_cats) < 3:
        warnings.append(f"Low category diversity ({len(unique_cats)} categories)")
    else:
        good_points.append(f"Good category diversity ({len(unique_cats)} categories)")

    # --- Relevance Type Distribution ---
    rel_types = {}
    for o in opps:
        rt = o.get("relevance_type") or "unknown"
        rel_types[rt] = rel_types.get(rt, 0) + 1
    log(f"  Relevance types: {rel_types}")
    if rel_types.get("core_match", 0) == 0:
        warnings.append("No core_match opportunities - personalization may be weak")
    if rel_types.get("discovery", 0) > 0:
        good_points.append(f"Includes {rel_types['discovery']} discovery opportunities (serendipity)")

    # --- Content Completeness ---
    empty_fields = {
        "title": 0, "one_liner": 0, "category": 0, "pain_type": 0,
        "evidence_summary": 0, "action_plan": 0, "preference_match_reason": 0
    }
    for o in opps:
        for field in empty_fields:
            val = o.get(field)
            if not val or (isinstance(val, str) and len(val.strip()) < 5):
                empty_fields[field] += 1

    for field, count in empty_fields.items():
        if count > 0:
            pct = count / len(opps) * 100
            if pct > 50:
                issues.append(f"{field} empty/short in {count}/{len(opps)} opportunities ({pct:.0f}%)")
            elif pct > 0:
                warnings.append(f"{field} empty/short in {count}/{len(opps)} opportunities ({pct:.0f}%)")

    complete = sum(1 for f, c in empty_fields.items() if c == 0)
    if complete == len(empty_fields):
        good_points.append("All key fields populated across all opportunities")

    # --- Fact Matching Quality ---
    matched_count = sum(1 for o in opps if o.get("matched_fact_ids") and len(o["matched_fact_ids"]) > 0)
    match_pct = matched_count / len(opps) * 100
    log(f"  Fact-matched: {matched_count}/{len(opps)} ({match_pct:.0f}%)")

    if match_pct < 30:
        warnings.append(f"Low fact matching rate ({match_pct:.0f}%) - personalization underused")
    elif match_pct > 60:
        good_points.append(f"Strong fact matching ({match_pct:.0f}%)")

    # --- Title Quality ---
    title_issues = 0
    for o in opps:
        title = o.get("title") or ""
        if len(title) > 200:
            title_issues += 1
        if title.lower().startswith(("opportunity", "the opportunity", "an opportunity")):
            title_issues += 1
    if title_issues > 0:
        warnings.append(f"{title_issues} titles may have quality issues (too long or generic)")
    else:
        good_points.append("Title quality looks good (concise and specific)")

    # --- Competitor Data ---
    with_competitors = sum(1 for o in opps if o.get("competitor_names") and len(o["competitor_names"]) > 0)
    log(f"  With competitor data: {with_competitors}/{len(opps)}")
    if with_competitors / len(opps) < 0.3:
        warnings.append(f"Low competitor coverage ({with_competitors}/{len(opps)})")

    # --- Action Plan Quality ---
    with_actions = sum(1 for o in opps if o.get("action_plan") and len(str(o["action_plan"])) > 50)
    log(f"  With action plans: {with_actions}/{len(opps)}")
    if with_actions / len(opps) < 0.5:
        warnings.append(f"Many opportunities lack actionable plans ({with_actions}/{len(opps)})")
    else:
        good_points.append(f"Action plans present in {with_actions}/{len(opps)} opportunities")

    # --- Trend & Occurrence ---
    trends = {}
    for o in opps:
        td = o.get("trend_direction") or "unknown"
        trends[td] = trends.get(td, 0) + 1
    log(f"  Trends: {trends}")

    multi_occur = sum(1 for o in opps if (o.get("occurrence_count") or 0) > 1)
    if multi_occur > 0:
        good_points.append(f"{multi_occur} opportunities seen multiple times (validated signals)")

    # --- Sample Top 3 ---
    log("\n  TOP 3 OPPORTUNITIES:")
    for i, o in enumerate(opps[:3]):
        log(f"  #{i+1} [{o.get('overall_score', '?'):.1f}] {o.get('title', 'N/A')}")
        log(f"      Category: {o.get('category', 'N/A')} | Pain: {o.get('pain_type', 'N/A')} | Relevance: {o.get('relevance_type', 'N/A')}")
        if o.get("one_liner"):
            log(f"      {o['one_liner'][:150]}")

    # Log bottom 3 for comparison
    if len(opps) > 3:
        log("\n  BOTTOM 3 OPPORTUNITIES:")
        for i, o in enumerate(opps[-3:]):
            log(f"  #{len(opps)-2+i} [{o.get('overall_score', '?'):.1f}] {o.get('title', 'N/A')}")
            log(f"      Category: {o.get('category', 'N/A')} | Relevance: {o.get('relevance_type', 'N/A')}")

    return {
        "count": len(opps),
        "avg_score": avg_score if scores else 0,
        "categories": len(unique_cats),
        "relevance_types": rel_types,
        "fact_match_pct": match_pct,
        "issues": issues,
        "warnings": warnings,
        "good_points": good_points,
    }


def evaluate_report(report, opps):
    """Evaluate daily report quality."""
    if not report:
        log("\n  REPORT: Not found!")
        return {"status": "missing", "issues": ["No report generated"]}

    log(f"\n  REPORT STATUS: {report['status']}")

    issues = []
    warnings = []
    good_points = []

    if report["status"] != "completed":
        issues.append(f"Report status: {report['status']}")
        if report["error_message"]:
            issues.append(f"Error: {report['error_message'][:300]}")
        return {"status": report["status"], "issues": issues}

    # Briefing quality
    briefing = report.get("briefing") or ""
    log(f"  Briefing length: {len(briefing)} chars")

    if len(briefing) < 200:
        issues.append(f"Briefing too short ({len(briefing)} chars)")
    elif len(briefing) > 5000:
        warnings.append(f"Briefing very long ({len(briefing)} chars)")
    else:
        good_points.append(f"Briefing length appropriate ({len(briefing)} chars)")

    # Priority distribution
    high = len(report.get("high_priority_ids") or [])
    notable = len(report.get("notable_ids") or [])
    low = len(report.get("low_priority_ids") or [])
    total_ranked = high + notable + low

    log(f"  Priority distribution: high={high}, notable={notable}, low={low}")

    if total_ranked == 0:
        issues.append("No opportunities ranked in report")
    elif total_ranked != len(opps):
        warnings.append(f"Ranked {total_ranked} but {len(opps)} opportunities exist")

    if high == 0:
        warnings.append("No high-priority opportunities")
    if high > 10:
        warnings.append(f"Too many high-priority ({high}) - may dilute importance")

    if high > 0 and notable > 0:
        good_points.append(f"Good priority differentiation (high={high}, notable={notable}, low={low})")

    # Funnel stats
    funnel = report.get("funnel_stats")
    if funnel:
        log(f"  Funnel stats: {funnel}")
        good_points.append("Funnel stats present")

    # Report timing
    if report["started_at"] and report["completed_at"]:
        duration = (report["completed_at"] - report["started_at"]).total_seconds()
        log(f"  Report generation time: {duration:.1f}s")
        if duration > 120:
            warnings.append(f"Report took {duration:.0f}s to generate")

    # Briefing preview
    log(f"\n  BRIEFING PREVIEW (first 500 chars):")
    log(f"  {briefing[:500]}")

    return {
        "status": report["status"],
        "briefing_length": len(briefing),
        "high_priority": high,
        "notable": notable,
        "low_priority": low,
        "issues": issues,
        "warnings": warnings,
        "good_points": good_points,
    }


# ──────────────── Phase 4: Generate Report ────────────────

def generate_report(run_data, eval_results):
    """Generate markdown report file."""
    today = datetime.now(BEIJING_TZ).strftime("%Y-%m-%d")
    report_path = REPORT_DIR / f"nightly_report_{today}.md"

    lines = []
    lines.append(f"# Nightly Pipeline Monitor Report — {today}")
    lines.append(f"\nGenerated at: {datetime.now(BEIJING_TZ).strftime('%Y-%m-%d %H:%M:%S')} (Beijing Time)")
    lines.append("")

    # --- Pipeline Execution Summary ---
    lines.append("## 1. Pipeline Execution Summary")
    lines.append("")

    if run_data:
        status = run_data["status"]
        lines.append(f"- **Status**: {status.upper()}")
        lines.append(f"- **Run ID**: `{run_data['id']}`")

        if run_data["started_at"]:
            started_bj = run_data["started_at"].astimezone(BEIJING_TZ) if run_data["started_at"].tzinfo else run_data["started_at"]
            lines.append(f"- **Started**: {started_bj}")
        if run_data["completed_at"]:
            completed_bj = run_data["completed_at"].astimezone(BEIJING_TZ) if run_data["completed_at"].tzinfo else run_data["completed_at"]
            lines.append(f"- **Completed**: {completed_bj}")
            if run_data["started_at"]:
                duration = (run_data["completed_at"] - run_data["started_at"]).total_seconds() / 60
                lines.append(f"- **Duration**: {duration:.1f} minutes")

        lines.append(f"- **Posts Collected**: {run_data['posts_collected']}")
        lines.append(f"- **Posts Filtered (passed)**: {run_data['posts_filtered']}")
        lines.append(f"- **Clusters Formed**: {run_data['clusters_formed']}")

        if run_data["posts_collected"] and run_data["posts_filtered"]:
            rate = run_data["posts_filtered"] / run_data["posts_collected"] * 100
            lines.append(f"- **Filter Pass Rate**: {rate:.1f}%")

        if run_data.get("source_breakdown"):
            lines.append(f"\n### Source Breakdown")
            lines.append("| Source | Posts |")
            lines.append("|--------|-------|")
            sb = run_data["source_breakdown"]
            for src in sorted(sb, key=lambda x: sb[x], reverse=True):
                lines.append(f"| {src} | {sb[src]} |")

        # Stage Timing
        lines.append(f"\n### Stage Timing")
        lines.append("| Stage | Completed At |")
        lines.append("|-------|-------------|")
        for col, label in [
            ("collection_done_at", "Collection"),
            ("stage1_done_at", "Stage 1 (Filter)"),
            ("stage2_done_at", "Stage 2 (Cluster)"),
            ("evidence_done_at", "Evidence Extraction"),
            ("research_done_at", "Market Research"),
            ("completed_at", "All Complete"),
        ]:
            val = run_data.get(col)
            if val:
                val_bj = val.astimezone(BEIJING_TZ) if val.tzinfo else val
                lines.append(f"| {label} | {val_bj.strftime('%H:%M:%S')} |")
            else:
                lines.append(f"| {label} | — |")

        if status == "failed":
            lines.append(f"\n### Failure Details")
            lines.append(f"- **Failed Stage**: {run_data.get('failed_stage', 'N/A')}")
            lines.append(f"- **Error Class**: {run_data.get('error_class', 'N/A')}")
            lines.append(f"- **Error Message**:")
            lines.append(f"```\n{run_data.get('error_message', 'N/A')}\n```")

    lines.append("")

    # --- Quality Evaluation ---
    lines.append("## 2. Content Quality Evaluation")
    lines.append("")

    for user_id, eval_data in eval_results.items():
        lines.append(f"### User: `{user_id[:8]}...`")
        lines.append("")

        ur = eval_data.get("user_run", {})
        if ur:
            lines.append(f"- **User Run Status**: {ur.get('status', 'N/A')}")
            lines.append(f"- **Opportunities Created**: {ur.get('opportunities_created', 0)}")

        # Opportunity evaluation
        lines.append(f"\n#### Opportunities")
        lines.append(f"- **Count**: {eval_data.get('count', 0)}")
        lines.append(f"- **Average Score**: {eval_data.get('avg_score', 0):.2f}")
        lines.append(f"- **Category Diversity**: {eval_data.get('categories', 0)} unique categories")
        lines.append(f"- **Relevance Types**: {eval_data.get('relevance_types', {})}")
        lines.append(f"- **Fact Match Rate**: {eval_data.get('fact_match_pct', 0):.0f}%")

        # Report evaluation
        report_eval = eval_data.get("report", {})
        if report_eval:
            lines.append(f"\n#### Daily Report")
            lines.append(f"- **Status**: {report_eval.get('status', 'N/A')}")
            lines.append(f"- **Briefing Length**: {report_eval.get('briefing_length', 0)} chars")
            lines.append(f"- **Priority Split**: high={report_eval.get('high_priority', 0)}, notable={report_eval.get('notable', 0)}, low={report_eval.get('low_priority', 0)}")

        # Issues & Warnings
        all_issues = eval_data.get("issues", []) + report_eval.get("issues", [])
        all_warnings = eval_data.get("warnings", []) + report_eval.get("warnings", [])
        all_good = eval_data.get("good_points", []) + report_eval.get("good_points", [])

        if all_issues:
            lines.append(f"\n#### Issues (need attention)")
            for issue in all_issues:
                lines.append(f"- ❌ {issue}")

        if all_warnings:
            lines.append(f"\n#### Warnings")
            for w in all_warnings:
                lines.append(f"- ⚠️ {w}")

        if all_good:
            lines.append(f"\n#### Good Points")
            for g in all_good:
                lines.append(f"- ✅ {g}")

        lines.append("")

    # --- Execution Log ---
    lines.append("## 3. Execution Log")
    lines.append("")
    lines.append("```")
    for line in log_lines:
        lines.append(line)
    lines.append("```")

    # --- Overall Assessment ---
    lines.append("")
    lines.append("## 4. Overall Assessment")
    lines.append("")

    total_issues = sum(len(e.get("issues", [])) + len(e.get("report", {}).get("issues", [])) for e in eval_results.values())
    total_warnings = sum(len(e.get("warnings", [])) + len(e.get("report", {}).get("warnings", [])) for e in eval_results.values())

    if run_data and run_data["status"] == "failed":
        lines.append("**🔴 PIPELINE FAILED** — Review failure details above and check backend logs.")
    elif total_issues > 3:
        lines.append(f"**🟡 NEEDS ATTENTION** — {total_issues} issues and {total_warnings} warnings found.")
    elif total_issues > 0:
        lines.append(f"**🟡 MINOR ISSUES** — {total_issues} issue(s) found, but overall pipeline ran successfully.")
    else:
        lines.append(f"**🟢 HEALTHY** — Pipeline completed successfully with {total_warnings} warning(s).")

    content = "\n".join(lines)
    report_path.write_text(content, encoding="utf-8")
    log(f"\nReport saved to: {report_path}")
    return report_path


# ──────────────── Main ────────────────

async def main():
    log("=" * 60)
    log("Nightly Pipeline Monitor Started")
    log(f"Beijing time: {datetime.now(BEIJING_TZ).strftime('%Y-%m-%d %H:%M:%S')}")
    log(f"Waiting for pipeline run (expected at 03:00 AM)...")
    log("=" * 60)

    # Phase 1: Wait for new run
    run_id = await wait_for_new_run()
    if not run_id:
        generate_report(None, {})
        await engine.dispose()
        return

    # Phase 2: Monitor execution
    run_data = await monitor_run(run_id)

    # Phase 3: Evaluate quality (even on failure, check what we got)
    eval_results = await evaluate_quality(run_id)

    # Phase 4: Generate report
    generate_report(run_data, eval_results)

    await engine.dispose()
    log("Monitor complete. Goodbye!")


if __name__ == "__main__":
    asyncio.run(main())
