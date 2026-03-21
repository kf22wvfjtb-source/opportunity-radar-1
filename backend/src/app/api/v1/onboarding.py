import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_fact_repo, get_report_repo, get_opportunity_repo
from app.auth import get_current_user_id
from app.models.database import get_db
from app.repos.fact_repo import FactRepo
from app.repos.report_repo import ReportRepo
from app.repos.opportunity_repo import OpportunityRepo
from app.repos.user_repo import UserRepo

router = APIRouter(prefix="/onboarding", tags=["onboarding"])


class OnboardingAnswers(BaseModel):
    situation: str       # "solo_dev" | "founder" | "employed" | "curious"
    goal: str | None = None
    interests: list[str] # ["devtools", "productivity", "ai_app", ...]
    freetext: str | None = None


SITUATION_MAP = {
    "en": {
        "solo_dev": "User is a solo developer looking for side project opportunities",
        "founder": "User is a full-time founder exploring product directions",
        "employed": "User is employed and looking for side income opportunities",
        "curious": "User is exploring the space out of curiosity, no specific commitment yet",
        "student": "User is a student exploring the tech opportunity space",
    },
    "zh": {
        "solo_dev": "用户是独立开发者，寻找副业项目机会",
        "founder": "用户是创业者，正在探索产品方向和市场机会",
        "employed": "用户是在职开发者，寻找额外收入来源",
        "curious": "用户在随便看看，暂时没有具体计划",
        "student": "用户是学生，探索技术领域的创业机会",
    },
}

GOAL_MAP = {
    "en": {
        "build_fast": "User wants to quickly build and ship small projects",
        "think_big": "User wants to build a sustainable business with growth potential",
        "explore": "User is in exploration mode, open to discovering opportunities",
    },
    "zh": {
        "build_fast": "用户想找能快速做出来的小项目",
        "think_big": "用户想发现值得全力投入的大机会",
        "explore": "用户处于探索阶段，想了解市场痛点和灵感",
    },
}

INTEREST_MAP = {
    "en": {
        "consumer_lifestyle": "consumer and lifestyle products",
        "food_hospitality": "food, dining, and hospitality",
        "family_parenting": "family, parenting, and childcare",
        "travel": "travel and local exploration",
        "health_wellness": "health and wellness",
        "social_community": "social and community platforms",
        "local_business": "local business and services",
        "creator_economy": "creator economy and freelancing",
        "education": "education and learning",
        "fintech": "finance and money management",
        "productivity": "productivity tools",
        "ai_app": "AI applications",
        "saas": "SaaS products",
        "mobile_app": "mobile apps",
        "devtools": "developer tools",
        "automation": "automation tools",
    },
    "zh": {
        "consumer_lifestyle": "日常消费与生活",
        "food_hospitality": "餐饮美食",
        "family_parenting": "家庭与育儿",
        "travel": "旅行出行",
        "health_wellness": "健康与养生",
        "social_community": "社交与社区",
        "local_business": "本地商业服务",
        "creator_economy": "创作者经济",
        "education": "教育学习",
        "fintech": "金融理财",
        "productivity": "效率工具",
        "ai_app": "AI 应用",
        "saas": "SaaS 产品",
        "mobile_app": "移动应用",
        "devtools": "开发者工具",
        "automation": "自动化工具",
    },
}


