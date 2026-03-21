"""
Full Pipeline Evaluation Script

Runs the complete analysis pipeline for a user with personalized data,
captures detailed metrics for every stage, then queries the database
for the generated opportunities and report to produce a comprehensive
quality evaluation.
"""
import asyncio
import json
import logging
import re
import sys
import time
import uuid
from datetime import datetime, timezone, date

# ── Logging with token capture ──────────────────────────────────────
class TokenCapture(logging.Handler):
    """Captures LLM token usage from log lines."""
    PATTERN = re.compile(
        r"LLM done: model=(?P<model>\S+), tokens=(?P<prompt>\d+)\+(?P<completion>\d+)"
    )
    CALL_PATTERN = re.compile(
        r"LLM call: model=(?P<model>\S+), prompt_len=(?P<len>\d+)"
    )

    def __init__(self):
        super().__init__()
        self.calls: list[dict] = []
        self._pending_model = None

    def emit(self, record):
        msg = record.getMessage()
        m = self.PATTERN.search(msg)
        if m:
            self.calls.append({
                "model": m.group("model"),
                "prompt_tokens": int(m.group("prompt")),
                "completion_tokens": int(m.group("completion")),
                "total_tokens": int(m.group("prompt")) + int(m.group("completion")),
            })


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("evaluation")

token_capture = TokenCapture()
logging.getLogger("app.llm.openai_provider").addHandler(token_capture)

# Reduce noise
for noisy in ("httpx", "httpcore", "hpack", "urllib3", "asyncio"):
    logging.getLogger(noisy).setLevel(logging.WARNING)

# ── Config ──────────────────────────────────────────────────────────
USER_ID = uuid.UUID("1fc383a5-a81a-4494-a440-24a56999ee16")  # demo@test.com


