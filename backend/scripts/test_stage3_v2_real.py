"""
Real-data test for the new 3-step Stage 3 pipeline.

Reads existing opportunities + raw posts from the DB, reconstructs clusters,
then runs Stage 3 v2 (Evidence → Research → Synthesis) and prints quality
comparison.

Usage:
    cd backend && source .venv/bin/activate && python scripts/test_stage3_v2_real.py
"""
import asyncio
import json
import sys
import os
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from sqlalchemy import select, func

from app.models.database import async_session
from app.models.opportunity import Opportunity
from app.models.raw_post import RawPost
from app.models.user import User
from app.analyzers.stage2_cluster import OpportunityCluster
from app.analyzers.stage2_7_prematch import ProfilePreMatcher
from app.analyzers.stage3_evidence import EvidenceExtractor
from app.analyzers.stage3_research import MarketResearcher
from app.analyzers.stage3_synthesis import DeepSynthesizer
from app.repos.fact_repo import FactRepo
from app.repos.preference_repo import PreferenceRepo
from app.llm import get_llm_provider


CATEGORY_SECTIONS = {
    "skill": "Skills & Expertise",
    "interest": "Interests & Domains",
    "goal": "Goals & Ambitions",
    "background": "Background & Context",
    "preference": "Preferences & Style",
    "exclusion": "Not Interested In",
}


def _build_profile(facts, stated: str = "") -> str:
    """Build preference profile from facts (simplified pipeline logic)."""
    from datetime import datetime, timezone
    if not facts and not stated:
        return ""
    sorted_facts = sorted(
        facts,
        key=lambda f: FactRepo.compute_confidence(f),
        reverse=True,
    )[:20]
    now = datetime.now(timezone.utc)
    grouped: dict[str, list[str]] = {}
    for f in sorted_facts:
        short_id = str(f.id)[:8]
        meta = f"{f.evidence_count} evidence"
        last = f.last_reinforced_at
        if last and last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        days = (now - last).days if last else 999
        meta += ", recent" if days <= 7 else f", {days}d ago"
        line = f"[{short_id}] {f.fact} ({meta})"
        category = f.category or "interest"
        grouped.setdefault(category, []).append(line)
    sections = []
    if stated and stated.strip():
        sections.append(f"## Self Description\n{stated.strip()}")
    for cat_key, heading in CATEGORY_SECTIONS.items():
        if cat_key in grouped:
            sections.append(f"## {heading}\n" + "\n".join(grouped[cat_key]))
    return "\n\n".join(sections)


def _print_section(title: str):
    print(f"\n{'=' * 70}")
    print(f"  {title}")
    print(f"{'=' * 70}")


def _print_sub(title: str):
    print(f"\n  --- {title} ---")


def _truncate(s: str, n: int = 200) -> str:
    if not s:
        return ""
    return s[:n] + ("..." if len(s) > n else "")