@router.post("/complete")
async def complete_onboarding(
    body: OnboardingAnswers,
    user_id: uuid.UUID = Depends(get_current_user_id),
    fact_repo: FactRepo = Depends(get_fact_repo),
    report_repo: ReportRepo = Depends(get_report_repo),
    opportunity_repo: OpportunityRepo = Depends(get_opportunity_repo),
    db: AsyncSession = Depends(get_db),
):
    """Convert onboarding answers into initial user facts and assign public report."""
    # Determine user language for fact text
    user_repo = UserRepo(db)
    user = await user_repo.get_by_id(user_id)
    lang = user.language if user and user.language in ("en", "zh") else "zh"

    situation_map = SITUATION_MAP[lang]
    goal_map = GOAL_MAP[lang]
    interest_map = INTEREST_MAP[lang]

    facts_data = []

    # Situation fact → background
    situation_text = situation_map.get(body.situation)
    if situation_text:
        facts_data.append({
            "user_id": user_id,
            "fact": situation_text,
            "source": "onboarding",
            "category": "background",
        })

    # Goal fact → goal
    goal_text = goal_map.get(body.goal) if body.goal else None
    if goal_text:
        facts_data.append({
            "user_id": user_id,
            "fact": goal_text,
            "source": "onboarding",
            "category": "goal",
        })

    # Interest facts → interest
    if body.interests and "open_to_anything" not in body.interests:
        interest_names = [interest_map.get(i, i) for i in body.interests if i in interest_map]
        if interest_names:
            prefix = "用户感兴趣的领域：" if lang == "zh" else "User is interested in "
            joiner = "、" if lang == "zh" else ", "
            facts_data.append({
                "user_id": user_id,
                "fact": f"{prefix}{joiner.join(interest_names)}",
                "source": "onboarding",
                "category": "interest",
            })

    # Free text fact
    if body.freetext and body.freetext.strip():
        facts_data.append({
            "user_id": user_id,
            "fact": body.freetext.strip(),
            "source": "stated",
        })

    created = await fact_repo.create_many(facts_data) if facts_data else []

    # Always mark onboarding as completed (even if user skipped and created no facts)
    await user_repo.update(user_id, onboarding_completed_at=datetime.now(timezone.utc))

    # Copy latest public report + opportunities as user's first personal data
    try:
        public_report = await report_repo.get_latest_public_report(language=lang)
        if not public_report:
            # Fallback: try any language if user's preferred language not available
            public_report = await report_repo.get_latest_public_report()
        if public_report:
            # Collect all opportunity IDs from the public report
            all_public_ids = []
            for id_list in (public_report.high_priority_ids, public_report.notable_ids, public_report.low_priority_ids):
                if id_list:
                    all_public_ids.extend(uuid.UUID(oid) for oid in id_list if oid)

            # Fetch and copy public opportunities with user's user_id
            id_remap: dict[str, str] = {}  # old_id -> new_id
            if all_public_ids:
                from app.models.opportunity import Opportunity
                from sqlalchemy import select
                stmt = select(Opportunity).where(
                    Opportunity.id.in_(all_public_ids),
                    Opportunity.user_id.is_(None),  # only copy public opportunities
                )
                result = await db.execute(stmt)
                public_opps = list(result.scalars().all())
                copies = []
                for opp in public_opps:
                    new_id = uuid.uuid4()
                    id_remap[str(opp.id)] = str(new_id)
                    copy = Opportunity(
                        id=new_id,
                        user_id=user_id,
                        run_id=opp.run_id,
                        title=opp.title,
                        one_liner=opp.one_liner,
                        category=opp.category,
                        pain_description=opp.pain_description,
                        user_voices=opp.user_voices,
                        pain_frequency=opp.pain_frequency,
                        pain_severity=opp.pain_severity,
                        demand_evidence=opp.demand_evidence,
                        target_user=opp.target_user,
                        market_size_hint=opp.market_size_hint,
                        willingness_to_pay=opp.willingness_to_pay,
                        competitors=opp.competitors,
                        competitive_landscape=opp.competitive_landscape,
                        moat_possibility=opp.moat_possibility,
                        technical_complexity=opp.technical_complexity,
                        suggested_approach=opp.suggested_approach,
                        mvp_scope=opp.mvp_scope,
                        estimated_effort=opp.estimated_effort,
                        key_risks=opp.key_risks,
                        monetization_model=opp.monetization_model,
                        monetization_strategy=opp.monetization_strategy,
                        pricing_reference=opp.pricing_reference,
                        revenue_potential=opp.revenue_potential,
                        pain_score=opp.pain_score,
                        market_score=opp.market_score,
                        feasibility_score=opp.feasibility_score,
                        competition_score=opp.competition_score,
                        timing_score=opp.timing_score,
                        monetization_score=opp.monetization_score,
                        scoring_reasoning=opp.scoring_reasoning,
                        action_plan=opp.action_plan,
                        barriers=opp.barriers,
                        differentiation_angle=opp.differentiation_angle,
                        market_assessment=opp.market_assessment,
                        confidence_level=opp.confidence_level,
                        preference_match_score=opp.preference_match_score,
                        preference_match_reason=opp.preference_match_reason,
                        relevance_type=opp.relevance_type,
                        overall_score=opp.overall_score,
                        verdict=opp.verdict,
                        signal_hook=opp.signal_hook,
                        tldr=opp.tldr,
                        pain_type=opp.pain_type,
                        first_seen_at=opp.first_seen_at,
                        last_seen_at=opp.last_seen_at,
                        occurrence_count=opp.occurrence_count,
                        trend_direction=opp.trend_direction,
                        source_platforms=opp.source_platforms,
                        cross_platform_count=opp.cross_platform_count,
                        source_posts=opp.source_posts,
                        analyzed_at=opp.analyzed_at,
                        data_signals=opp.data_signals,
                    )
                    copies.append(copy)
                if copies:
                    db.add_all(copies)

            # Remap IDs in report
            def _remap_ids(id_list):
                if not id_list:
                    return id_list
                return [id_remap.get(oid, oid) for oid in id_list]

            from app.models.daily_report import DailyReport
            user_report = DailyReport(
                user_id=user_id,
                run_id=public_report.run_id,
                report_date=public_report.report_date,
                briefing=public_report.briefing,
                high_priority_ids=_remap_ids(public_report.high_priority_ids),
                notable_ids=_remap_ids(public_report.notable_ids),
                low_priority_ids=_remap_ids(public_report.low_priority_ids),
                stats=public_report.stats,
                source_breakdown=public_report.source_breakdown,
                funnel_stats=public_report.funnel_stats,
                trigger_type="onboarding",
                started_at=public_report.started_at,
                status="completed",
            )
            db.add(user_report)
            await db.commit()
    except Exception:
        # Non-critical: user can still use the app without this report
        pass

    return {
        "facts_created": len(created),
        "facts": [{"id": str(f.id), "fact": f.fact} for f in created],
    }


