import asyncio
import logging
import uuid
from datetime import date, datetime, timezone

from langfuse import observe
from sqlalchemy import select

from app.config import settings, beijing_now
from app.models.database import async_session
from app.models.pipeline_run import PipelineUserRun
from app.llm import get_llm_provider
from app.collectors.base import BaseCollector
from app.collectors.reddit_collector import RedditCollector
from app.collectors.hn_collector import HNCollector
from app.collectors.v2ex_collector import V2EXCollector
from app.collectors.rss_collector import RSSCollector
from app.collectors.jike_collector import JikeCollector
from app.collectors.github_collector import GitHubCollector
from app.collectors.stackoverflow_collector import StackOverflowCollector
from app.collectors.producthunt_collector import ProductHuntCollector
from app.collectors.devto_collector import DevToCollector
from app.collectors.lobsters_collector import LobstersCollector
from app.collectors.discourse_collector import DiscourseCollector
from app.collectors.freelancer_collector import FreelancerCollector
from app.collectors.lemmy_collector import LemmyCollector
from app.collectors.juejin_collector import JuejinCollector
from app.collectors.sspai_collector import SSPAICollector
from app.collectors.xiaohongshu_collector import XiaohongshuCollector
from app.collectors.twitter_collector import TwitterCollector
from app.collectors.hashnode_collector import HashnodeCollector
from app.collectors.echojs_collector import EchoJSCollector
from app.collectors.ted_collector import TEDCollector
from app.collectors.worldbank_collector import WorldBankProcurementCollector
from app.collectors.sam_gov_collector import SAMGovCollector
from app.collectors.keyword_filter import KeywordFilter
from app.analyzers.stage1_filter import RoughFilter
from app.analyzers.stage2_cluster import OpportunityClusterer
from app.analyzers.stage2_7_prematch import ProfilePreMatcher
from app.llm.embedding_provider import EmbeddingProvider
from app.analyzers.stage3_deep_analysis import DeepAnalyzer
from app.analyzers.stage3_evidence import EvidenceExtractor
from app.analyzers.stage3_research import MarketResearcher
from app.analyzers.stage3_synthesis import DeepSynthesizer
from app.analyzers.stage4_report import ReportGenerator
from app.repos.raw_post_repo import RawPostRepo
from app.repos.opportunity_repo import OpportunityRepo
from app.repos.report_repo import ReportRepo
from app.repos.source_repo import SourceRepo
from app.repos.preference_repo import PreferenceRepo
from app.repos.fact_repo import FactRepo
from app.repos.interaction_repo import InteractionRepo
from app.repos.pipeline_run_repo import PipelineRunRepo
from app.repos.user_repo import UserRepo
from app.repos.opportunity_snapshot_repo import OpportunitySnapshotRepo
from app.services.fact_consolidator import FactConsolidator
from app.services.notification_service import NotificationService
from app.services.pipeline import AnalysisPipeline
from app.services.tracked_refresher import TrackedRefresher

logger = logging.getLogger(__name__)

# English keyword lists
DEFAULT_POSITIVE_KEYWORDS = [
    # ── Direct demand signals ──
    "frustrated", "hate", "annoying", "wish there was", "can't believe",
    "spent hours", "pain point", "struggle", "looking for", "is there a tool",
    "any recommendations", "I need", "does anyone know", "alternative to",
    "would pay for", "shut up and take my money", "someone should build",
    "business idea", "tired of", "fed up", "broken", "terrible",
    "why is there no", "impossible to", "waste of time",
    "is there an app", "any app for", "recommend an app",
    "can't find a good", "there must be a better way",
    "does anyone use", "what do you use for",
    # ── Life & consumer pain signals ──
    "there has to be a better way", "this is so annoying",
    "why is this so hard", "I just want something that",
    "is there an easier way", "drives me crazy",
    "waste of money", "rip off", "overpriced",
    "nobody makes", "can't find anything", "every app I've tried",
    "nothing works", "switching from", "gave up on", "deal breaker",
    # ── Dark patterns & product complaints ──
    "dark pattern", "opted me in", "without my consent",
    "sneaky", "hidden fee", "auto renew", "can't cancel",
    "won't let me", "forced update", "unusable",
]