# ── Stage Tracker ───────────────────────────────────────────────────
class StageTracker:
    def __init__(self):
        self.stages: dict[str, dict] = {}
        self.current_stage = None
        self.events: list[dict] = []
        self.errors: list[str] = []
        self.start_time = None
        self._token_idx = 0  # track which token calls belong to which stage

    def start(self):
        self.start_time = time.monotonic()
        self._token_idx = len(token_capture.calls)

    async def progress_callback(
        self, stage: str, detail: str, current: int = 0, total: int = 0,
        *, items: list[dict] | None = None,
    ):
        now = time.monotonic()
        elapsed = now - self.start_time if self.start_time else 0

        if stage != self.current_stage:
            # Close previous stage and snapshot its token usage
            if self.current_stage and self.current_stage in self.stages:
                prev = self.stages[self.current_stage]
                prev["end_time"] = now
                prev["duration"] = now - prev["start_time"]
                new_idx = len(token_capture.calls)
                prev["llm_calls"] = token_capture.calls[prev["_token_start"]:new_idx]
                prev["_token_end"] = new_idx

            self.current_stage = stage
            cur_idx = len(token_capture.calls)
            self.stages[stage] = {
                "start_time": now,
                "end_time": None,
                "duration": None,
                "last_detail": detail,
                "max_total": total,
                "_token_start": cur_idx,
                "_token_end": cur_idx,
                "llm_calls": [],
            }
            logger.info(f">>> STAGE: {stage} | {detail}")
        else:
            self.stages[stage]["last_detail"] = detail
            if total > self.stages[stage].get("max_total", 0):
                self.stages[stage]["max_total"] = total

        item_summary = ""
        if items:
            done = sum(1 for i in items if i.get("status") == "done")
            active = sum(1 for i in items if i.get("status") == "active")
            failed = sum(1 for i in items if "failed" in str(i.get("meta", "")))
            item_summary = f" [done={done}, active={active}, failed={failed}]"

        logger.info(f"  [{elapsed:.1f}s] {stage}: {detail} ({current}/{total}){item_summary}")

        self.events.append({
            "time": round(elapsed, 1),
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
                new_idx = len(token_capture.calls)
                s["llm_calls"] = token_capture.calls[s["_token_start"]:new_idx]
                s["_token_end"] = new_idx


# ── Pricing (CNY per 1M tokens) ────────────────────────────────────
PRICING = {
    # Qwen
    "qwen3.5-flash": {"input": 0.30, "output": 0.60},
    "qwen-plus": {"input": 0.80, "output": 2.00},
    "qwen-max": {"input": 4.00, "output": 12.00},
    "qwen-plus-latest": {"input": 0.80, "output": 2.00},
    # DeepSeek
    "deepseek-chat": {"input": 1.00, "output": 2.00},
    "deepseek-reasoner": {"input": 4.00, "output": 16.00},
    # GPT
    "gpt-4o-mini": {"input": 1.08, "output": 4.32},
    "gpt-4o": {"input": 18.00, "output": 72.00},
    # Gemini
    "gemini-2.0-flash": {"input": 0.70, "output": 2.80},
    "gemini-2.5-pro": {"input": 8.75, "output": 35.00},
    # Embedding
    "text-embedding-v4": {"input": 0.70, "output": 0.0},
}


def calc_cost(calls: list[dict]) -> float:
    """Calculate total cost in CNY from a list of LLM calls."""
    total = 0.0
    for c in calls:
        model = c["model"]
        pricing = PRICING.get(model, {"input": 1.0, "output": 2.0})
        total += (c["prompt_tokens"] / 1_000_000) * pricing["input"]
        total += (c["completion_tokens"] / 1_000_000) * pricing["output"]
    return total


# ── Main ────────────────────────────────────────────────────────────
async def main():
    from app.services.pipeline_factory import create_pipeline
    from app.models.database import async_session
    from sqlalchemy import text

    tracker = StageTracker()

    logger.info(f"=" * 70)
    logger.info(f"  FULL PIPELINE EVALUATION")
    logger.info(f"  User: {USER_ID} (demo@test.com)")
    logger.info(f"  Time: {datetime.now(timezone.utc).isoformat()}")
    logger.info(f"=" * 70)

    # ── Run pipeline ────────────────────────────────────────────────
    tracker.start()
    pipeline = await create_pipeline()

    try:
        result = await pipeline.run(
            user_id=USER_ID,
            progress_callback=tracker.progress_callback,
        )
    except Exception as e:
        logger.error(f"Pipeline FAILED: {e}", exc_info=True)
        tracker.errors.append(str(e))
        result = {"status": "error", "error": str(e)}

    tracker.finalize()
    total_elapsed = time.monotonic() - tracker.start_time

    # Close pipeline session
    session = pipeline.source_repo.session
    await session.close()

    # ── Query database for generated data ───────────────────────────
    async with async_session() as db:
        # Get today's opportunities
        opp_result = await db.execute(text("""
            SELECT id, title, category, overall_score, pain_score, market_score,
                   feasibility_score, timing_score, monetization_score,
                   competition_score, preference_match_score,
                   pain_description, mvp_scope, technical_complexity,
                   user_voices, competitors, action_plan,
                   relevance_type, matched_fact_ids,
                   source_platforms, cross_platform_count, data_signals,
                   occurrence_count, trend_direction,
                   verdict, one_liner, confidence_level,
                   scoring_reasoning, barriers, differentiation_angle,
                   market_assessment, source_posts,
                   created_at
            FROM opportunities
            WHERE user_id = :uid AND created_at >= CURRENT_DATE
            ORDER BY overall_score DESC
        """), {"uid": str(USER_ID)})
        opportunities = [dict(r._mapping) for r in opp_result.fetchall()]

        # Get today's report
        report_result = await db.execute(text("""
            SELECT id, report_date, executive_summary, section_highlights,
                   high_priority_ids, funnel_stats, trend_notes,
                   created_at
            FROM daily_reports
            WHERE user_id = :uid AND report_date = CURRENT_DATE
            ORDER BY created_at DESC LIMIT 1
        """), {"uid": str(USER_ID)})
        report_row = report_result.fetchone()
        report = dict(report_row._mapping) if report_row else None

        # Get user facts for reference
        facts_result = await db.execute(text("""
            SELECT fact, category, source, evidence_count
            FROM user_facts
            WHERE user_id = :uid AND is_active = true
            ORDER BY evidence_count DESC
        """), {"uid": str(USER_ID)})
        user_facts = [dict(r._mapping) for r in facts_result.fetchall()]

        # Get preference profile
        pref_result = await db.execute(text("""
            SELECT narrative_summary, user_stated_profile
            FROM user_preference_profiles
            WHERE user_id = :uid
            ORDER BY version DESC LIMIT 1
        """), {"uid": str(USER_ID)})
        pref_row = pref_result.fetchone()
        preference = dict(pref_row._mapping) if pref_row else None

    # ── Generate Evaluation Report ──────────────────────────────────
    print("\n")
    print("=" * 80)
    print("  COMPREHENSIVE PIPELINE EVALUATION REPORT")
    print("=" * 80)

    # 1. Overview
    print(f"\n{'─' * 80}")
    print("  1. OVERVIEW")
    print(f"{'─' * 80}")
    print(f"  User:             demo@test.com ({USER_ID})")
    print(f"  Run Time:         {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    print(f"  Total Duration:   {total_elapsed:.1f}s ({total_elapsed/60:.1f} min)")
    print(f"  Status:           {result.get('status', 'unknown')}")
    print(f"  Posts Scanned:    {result.get('posts_scanned', 'N/A')}")
    print(f"  Posts Filtered:   {result.get('posts_filtered', 'N/A')}")
    print(f"  Clusters:         {result.get('clusters', 'N/A')}")
    print(f"  Opportunities:    {result.get('opportunities', 'N/A')}")
    print(f"  Report ID:        {result.get('report_id', 'N/A')}")

    # 2. User Profile Summary
    print(f"\n{'─' * 80}")
    print("  2. USER PROFILE (Input)")
    print(f"{'─' * 80}")
    if preference:
        print(f"  Stated: {preference.get('user_stated_profile', 'N/A')[:200]}")
        print(f"  Narrative: {preference.get('narrative_summary', 'N/A')[:300]}")
    print(f"\n  Active Facts ({len(user_facts)}):")
    for f in user_facts:
        print(f"    [{f['category'] or 'none':>12}] {f['fact'][:80]} (evidence={f['evidence_count']})")

    # 3. Stage-by-Stage Analysis
    print(f"\n{'─' * 80}")
    print("  3. STAGE-BY-STAGE ANALYSIS")
    print(f"{'─' * 80}")

    for stage_name, info in tracker.stages.items():
        dur = info.get("duration")
        dur_str = f"{dur:.1f}s" if dur else "N/A"
        calls = info.get("llm_calls", [])
        stage_cost = calc_cost(calls)
        total_prompt = sum(c["prompt_tokens"] for c in calls)
        total_completion = sum(c["completion_tokens"] for c in calls)
        models_used = set(c["model"] for c in calls)

        print(f"\n  [{stage_name}]")
        print(f"    Duration:     {dur_str}")
        print(f"    LLM Calls:    {len(calls)}")
        if calls:
            print(f"    Models:       {', '.join(models_used)}")
            print(f"    Tokens:       {total_prompt:,} prompt + {total_completion:,} completion = {total_prompt + total_completion:,} total")
            print(f"    Cost:         ¥{stage_cost:.4f}")
        print(f"    Last Detail:  {info.get('last_detail', '')[:100]}")

    # 4. Cost Summary
    print(f"\n{'─' * 80}")
    print("  4. COST SUMMARY")
    print(f"{'─' * 80}")

    all_calls = token_capture.calls
    total_cost = calc_cost(all_calls)
    total_prompt_all = sum(c["prompt_tokens"] for c in all_calls)
    total_completion_all = sum(c["completion_tokens"] for c in all_calls)

    print(f"  Total LLM Calls:      {len(all_calls)}")
    print(f"  Total Prompt Tokens:   {total_prompt_all:,}")
    print(f"  Total Completion Tokens: {total_completion_all:,}")
    print(f"  Total Tokens:          {total_prompt_all + total_completion_all:,}")
    print(f"  Total Cost:            ¥{total_cost:.4f} (~${total_cost/7.2:.4f} USD)")

    # Cost by model
    model_costs: dict[str, dict] = {}
    for c in all_calls:
        m = c["model"]
        if m not in model_costs:
            model_costs[m] = {"calls": 0, "prompt": 0, "completion": 0, "cost": 0.0}
        model_costs[m]["calls"] += 1
        model_costs[m]["prompt"] += c["prompt_tokens"]
        model_costs[m]["completion"] += c["completion_tokens"]
        model_costs[m]["cost"] += calc_cost([c])

    print(f"\n  Cost by Model:")
    for m, stats in sorted(model_costs.items(), key=lambda x: -x[1]["cost"]):
        print(f"    {m:<25} {stats['calls']:>3} calls | {stats['prompt']+stats['completion']:>8,} tokens | ¥{stats['cost']:.4f}")

    # Cost by stage
    print(f"\n  Cost by Stage:")
    for stage_name, info in tracker.stages.items():
        calls = info.get("llm_calls", [])
        if calls:
            stage_cost = calc_cost(calls)
            pct = (stage_cost / total_cost * 100) if total_cost > 0 else 0
            print(f"    {stage_name:<25} {len(calls):>3} calls | ¥{stage_cost:.4f} ({pct:.1f}%)")

    # Per-user daily cost projection
    print(f"\n  Daily Cost Per User:   ¥{total_cost:.4f}")
    print(f"  Monthly (30 days):     ¥{total_cost * 30:.2f}")
    for n_users in [10, 100, 1000]:
        monthly = total_cost * 30 * n_users
        print(f"  Monthly ({n_users:>4} users):  ¥{monthly:.2f} (~${monthly/7.2:.2f} USD)")

    # 5. Source Breakdown
    print(f"\n{'─' * 80}")
    print("  5. SOURCE BREAKDOWN")
    print(f"{'─' * 80}")
    breakdown = result.get("source_breakdown", {})
    if breakdown:
        for platform, count in sorted(breakdown.items(), key=lambda x: -x[1]):
            print(f"    {platform:<20} {count:>5} posts")
        print(f"    {'TOTAL':<20} {sum(breakdown.values()):>5} posts")
    else:
        print("    (No source breakdown available)")

    # 6. Opportunity Quality Analysis
    print(f"\n{'─' * 80}")
    print("  6. OPPORTUNITY QUALITY ANALYSIS")
    print(f"{'─' * 80}")
    print(f"  Total Opportunities:   {len(opportunities)}")

    if opportunities:
        scores = [o["overall_score"] for o in opportunities if o["overall_score"]]
        if scores:
            print(f"  Score Range:           {min(scores):.1f} - {max(scores):.1f}")
            print(f"  Average Score:         {sum(scores)/len(scores):.1f}")
            print(f"  Median Score:          {sorted(scores)[len(scores)//2]:.1f}")

        # Score distribution
        high = sum(1 for s in scores if s >= 70)
        mid = sum(1 for s in scores if 50 <= s < 70)
        low = sum(1 for s in scores if s < 50)
        print(f"  Distribution:          High(>=70): {high} | Mid(50-69): {mid} | Low(<50): {low}")

        # Category distribution
        cats = {}
        for o in opportunities:
            cat = o.get("category", "unknown")
            cats[cat] = cats.get(cat, 0) + 1
        print(f"\n  Categories:")
        for cat, cnt in sorted(cats.items(), key=lambda x: -x[1]):
            print(f"    {cat:<30} {cnt}")

        # Relevance type distribution
        rel_types = {}
        for o in opportunities:
            rt = o.get("relevance_type", "unknown")
            rel_types[rt] = rel_types.get(rt, 0) + 1
        print(f"\n  Relevance Types:")
        for rt, cnt in sorted(rel_types.items(), key=lambda x: -x[1]):
            print(f"    {rt:<20} {cnt}")

        # Trend direction distribution
        trends = {}
        for o in opportunities:
            td = o.get("trend_direction", "unknown")
            trends[td] = trends.get(td, 0) + 1
        if any(v for v in trends.values()):
            print(f"\n  Trend Directions:")
            for td, cnt in sorted(trends.items(), key=lambda x: -x[1]):
                print(f"    {td:<20} {cnt}")

        # Dimension score averages
        dims = ["pain_score", "market_score", "feasibility_score", "timing_score",
                "monetization_score", "competition_score", "preference_match_score"]
        print(f"\n  Average Dimension Scores:")
        for dim in dims:
            vals = [o[dim] for o in opportunities if o.get(dim) is not None]
            if vals:
                avg = sum(vals) / len(vals)
                print(f"    {dim:<25} {avg:.1f} (n={len(vals)})")

        # Cross-platform analysis
        cp_counts = [o.get("cross_platform_count", 0) or 0 for o in opportunities]
        multi_platform = sum(1 for c in cp_counts if c > 1)
        print(f"\n  Cross-Platform:")
        print(f"    Multi-platform opportunities: {multi_platform}/{len(opportunities)}")
        if cp_counts:
            print(f"    Max platforms:                {max(cp_counts)}")

        # Fact matching
        matched = sum(1 for o in opportunities if o.get("matched_fact_ids"))
        print(f"\n  Personalization:")
        print(f"    Opportunities with matched facts: {matched}/{len(opportunities)}")

        # Top 10 Opportunities Detail
        print(f"\n  {'─' * 76}")
        print(f"  TOP OPPORTUNITIES (up to 10)")
        print(f"  {'─' * 76}")
        for i, opp in enumerate(opportunities[:10], 1):
            print(f"\n  #{i}. [{opp['overall_score']:.1f}] {opp['title']}")
            print(f"      Category:     {opp.get('category', 'N/A')}")
            print(f"      Relevance:    {opp.get('relevance_type', 'N/A')}")
            print(f"      Complexity:   {opp.get('technical_complexity', 'N/A')}")
            print(f"      Trend:        {opp.get('trend_direction', 'N/A')}")

            # Score breakdown
            score_parts = []
            for dim in dims:
                v = opp.get(dim)
                if v is not None:
                    short = dim.replace("_match_score", "").replace("_score", "")[:5]
                    score_parts.append(f"{short}={v:.0f}")
            if score_parts:
                print(f"      Scores:       {' | '.join(score_parts)}")

            # Pain description
            pd = opp.get("pain_description", "")
            if pd:
                print(f"      Pain:         {str(pd)[:150]}")

            # MVP scope
            mvp = opp.get("mvp_scope", "")
            if mvp:
                print(f"      MVP:          {str(mvp)[:150]}")

            # User voices
            voices = opp.get("user_voices")
            if voices and isinstance(voices, list):
                print(f"      Voices:       {len(voices)} user quotes")
                for v in voices[:2]:
                    if isinstance(v, dict):
                        q = v.get("quote", str(v))[:100]
                    else:
                        q = str(v)[:100]
                    print(f"        - \"{q}\"")

            # Competitors
            comps = opp.get("competitors")
            if comps and isinstance(comps, dict):
                comp_names = list(comps.keys())[:5]
                print(f"      Competitors:  {', '.join(comp_names)}")
            elif comps and isinstance(comps, list):
                comp_names = [c.get("name", str(c)) if isinstance(c, dict) else str(c) for c in comps[:5]]
                print(f"      Competitors:  {', '.join(comp_names)}")

            # Action plan
            ap = opp.get("action_plan")
            if ap:
                if isinstance(ap, dict):
                    steps = ap.get("steps") or ap.get("week1") or ap.get("immediate")
                    if steps:
                        print(f"      Action Plan:  {str(steps)[:150]}")
                    else:
                        print(f"      Action Plan:  {str(ap)[:150]}")
                else:
                    print(f"      Action Plan:  {str(ap)[:150]}")

            # Source platforms
            sp = opp.get("source_platforms")
            if sp:
                print(f"      Sources:      {sp}")

    # 7. Report Quality Analysis
    print(f"\n{'─' * 80}")
    print("  7. DAILY REPORT QUALITY")
    print(f"{'─' * 80}")
    if report:
        print(f"  Report ID:        {report['id']}")
        print(f"  Report Date:      {report['report_date']}")

        summary = report.get("executive_summary", "")
        print(f"  Executive Summary ({len(summary)} chars):")
        if summary:
            # Print first 500 chars
            for line in summary[:500].split('\n'):
                print(f"    {line}")
            if len(summary) > 500:
                print(f"    ... ({len(summary) - 500} more chars)")

        highlights = report.get("section_highlights")
        if highlights:
            print(f"\n  Section Highlights:")
            if isinstance(highlights, list):
                for h in highlights[:5]:
                    print(f"    - {str(h)[:150]}")
            elif isinstance(highlights, dict):
                for k, v in list(highlights.items())[:5]:
                    print(f"    [{k}] {str(v)[:150]}")

        hp_ids = report.get("high_priority_ids")
        print(f"  High Priority IDs: {len(hp_ids) if hp_ids else 0}")

        funnel = report.get("funnel_stats")
        if funnel:
            print(f"  Funnel Stats:     {json.dumps(funnel, ensure_ascii=False)[:200]}")

        trends = report.get("trend_notes")
        if trends:
            print(f"  Trend Notes:")
            if isinstance(trends, list):
                for t in trends[:5]:
                    print(f"    - {str(t)[:150]}")
            elif isinstance(trends, str):
                print(f"    {trends[:300]}")
    else:
        print("  (No report generated for today)")

    # 8. Quality Issues & Observations
    print(f"\n{'─' * 80}")
    print("  8. AUTOMATED QUALITY CHECKS")
    print(f"{'─' * 80}")

    issues = []
    warnings = []

    # Check: pipeline errors
    if tracker.errors:
        for e in tracker.errors:
            issues.append(f"PIPELINE ERROR: {e[:200]}")

    # Check: zero opportunities
    if len(opportunities) == 0:
        issues.append("No opportunities generated - pipeline may have failed silently")

    # Check: all scores are the same (suspicious)
    if opportunities:
        scores = [o["overall_score"] for o in opportunities if o["overall_score"]]
        if scores and max(scores) - min(scores) < 5:
            warnings.append(f"Score range too narrow ({min(scores):.1f}-{max(scores):.1f}) - scoring may lack discrimination")

    # Check: no fact matching
    if opportunities:
        matched = sum(1 for o in opportunities if o.get("matched_fact_ids"))
        if matched == 0:
            warnings.append("No opportunities matched user facts - personalization may not be working")

    # Check: empty fields
    if opportunities:
        empty_pain = sum(1 for o in opportunities if not o.get("pain_description"))
        empty_mvp = sum(1 for o in opportunities if not o.get("mvp_scope"))
        empty_voices = sum(1 for o in opportunities if not o.get("user_voices"))
        empty_competitors = sum(1 for o in opportunities if not o.get("competitors"))
        empty_action = sum(1 for o in opportunities if not o.get("action_plan"))
        n = len(opportunities)
        if empty_pain > n * 0.3:
            warnings.append(f"{empty_pain}/{n} opportunities missing pain_description")
        if empty_mvp > n * 0.3:
            warnings.append(f"{empty_mvp}/{n} opportunities missing mvp_scope")
        if empty_voices > n * 0.3:
            warnings.append(f"{empty_voices}/{n} opportunities missing user_voices")
        if empty_competitors > n * 0.3:
            warnings.append(f"{empty_competitors}/{n} opportunities missing competitors")
        if empty_action > n * 0.3:
            warnings.append(f"{empty_action}/{n} opportunities missing action_plan")

    # Check: no report
    if not report:
        issues.append("No daily report generated")

    # Check: cost sanity
    if total_cost > 5.0:
        warnings.append(f"High cost per run: ¥{total_cost:.2f}")
    elif total_cost < 0.01 and len(all_calls) > 0:
        warnings.append(f"Suspiciously low cost: ¥{total_cost:.4f} - check token capture")

    # Check: pipeline duration
    if total_elapsed > 600:
        warnings.append(f"Pipeline took {total_elapsed/60:.1f} minutes - may be too slow for user experience")

    # Check: no source data
    total_posts = result.get("posts_scanned", 0) or 0
    if total_posts < 50:
        warnings.append(f"Only {total_posts} posts scanned - check collector health")

    # Check: filter rate
    filtered = result.get("posts_filtered", 0) or 0
    if total_posts > 0:
        filter_rate = filtered / total_posts * 100
        if filter_rate < 5:
            warnings.append(f"Very low filter rate ({filter_rate:.1f}%) - Stage 1 may be too strict")
        elif filter_rate > 60:
            warnings.append(f"High filter rate ({filter_rate:.1f}%) - Stage 1 may be too lenient")

    if issues:
        print(f"\n  CRITICAL ISSUES ({len(issues)}):")
        for issue in issues:
            print(f"    [X] {issue}")

    if warnings:
        print(f"\n  WARNINGS ({len(warnings)}):")
        for w in warnings:
            print(f"    [!] {w}")

    if not issues and not warnings:
        print("    All automated checks passed.")

    # 9. Summary
    print(f"\n{'─' * 80}")
    print("  9. EXECUTIVE SUMMARY")
    print(f"{'─' * 80}")
    print(f"  Pipeline Status:       {'SUCCESS' if result.get('status') == 'success' else 'FAILED'}")
    print(f"  Duration:              {total_elapsed:.1f}s ({total_elapsed/60:.1f} min)")
    print(f"  Funnel:                {total_posts} scanned -> {filtered} filtered -> {result.get('clusters', 'N/A')} clusters -> {len(opportunities)} opportunities")
    print(f"  Cost:                  ¥{total_cost:.4f} (~${total_cost/7.2:.4f} USD)")
    print(f"  LLM Calls:             {len(all_calls)}")
    print(f"  Critical Issues:       {len(issues)}")
    print(f"  Warnings:              {len(warnings)}")
    print(f"\n{'=' * 80}")


if __name__ == "__main__":
    asyncio.run(main())