@router.get("/public-report")
async def get_public_report(
    user_id: uuid.UUID = Depends(get_current_user_id),
    report_repo: ReportRepo = Depends(get_report_repo),
    opportunity_repo: OpportunityRepo = Depends(get_opportunity_repo),
    db: AsyncSession = Depends(get_db),
):
    """Get the latest public report for onboarding animation.

    Filters by user's stored language preference, consistent with
    POST /onboarding/complete. Falls back to any language if no match.
    """
    user_repo = UserRepo(db)
    user = await user_repo.get_by_id(user_id)
    lang = user.language if user and user.language in ("en", "zh") else "zh"

    report = await report_repo.get_latest_public_report(language=lang)

    if not report:
        report = await report_repo.get_latest_public_report()

    if not report:
        # Fallback for display only (e.g. fresh deployment before first nightly run)
        reports = await report_repo.list_reports(limit=1)
        report = reports[0] if reports else None

    if not report:
        raise HTTPException(status_code=404, detail="No reports available")

    from app.api.v1.reports import _hydrate_report
    # Pass user_id=None explicitly — _hydrate_report will skip user_id filter,
    # but the IDs come from a public report so only public opportunities are fetched
    result = await _hydrate_report(report, opportunity_repo)
    result["is_public"] = True
    return result


@router.get("/status")
async def get_onboarding_status(
    user_id: uuid.UUID = Depends(get_current_user_id),
    fact_repo: FactRepo = Depends(get_fact_repo),
    db: AsyncSession = Depends(get_db),
):
    """Check if user has completed onboarding (has any facts or explicitly completed)."""
    count = await fact_repo.count_active(user_id)
    if count > 0:
        return {"completed": True, "fact_count": count}
    # Also check if user explicitly completed/skipped onboarding
    user_repo = UserRepo(db)
    user = await user_repo.get_by_id(user_id)
    completed = user.onboarding_completed_at is not None if user else False
    return {"completed": completed, "fact_count": count}