DEFAULT_NEGATIVE_KEYWORDS = [
    "hiring", "job posting", "salary", "interview", "resume",
    "looking for work", "job hunt",
]

# Extra negative keywords for GitHub — filters noise that passes through
# GitHub Search API but isn't a product opportunity signal.
GITHUB_EXTRA_NEGATIVE_KEYWORDS = [
    # Voting / poll threads
    "voting issue", "vote for your", "which model should",
    # Announcements / release notes
    "is here!", "changelog", "release notes", "what's new in",
    # Language spec / governance
    "language proposal", "spec:", "language specification",
    # Meme / joke issues
    "hello world does not compile", "not a real issue",
    # License / legal disputes
    "no right to relicense", "license violation", "copyright infringement",
]

# Chinese keyword lists for V2EX and Chinese-language sources
DEFAULT_POSITIVE_KEYWORDS_ZH = [
    "痛点", "吐槽", "难用", "受不了", "崩溃", "太慢了",
    "有没有工具", "有什么好用的", "求推荐", "替代品", "太贵了",
    "不好用", "需要一个", "有没有人做", "谁能做一个",
    "付费也行", "愿意付费", "值得买",
    "效率太低", "浪费时间", "折腾了半天", "踩坑",
    "有没有更好的", "想找个", "缺一个",
    "太麻烦了", "不方便", "好难约", "管理不过来",
    "记不住", "总是忘记", "有没有好用的App", "求推荐App",
    "有什么软件可以", "用什么App",
]

DEFAULT_NEGATIVE_KEYWORDS_ZH = [
    # 求职招聘
    "招聘", "求职", "面试", "简历", "薪资", "工资",
    "找工作", "内推", "校招", "社招",
    # 二手交易
    "出闲置", "二手", "转让", "收一个", "出一个",
    # VPN / 翻墙
    "梯子", "机场", "科学上网", "翻墙", "节点推荐",
    # 影视娱乐
    "追剧", "番剧", "电视剧", "综艺",
    # 游戏
    "Steam", "PS5", "Switch", "Xbox", "游戏推荐",
    # 灌水 / 签到
    "签到", "打卡", "灌水",
    # 房产 / 生活
    "房租",
]


def create_collectors() -> dict[str, BaseCollector]:
    """Create collectors dict keyed by platform name."""
    en_filter = KeywordFilter(
        positive=DEFAULT_POSITIVE_KEYWORDS,
        negative=DEFAULT_NEGATIVE_KEYWORDS,
    )

    zh_filter = KeywordFilter(
        positive=DEFAULT_POSITIVE_KEYWORDS_ZH,
        negative=DEFAULT_NEGATIVE_KEYWORDS_ZH,
    )

    collectors: dict[str, BaseCollector] = {}

    collectors["reddit"] = RedditCollector(keyword_filter=en_filter)

    collectors["hn"] = HNCollector(keyword_filter=en_filter)

    collectors["v2ex"] = V2EXCollector(
        token=settings.v2ex_token,
        keyword_filter=zh_filter,
    )

    collectors["rss"] = RSSCollector(
        rsshub_url=settings.rsshub_url,
        keyword_filters={"en": en_filter, "zh": zh_filter},
    )

    if settings.jike_refresh_token:
        collectors["jike"] = JikeCollector(
            refresh_token=settings.jike_refresh_token,
            keyword_filter=zh_filter,
        )

    # --- New collectors ---

    github_filter = KeywordFilter(
        positive=DEFAULT_POSITIVE_KEYWORDS,
        negative=DEFAULT_NEGATIVE_KEYWORDS + GITHUB_EXTRA_NEGATIVE_KEYWORDS,
    )
    collectors["github"] = GitHubCollector(
        token=settings.github_token,
        keyword_filter=github_filter,
    )

    collectors["stackoverflow"] = StackOverflowCollector(
        api_key=settings.stackoverflow_api_key,
        keyword_filter=en_filter,
    )

    if settings.producthunt_token:
        collectors["producthunt"] = ProductHuntCollector(
            token=settings.producthunt_token,
            keyword_filter=en_filter,
        )

    collectors["devto"] = DevToCollector(keyword_filter=en_filter)

    collectors["lobsters"] = LobstersCollector(keyword_filter=en_filter)

    collectors["discourse"] = DiscourseCollector(keyword_filter=en_filter)

    collectors["freelancer"] = FreelancerCollector(keyword_filter=en_filter)

    collectors["lemmy"] = LemmyCollector(keyword_filter=en_filter)

    collectors["juejin"] = JuejinCollector(keyword_filter=zh_filter)

    collectors["sspai"] = SSPAICollector(keyword_filter=zh_filter)

    if settings.xiaohongshu_cookie:
        collectors["xiaohongshu"] = XiaohongshuCollector(
            cookie=settings.xiaohongshu_cookie,
            keyword_filter=zh_filter,
        )

    if settings.twitter_api_key:
        collectors["twitter"] = TwitterCollector(
            api_key=settings.twitter_api_key,
            keyword_filter=en_filter,
        )

    collectors["hashnode"] = HashnodeCollector(keyword_filter=en_filter)

    collectors["echojs"] = EchoJSCollector(keyword_filter=en_filter)

    # Official EU public procurement notices (anonymous read-only TED Search API).
    collectors["ted"] = TEDCollector()

    # Official World Bank-financed procurement notices (global coverage).
    collectors["worldbank"] = WorldBankProcurementCollector()

    # Official U.S. federal opportunities API (requires public SAM.gov API key).
    collectors["sam_gov"] = SAMGovCollector(api_key=settings.sam_gov_api_key)

    return collectors