async def main():
    llm = get_llm_provider()

    async with async_session() as session:
        # 1. Find the primary user (most opportunities)
        from sqlalchemy import func as sqlfunc
        user_stmt = (
            select(Opportunity.user_id, sqlfunc.count().label("cnt"))
            .where(Opportunity.source_posts.isnot(None))
            .group_by(Opportunity.user_id)
            .having(Opportunity.user_id.isnot(None))
            .order_by(sqlfunc.count().desc())
            .limit(1)
        )
        top_user_row = (await session.execute(user_stmt)).first()
        if not top_user_row:
            print("ERROR: No user with opportunities found")
            return 1
        user_result = await session.execute(select(User).where(User.id == top_user_row[0]))
        user = user_result.scalar_one_or_none()
        if not user:
            print("ERROR: User not found")
            return 1
        print(f"User: {user.display_name} ({user.email}), lang={user.language}, {top_user_row[1]} opps")

        # 2. Get opportunities with the most raw post matches
        # Find the batch with most matching raw posts
        from sqlalchemy import case
        stmt = (
            select(Opportunity)
            .where(Opportunity.user_id == user.id)
            .where(Opportunity.source_posts.isnot(None))
            .order_by(Opportunity.overall_score.desc())
            .limit(200)
        )
        result = await session.execute(stmt)
        all_opps = list(result.scalars().all())
        if not all_opps:
            print("ERROR: No opportunities found in DB")
            return 1

        # Filter to opps that have matching raw posts
        all_sids = set()
        for o in all_opps:
            if o.source_posts:
                all_sids.update(o.source_posts)
        if all_sids:
            r = await session.execute(
                select(RawPost.source_id).where(RawPost.source_id.in_(list(all_sids)))
            )
            existing_sids = {row for row in r.scalars().all()}
        else:
            existing_sids = set()

        # Keep only opps where at least 1 source_post exists in raw_posts
        batch_opps = [
            o for o in all_opps
            if o.source_posts and any(sid in existing_sids for sid in o.source_posts)
        ]
        # Take top 8 by overall_score
        batch_opps = batch_opps[:8]
        print(f"Found {len(batch_opps)} opportunities with raw post data (top by score)")

        # 3. Reconstruct clusters from source_posts
        all_source_ids = []
        for opp in batch_opps:
            if opp.source_posts:
                all_source_ids.extend(opp.source_posts)
        all_source_ids = list(set(all_source_ids))
        print(f"Total unique source_post IDs: {len(all_source_ids)}")

        # Fetch raw posts by source_id
        if all_source_ids:
            stmt = select(RawPost).where(RawPost.source_id.in_(all_source_ids))
            result = await session.execute(stmt)
            raw_posts = {rp.source_id: rp for rp in result.scalars().all()}
        else:
            raw_posts = {}
        print(f"Found {len(raw_posts)} raw posts in DB")

        # Build clusters
        clusters = []
        for opp in batch_opps:
            posts = []
            for sid in (opp.source_posts or []):
                rp = raw_posts.get(sid)
                if rp:
                    posts.append({
                        "title": rp.title,
                        "content": rp.content or "",
                        "source": rp.source,
                        "community": rp.community,
                        "source_id": rp.source_id,
                        "score": rp.score,
                        "num_comments": rp.num_comments,
                        "url": rp.url or "",
                        "top_comments": rp.top_comments or [],
                        "posted_at": rp.posted_at,
                    })
            if posts:
                clusters.append(OpportunityCluster(
                    title=opp.title,
                    summary=opp.one_liner or opp.pain_description or "",
                    post_indices=list(range(len(posts))),
                    posts=posts,
                ))
        print(f"Reconstructed {len(clusters)} clusters with posts")

        if not clusters:
            print("ERROR: No clusters could be reconstructed (no raw posts found)")
            return 1

        # 4. Get user profile
        fact_repo = FactRepo(session)
        facts = await fact_repo.get_active_facts(user.id)
        pref_repo = PreferenceRepo(session)
        pref = await pref_repo.get_current(user_id=user.id)
        stated = pref.user_stated_profile if pref and pref.user_stated_profile else ""
        preference_profile = _build_profile(facts, stated)
        print(f"User profile: {len(facts)} facts")
        if preference_profile:
            print(f"  Profile preview: {_truncate(preference_profile, 200)}")

        # 5. Run Stage 2.7 pre-matching
        print("\nRunning Stage 2.7 pre-matching...")
        pre_matcher = ProfilePreMatcher(llm=llm)
        prematch_results = await pre_matcher.prematch(clusters, preference_profile)
        # prematch returns list[PreMatchResult] (dataclasses), convert to directive dicts
        personalization_directives = {}
        for i, pm in enumerate(prematch_results):
            personalization_directives[i] = {
                "relevance_type": pm.relevance_type,
                "match_score": pm.match_score,
                "connection": pm.connection,
                "analysis_angle": pm.analysis_angle,
            }
            print(f"  [{i}] {clusters[i].title}: {pm.relevance_type} (score={pm.match_score:.1f})")

        # 6. Run the 3-step Stage 3 v2
        extractor = EvidenceExtractor(llm=llm)
        researcher = MarketResearcher(llm=llm)
        synthesizer = DeepSynthesizer(llm=llm)

        _print_section("Step 1: Evidence Extraction")
        evidence_results = await extractor.extract_all(clusters, concurrency=5)
        for i, ev in enumerate(evidence_results):
            print(f"  [{i}] {clusters[i].title}: "
                  f"{len(ev.get('pain_points', []))} pains, "
                  f"{len(ev.get('user_quotes', []))} quotes, "
                  f"{len(ev.get('mentioned_tools', []))} tools")

        _print_section("Step 2: Market Research (web search)")
        # Top 3 get deep research, rest get basic
        quick_scores = []
        for i, cluster in enumerate(clusters):
            total_upvotes = sum(p.get("score", 0) for p in cluster.posts)
            match_score = personalization_directives.get(i, {}).get("match_score", 5.0)
            qs = total_upvotes * 0.5 + match_score * 10 * 0.5
            quick_scores.append((i, qs))
        quick_scores.sort(key=lambda x: x[1], reverse=True)
        deep_indices = {idx for idx, _ in quick_scores[:3]}

        research_items = [
            {
                "title": c.title,
                "summary": c.summary,
                "evidence": evidence_results[i],
                "is_deep": i in deep_indices,
            }
            for i, c in enumerate(clusters)
        ]
        research_results = await researcher.research_all(research_items, concurrency=3)
        for i, res in enumerate(research_results):
            deep_tag = " [DEEP]" if i in deep_indices else ""
            print(f"  [{i}] {clusters[i].title}{deep_tag}: "
                  f"{len(res.get('competitors', []))} competitors, "
                  f"{len(res.get('open_source_options', []))} OSS")

        _print_section("Step 3: Deep Synthesis")
        now = datetime.now(timezone.utc)
        synthesis_items = []
        for i, cluster in enumerate(clusters):
            # Compute data_signals
            posts = cluster.posts
            total_upvotes = sum(p.get("score", 0) or 0 for p in posts)
            total_comments = sum(p.get("num_comments", 0) or 0 for p in posts)
            platforms = {}
            pay_signal_count = 0
            max_post_score = 0
            age_days = []
            for p in posts:
                src = p.get("source", "unknown")
                platforms[src] = platforms.get(src, 0) + 1
                score = p.get("score", 0) or 0
                if score > max_post_score:
                    max_post_score = score
                posted_at = p.get("posted_at")
                if isinstance(posted_at, datetime):
                    if posted_at.tzinfo is None:
                        posted_at = posted_at.replace(tzinfo=timezone.utc)
                    age_days.append((now - posted_at).total_seconds() / 86400)

            data_signals = {
                "post_count": len(posts),
                "total_upvotes": total_upvotes,
                "total_comments": total_comments,
                "platform_count": len(platforms),
                "platforms": platforms,
                "avg_post_age_days": round(sum(age_days) / len(age_days), 1) if age_days else None,
                "has_willingness_to_pay": pay_signal_count > 0,
                "pay_signal_count": pay_signal_count,
                "max_single_post_score": max_post_score,
            }

            synthesis_items.append({
                "cluster": cluster,
                "evidence": evidence_results[i],
                "research": research_results[i],
                "data_signals": data_signals,
                "preference_profile": preference_profile,
                "language": user.language or "en",
                "personalization_directive": personalization_directives.get(i),
                "history_context": "",
                "trend_direction": "new",
            })

        new_results = await synthesizer.synthesize_all(synthesis_items, concurrency=3)

    # 7. Print quality comparison
    _print_section("QUALITY REVIEW")
    for i, (old_opp, new_opp) in enumerate(zip(batch_opps, new_results)):
        _print_section(f"Opportunity {i+1}: {new_opp.get('title', old_opp.title)}")

        # Basic info
        print(f"  Category: {new_opp.get('category', '?')}")
        print(f"  One-liner: {_truncate(new_opp.get('one_liner', ''), 150)}")
        print(f"  Verdict: {_truncate(new_opp.get('verdict', ''), 150)}")
        print(f"  Confidence: {new_opp.get('confidence_level', '?')}")
        relevance = personalization_directives.get(i, {}).get("relevance_type", "?")
        print(f"  Relevance: {relevance}")

        # Scores comparison
        _print_sub("Scores (OLD → NEW)")
        dims = [
            ("pain", "pain_score"),
            ("market", "market_score"),
            ("competition", "competition_score"),
            ("feasibility", "feasibility_score"),
            ("timing", "timing_score"),
            ("monetization", "monetization_score"),
            ("pref_match", "preference_match_score"),
        ]
        for label, key in dims:
            old_val = getattr(old_opp, key, 0) or 0
            new_val = new_opp.get(key, 0) or 0
            delta = new_val - old_val
            arrow = "↑" if delta > 0 else ("↓" if delta < 0 else "=")
            print(f"    {label:15s}: {old_val:5.1f} → {new_val:5.1f}  {arrow} {abs(delta):+.1f}")
        old_overall = old_opp.overall_score or 0
        new_overall = new_opp.get("overall_score", 0)
        print(f"    {'OVERALL':15s}: {old_overall:5.1f} → {new_overall:5.1f}")

        # Scoring reasoning
        reasoning = new_opp.get("scoring_reasoning")
        if reasoning:
            _print_sub("Scoring Reasoning")
            for dim, reason in reasoning.items():
                print(f"    {dim}: {_truncate(reason, 120)}")

        # User voices
        voices = new_opp.get("user_voices", [])
        if voices:
            _print_sub(f"User Voices ({len(voices)} quotes)")
            for v in voices[:3]:
                q = v.get("quote", "") if isinstance(v, dict) else str(v)
                print(f'    "{_truncate(q, 100)}"')

        # Competitors
        competitors = new_opp.get("competitors", [])
        if competitors:
            _print_sub(f"Competitors ({len(competitors)})")
            for c in competitors[:5]:
                name = c.get("name", "?")
                url = c.get("url", "")
                pricing = c.get("pricing", "?")
                conf = c.get("confidence", "?")
                what = c.get("what_they_do", c.get("description", ""))
                complaints = c.get("user_complaints", c.get("weaknesses", ""))
                gap = c.get("gap", "")
                print(f"    {name} ({pricing}) [{conf}] {url}")
                if what:
                    print(f"      → what: {_truncate(what, 80)}")
                if complaints:
                    print(f"      → complaints: {_truncate(complaints, 80)}")
                if gap:
                    print(f"      → gap: {_truncate(gap, 80)}")

        # Market assessment
        market = new_opp.get("market_assessment", "")
        if market:
            _print_sub("Market Assessment")
            print(f"    {_truncate(market, 300)}")

        # Differentiation
        diff = new_opp.get("differentiation_angle", "")
        if diff:
            _print_sub("Differentiation Angle")
            print(f"    {_truncate(diff, 200)}")

        # Action plan
        plan = new_opp.get("action_plan")
        if plan and isinstance(plan, dict):
            _print_sub("Action Plan (Effectuation)")
            for key in ["bird_in_hand", "first_move", "validation_experiment", "affordable_loss"]:
                val = plan.get(key, "")
                if val:
                    print(f"    {key}: {_truncate(val, 150)}")

        # Key risks & barriers
        risks = new_opp.get("key_risks", "")
        barriers = new_opp.get("barriers", "")
        if risks or barriers:
            _print_sub("Risks & Barriers")
            if risks:
                print(f"    risks: {_truncate(risks, 200)}")
            if barriers:
                print(f"    barriers: {_truncate(barriers, 200)}")

        # Preference match reason
        match_reason = new_opp.get("preference_match_reason", "")
        if match_reason:
            _print_sub("Preference Match Reason")
            print(f"    {_truncate(match_reason, 200)}")

        # TLDR
        tldr = new_opp.get("tldr")
        if tldr:
            _print_sub("TLDR")
            for key in ["pain", "competition", "feasibility", "timing", "action"]:
                val = tldr.get(key, "")
                if val:
                    print(f"    {key}: {_truncate(val, 120)}")

        print()

    # Summary
    _print_section("SUMMARY")
    print(f"  Total opportunities: {len(new_results)}")
    avg_old = sum((o.overall_score or 0) for o in batch_opps) / len(batch_opps) if batch_opps else 0
    avg_new = sum(r.get("overall_score", 0) for r in new_results) / len(new_results) if new_results else 0
    print(f"  Avg overall score:  OLD {avg_old:.1f} → NEW {avg_new:.1f}")

    has_reasoning = sum(1 for r in new_results if r.get("scoring_reasoning"))
    has_action = sum(1 for r in new_results if r.get("action_plan"))
    has_competitors = sum(1 for r in new_results if r.get("competitors"))
    has_confidence = sum(1 for r in new_results if r.get("confidence_level"))
    has_key_risks = sum(1 for r in new_results if r.get("key_risks"))
    has_barriers = sum(1 for r in new_results if r.get("barriers"))
    has_match_reason = sum(1 for r in new_results if r.get("preference_match_reason"))
    has_what_they_do = sum(
        1 for r in new_results
        if any(c.get("what_they_do") for c in r.get("competitors", []))
    )
    has_user_complaints = sum(
        1 for r in new_results
        if any(c.get("user_complaints") for c in r.get("competitors", []))
    )
    has_gap = sum(
        1 for r in new_results
        if any(c.get("gap") for c in r.get("competitors", []))
    )
    print(f"  With scoring_reasoning:    {has_reasoning}/{len(new_results)}")
    print(f"  With action_plan:          {has_action}/{len(new_results)}")
    print(f"  With competitors:          {has_competitors}/{len(new_results)}")
    print(f"  With confidence_level:     {has_confidence}/{len(new_results)}")
    print(f"  With key_risks:            {has_key_risks}/{len(new_results)}")
    print(f"  With barriers:             {has_barriers}/{len(new_results)}")
    print(f"  With preference_match_reason: {has_match_reason}/{len(new_results)}")
    print(f"\n  Competitor field coverage:")
    print(f"    what_they_do:    {has_what_they_do}/{has_competitors} opps")
    print(f"    user_complaints: {has_user_complaints}/{has_competitors} opps")
    print(f"    gap:             {has_gap}/{has_competitors} opps")

    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