async def create_pipeline() -> AnalysisPipeline:
    """Create a fully wired pipeline instance."""
    llm = get_llm_provider()

    embedding = EmbeddingProvider(
        api_key=settings.openai_api_key,
        base_url=None,
        model=settings.embedding_model,
        dim=settings.embedding_dim,
        batch_size=settings.embedding_batch_size,
        concurrency=settings.embedding_concurrency,
    )

    collectors = create_collectors()

    session = async_session()

    # Embedding service for async embedding generation after Stage 3
    from app.repos.opportunity_embedding_repo import OpportunityEmbeddingRepo
    from app.services.embedding_service import EmbeddingService
    embedding_service = EmbeddingService(embedding, OpportunityEmbeddingRepo(session))

    return AnalysisPipeline(
        collectors=collectors,
        rough_filter=RoughFilter(llm=llm),
        clusterer=OpportunityClusterer(llm=llm, embedding=embedding),
        deep_analyzer=DeepAnalyzer(llm=llm),
        report_generator=ReportGenerator(llm=llm),
        raw_post_repo=RawPostRepo(session),
        opportunity_repo=OpportunityRepo(session),
        report_repo=ReportRepo(session),
        source_repo=SourceRepo(session),
        preference_repo=PreferenceRepo(session),
        fact_repo=FactRepo(session),
        fact_consolidator=FactConsolidator(llm=llm, fact_repo=FactRepo(session)),
        pre_matcher=ProfilePreMatcher(llm=llm),
        interaction_repo=InteractionRepo(session),
        pipeline_run_repo=PipelineRunRepo(session),
        evidence_extractor=EvidenceExtractor(llm=llm),
        market_researcher=MarketResearcher(llm=llm),
        deep_synthesizer=DeepSynthesizer(llm=llm),
        opportunity_snapshot_repo=OpportunitySnapshotRepo(session),
        user_repo=UserRepo(session),
        embedding_service=embedding_service,
    )


@observe(name="manual-pipeline")
async def run_pipeline_for_user(user_id: uuid.UUID, progress_callback=None, resume_run_id=None):
    """Run the pipeline for a specific user. Used by manual trigger."""
    logger.info(f"Starting pipeline run for user {user_id}")
    try:
        pipeline = await create_pipeline()
        result = await pipeline.run(
            user_id=user_id,
            progress_callback=progress_callback,
            resume_run_id=resume_run_id,
        )
        logger.info(f"Pipeline completed for user {user_id}: {result}")
        return result
    except Exception as e:
        logger.error(f"Pipeline failed for user {user_id}: {e}", exc_info=True)
        raise


@observe(name="nightly-pipeline")
async def run_nightly_pipeline(resume_run_id: uuid.UUID | None = None) -> dict:
    """Run the nightly pipeline: shared stages once, then fan-out per-user stages.

    Steps:
    1. Run shared stages (collection + filtering + clustering + evidence + research)
    2. Get eligible users (active, non-dormant)
    3. Fan-out per-user stages with concurrency semaphore
    4. Send notifications on success/failure per user

    Args:
        resume_run_id: If provided, resume a previously failed run.

    Returns:
        Dict with run_id, status, users_processed, users_skipped, errors.

    Raises:
        RuntimeError: If ALL users failed (so retry logic can kick in).
    """
    logger.info(
        f"Starting nightly pipeline run"
        f"{f' (resuming {resume_run_id})' if resume_run_id else ''}"
    )

    # 0. Clean up stale runs from previous crashes
    try:
        async with async_session() as db:
            run_repo = PipelineRunRepo(db)
            cleaned = await run_repo.mark_stale_runs_failed(
                timeout_minutes=settings.nightly_stale_timeout_minutes,
            )
            if cleaned:
                logger.info(f"Cleaned up {cleaned} stale pipeline run(s)")
    except Exception:
        logger.warning("Failed to clean up stale runs", exc_info=True)

    # 1. Shared stages
    pipeline = await create_pipeline()
    shared_result = await pipeline.run_shared_stages(resume_run_id=resume_run_id)

    if shared_result is None:
        logger.warning("Nightly pipeline: no active sources, aborting")
        await pipeline.source_repo.session.close()
        return {"status": "no_sources"}

    if shared_result.total_scanned == 0:
        logger.warning("Nightly pipeline: zero posts collected from all sources, aborting")
        await pipeline.source_repo.session.close()
        return {"status": "no_posts", "run_id": str(shared_result.run_id) if shared_result.run_id else None}

    run_id = shared_result.run_id
    logger.info(
        f"Nightly shared stages complete: run_id={run_id}, "
        f"clusters={len(shared_result.clusters)}, "
        f"scanned={shared_result.total_scanned}"
    )

    # 1b. Generate public reports in both languages (for new user onboarding)
    for pub_lang in ("zh", "en"):
        try:
            public_result = await pipeline.run_for_public(shared_result, language=pub_lang)
            logger.info(f"Nightly public report ({pub_lang}) generated: {public_result.get('status')}")
        except Exception as e:
            logger.error(f"Nightly public report ({pub_lang}) failed (non-blocking): {e}", exc_info=True)
    await pipeline.source_repo.session.close()

    # 2. Get eligible users
    async with async_session() as db:
        user_repo = UserRepo(db)
        users = await user_repo.list_eligible_for_nightly(
            dormant_days=settings.nightly_dormant_days,
        )

    if not users:
        logger.info("Nightly pipeline: no eligible users")
        return {
            "status": "no_users",
            "run_id": str(run_id) if run_id else None,
        }

    logger.info(f"Nightly pipeline: {len(users)} eligible users")

    # 3. Determine which users to skip
    today_start = datetime.combine(
        beijing_now().date(), datetime.min.time()
    ).replace(tzinfo=timezone.utc)

    users_to_process = []
    skipped_retry = 0
    skipped_conflict = 0

    async with async_session() as db:
        run_repo = PipelineRunRepo(db)

        for user in users:
            # 3a. Retry idempotency: skip users already completed in this run
            if run_id:
                existing_ur = await run_repo.get_user_run_by_run_and_user(
                    run_id, user.id,
                )
                if existing_ur and existing_ur.status == "completed":
                    logger.debug(
                        f"User {user.id} already completed in run {run_id}, skipping"
                    )
                    skipped_retry += 1
                    continue

            # 3b. Manual trigger conflict: skip users who have a running/completed
            # user_run in ANY OTHER run from today
            stmt = (
                select(PipelineUserRun)
                .where(
                    PipelineUserRun.user_id == user.id,
                    PipelineUserRun.started_at >= today_start,
                    PipelineUserRun.status.in_(["pending", "completed", "matching", "analyzing", "reporting"]),
                )
            )
            if run_id:
                stmt = stmt.where(PipelineUserRun.run_id != run_id)
            result = await db.execute(stmt)
            conflict = result.scalars().first()
            if conflict:
                logger.debug(
                    f"User {user.id} has active/completed run today "
                    f"(run_id={conflict.run_id}), skipping"
                )
                skipped_conflict += 1
                continue

            users_to_process.append(user)

    logger.info(
        f"Nightly pipeline: processing {len(users_to_process)} users "
        f"(skipped: {skipped_retry} retry-complete, {skipped_conflict} conflict)"
    )

    if not users_to_process:
        return {
            "status": "all_skipped",
            "run_id": str(run_id) if run_id else None,
            "users_skipped": skipped_retry + skipped_conflict,
        }

    # 4. Fan-out per-user stages with semaphore
    semaphore = asyncio.Semaphore(settings.nightly_fan_out_concurrency)
    notifier = NotificationService()
    results: list[dict] = []
    errors: list[dict] = []

    async def _process_user(user):
        async with semaphore:
            user_id = user.id
            user_pipeline = None
            try:
                # Fresh pipeline per user for session isolation
                user_pipeline = await create_pipeline()
                result = await user_pipeline.run_for_user(
                    user_id, shared_result,
                )
                logger.info(f"Nightly pipeline: user {user_id} completed")

                # Send success notification
                report_id = result.get("report_id", "")
                report_date = result.get("report_date", "")
                opportunities_count = result.get("opportunities", 0)

                # Determine high_priority_count from saved report
                high_priority_count = 0
                if report_id:
                    try:
                        from app.models.daily_report import DailyReport

                        async with async_session() as db:
                            hp_stmt = select(DailyReport.high_priority_ids).where(
                                DailyReport.id == uuid.UUID(report_id)
                            )
                            row = await db.execute(hp_stmt)
                            high_priority_ids = row.scalar_one_or_none()
                            if high_priority_ids:
                                high_priority_count = len(high_priority_ids)
                    except Exception:
                        logger.debug(
                            f"Could not fetch high_priority_count for user {user_id}"
                        )

                if not report_id:
                    logger.warning(f"Nightly pipeline: user {user_id} completed but no report_id, skipping notification")
                else:
                    await notifier.notify_report_ready(
                        user_id=user_id,
                        report_id=uuid.UUID(report_id),
                        report_date=report_date,
                        opportunities_count=opportunities_count,
                        high_priority_count=high_priority_count,
                    )

                results.append({
                    "user_id": str(user_id),
                    "status": "success",
                    "report_id": report_id,
                })

            except Exception as e:
                logger.error(
                    f"Nightly pipeline failed for user {user_id}: {e}",
                    exc_info=True,
                )
                await notifier.notify_report_failed(
                    user_id=user_id, error=str(e),
                )
                errors.append({
                    "user_id": str(user_id),
                    "error": str(e)[:500],
                })
            finally:
                if user_pipeline is not None:
                    await user_pipeline.source_repo.session.close()

    # Run all users concurrently (bounded by semaphore)
    await asyncio.gather(
        *[_process_user(user) for user in users_to_process],
        return_exceptions=False,
    )

    # If ALL users failed, raise so scheduler retry logic kicks in
    if errors and not results:
        raise RuntimeError(
            f"Nightly pipeline: all {len(errors)} users failed. "
            f"First error: {errors[0]['error']}"
        )

    logger.info(
        f"Nightly pipeline complete: run_id={run_id}, "
        f"success={len(results)}, failed={len(errors)}, "
        f"skipped={skipped_retry + skipped_conflict}"
    )

    return {
        "status": "completed",
        "run_id": str(run_id) if run_id else None,
        "users_processed": len(results),
        "users_failed": len(errors),
        "users_skipped": skipped_retry + skipped_conflict,
        "errors": errors if errors else None,
    }


@observe(name="run_tracked_refresh")
async def run_tracked_refresh() -> dict:
    """Run tracked opportunity refresh as an independent job."""
    refresher = TrackedRefresher(
        session_factory=async_session,
        embedding_provider=EmbeddingProvider(
            api_key=settings.openai_api_key,
            base_url=None,
            model=settings.embedding_model,
            dim=settings.embedding_dim,
        ),
        concurrency=settings.tracked_refresh_concurrency,
        similarity_threshold=settings.tracked_refresh_similarity_threshold,
    )
    return await refresher.run()
