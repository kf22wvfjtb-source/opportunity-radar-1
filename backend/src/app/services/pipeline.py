import asyncio
import logging
import time
import uuid
from collections.abc import Callable, Coroutine
from contextlib import asynccontextmanager
from typing import Any
from datetime import datetime, timezone

from langfuse import get_client, observe, propagate_attributes

from app.collectors.base import BaseCollector
from app.analyzers.stage1_filter import RoughFilter
from app.analyzers.stage2_cluster import OpportunityClusterer
from app.analyzers.stage2_7_prematch import ProfilePreMatcher, PreMatchResult
from app.analyzers.stage3_deep_analysis import DeepAnalyzer
from app.analyzers.stage3_evidence import EvidenceExtractor
from app.analyzers.stage3_research import MarketResearcher
from app.analyzers.stage3_scoring import ScoringAnchors
from app.analyzers.stage3_synthesis import DeepSynthesizer
from app.analyzers.stage4_report import ReportGenerator
from app.repos.raw_post_repo import RawPostRepo
from app.repos.opportunity_repo import OpportunityRepo
from app.repos.report_repo import ReportRepo
from app.repos.source_repo import SourceRepo
from app.repos.preference_repo import PreferenceRepo
from app.repos.fact_repo import FactRepo
from app.repos.user_repo import UserRepo
from app.repos.interaction_repo import InteractionRepo
from app.repos.pipeline_run_repo import PipelineRunRepo
from app.services.embedding_service import EmbeddingService
from app.services.fact_consolidator import FactConsolidator
from app.llm.json_utils import extract_json
from app.config import settings

ProgressCallback = Callable[..., Coroutine[Any, Any, None]]

logger = logging.getLogger(__name__)


def classify_error(e: Exception) -> str:
    """Classify an exception for retry decision-making.

    Returns: 'transient', 'recoverable', or 'permanent'.
    """
    error_str = str(e).lower()
    error_type = type(e).__name__

    # Transient: will likely succeed on retry
    if isinstance(e, (TimeoutError, asyncio.TimeoutError, ConnectionError, OSError)):
        return "transient"
    if any(code in error_str for code in ("429", "rate limit", "502", "503", "504")):
        return "transient"
    if "timeout" in error_str or "connection" in error_str:
        return "transient"

    # Recoverable: might succeed with different provider/config
    if "400" in error_str or "response_format" in error_str:
        return "recoverable"
    if "401" in error_str or "403" in error_str or "unauthorized" in error_str:
        return "recoverable"

    # Permanent: code bug or schema issue
    if error_type in ("TypeError", "KeyError", "ValueError", "AttributeError"):
        return "permanent"

    # Default to transient (safer — will retry)
    return "transient"


class PipelineAlreadyRunningError(Exception):
    def __init__(self, run_id: uuid.UUID):
        self.run_id = run_id
        super().__init__(f"Pipeline run {run_id} is already in progress")


@asynccontextmanager
async def stage_timeout(timeout_minutes: int, stage_name: str, run_id, pipeline_run_repo):
    """Wrap a pipeline stage with a timeout and error classification.

    On timeout or exception, marks the run as failed with appropriate error_class.
    """
    try:
        async with asyncio.timeout(timeout_minutes * 60):
            yield
    except TimeoutError:
        if pipeline_run_repo and run_id:
            await pipeline_run_repo.mark_failed(
                run_id, stage_name,
                f"Stage '{stage_name}' timed out after {timeout_minutes} minutes",
                error_class="transient",
            )
        raise
    except Exception as e:
        error_class = classify_error(e)
        if pipeline_run_repo and run_id:
            await pipeline_run_repo.mark_failed(
                run_id, stage_name, str(e),
                error_class=error_class,
            )
        raise

CATEGORY_SECTIONS = {
    "interest": "Interests & Domains",
    "goal": "Business Goals & Models",
    "background": "Personal Background",
    "exclusion": "Not Interested (lower ranking, not filtering)",
}


class SharedPipelineResult:
    """Intermediate result from shared stages 1-2."""

    def __init__(
        self,
        filtered_posts: list[dict],
        clusters: list,
        total_scanned: int,
        source_breakdown: dict[str, int],
        run_id: uuid.UUID | None = None,
        evidence_results: list[dict] | None = None,
        research_results: list[dict] | None = None,
    ):
        self.filtered_posts = filtered_posts
        self.clusters = clusters
        self.total_scanned = total_scanned
        self.source_breakdown = source_breakdown
        self.run_id = run_id
        self.evidence_results = evidence_results
        self.research_results = research_results


class AnalysisPipeline:
    def __init__(
        self,
        collectors: dict[str, BaseCollector],
        rough_filter: RoughFilter,
        clusterer: OpportunityClusterer,
        deep_analyzer: DeepAnalyzer,
        report_generator: ReportGenerator,
        raw_post_repo: RawPostRepo,
        opportunity_repo: OpportunityRepo,
        report_repo: ReportRepo,
        source_repo: SourceRepo,
        preference_repo: PreferenceRepo,
        fact_repo: FactRepo | None = None,
        fact_consolidator: FactConsolidator | None = None,
        pre_matcher: ProfilePreMatcher | None = None,
        interaction_repo: InteractionRepo | None = None,
        evidence_extractor: EvidenceExtractor | None = None,
        market_researcher: MarketResearcher | None = None,
        deep_synthesizer: DeepSynthesizer | None = None,
        pipeline_run_repo: PipelineRunRepo | None = None,
        opportunity_snapshot_repo=None,
        user_repo: UserRepo | None = None,
        embedding_service: EmbeddingService | None = None,
    ):
        self.collectors = collectors
        self.rough_filter = rough_filter
        self.clusterer = clusterer
        self.deep_analyzer = deep_analyzer
        self.report_generator = report_generator
        self.raw_post_repo = raw_post_repo
        self.opportunity_repo = opportunity_repo
        self.report_repo = report_repo
        self.source_repo = source_repo
        self.preference_repo = preference_repo
        self.fact_repo = fact_repo
        self.fact_consolidator = fact_consolidator
        self.pre_matcher = pre_matcher
        self.interaction_repo = interaction_repo
        self.evidence_extractor = evidence_extractor
        self.market_researcher = market_researcher
        self.deep_synthesizer = deep_synthesizer
        self.pipeline_run_repo = pipeline_run_repo
        self.snapshot_repo = opportunity_snapshot_repo
        self.user_repo = user_repo
        self.embedding_service = embedding_service

    @observe(name="shared-stages")
    async def run_shared_stages(
        self, progress_callback: ProgressCallback | None = None,
        resume_run_id: uuid.UUID | None = None,
    ) -> SharedPipelineResult | None:
        """Run shared Stage 1-2: collection + filtering + clustering.

        These stages are objective and don't depend on user preferences.
        Returns intermediate results to be consumed by per-user stages.
        """
        logger.info("Pipeline shared stages started")

        async def _progress(stage: str, detail: str, current: int = 0, total: int = 0, items: list[dict] | None = None):
            if progress_callback:
                await progress_callback(stage, detail, current, total, items=items)

        # Create or resume pipeline run
        run_id = resume_run_id
        resume_from: str | None = None
        if run_id and self.pipeline_run_repo:
            existing = await self.pipeline_run_repo.get_run(run_id)
            if existing and existing.status == "failed":
                resume_from = existing.failed_stage
                await self.pipeline_run_repo.update_run(
                    run_id, status="collecting", failed_stage=None, error_message=None
                )
                logger.info(f"Resuming pipeline run {run_id} from {resume_from}")

        if not run_id and self.pipeline_run_repo:
            # Singleton check: prevent ghost runs from overlapping with active pipeline
            existing_running = await self.pipeline_run_repo.get_today_running_run()
            if existing_running:
                raise PipelineAlreadyRunningError(existing_running.id)

            run = await self.pipeline_run_repo.create_run()
            run_id = run.id
            logger.info(f"Created pipeline run {run_id}")

        with propagate_attributes(session_id=str(run_id) if run_id else None):

            # Resume: skip completed stages if resuming from a later stage
            skip_to_research = False
            if resume_from and resume_from in ("clustering", "researching", "analyzing", "reporting"):
                logger.info(f"Skipping collection and stage1 (resuming from {resume_from})")
                passed_posts = await self.raw_post_repo.get_stage1_passed(run_id)
                existing_run = await self.pipeline_run_repo.get_run(run_id)
                total_scanned = existing_run.posts_collected if existing_run else 0
                source_breakdown = existing_run.source_breakdown or {} if existing_run else {}

                filtered_posts = [
                    {
                        "source_id": p.source_id,
                        "source": p.source,
                        "community": p.community,
                        "language": p.language,
                        "title": p.title,
                        "content": p.content,
                        "top_comments": p.top_comments,
                        "url": p.url,
                        "score": p.score,
                        "num_comments": p.num_comments,
                        "author": p.author,
                        "posted_at": p.posted_at,
                        "pain_type": p.stage1_pain_type,
                        "opportunity_score": p.stage1_score,
                    }
                    for p in passed_posts
                ]
                await _progress("filtering", f"Loaded {len(filtered_posts)} cached stage1 results", len(filtered_posts), total_scanned)

                if resume_from == "clustering":
                    # Re-run stage 2, then fall through to evidence/research
                    await _progress("clustering", f"Clustering {len(filtered_posts)} posts", 0, 0)
                    clusters = await self.clusterer.cluster(filtered_posts)
                    logger.info(f"Stage 2 (resume): {len(filtered_posts)} posts -> {len(clusters)} clusters")

                    cluster_items = [
                        {"status": "done", "label": c.title, "meta": f"{len(c.posts)} posts"}
                        for c in clusters
                    ]
                    await _progress("clustering", f"Formed {len(clusters)} clusters", len(clusters), len(clusters), items=cluster_items)

                    if self.pipeline_run_repo and run_id:
                        from dataclasses import asdict
                        clusters_json = [asdict(c) for c in clusters]
                        for cj in clusters_json:
                            for post in cj.get("posts", []):
                                for key, val in list(post.items()):
                                    if isinstance(val, datetime):
                                        post[key] = val.isoformat()
                        await self.pipeline_run_repo.mark_stage_done(
                            run_id, "stage2", status="researching",
                            clusters_formed=len(clusters), stage2_clusters=clusters_json,
                        )

                    # Fall through to evidence/research blocks below
                    skip_to_research = True

                elif resume_from == "researching":
                    # Failed during evidence/research — reload clusters, re-run evidence+research
                    if existing_run and existing_run.stage2_clusters:
                        from app.analyzers.stage2_cluster import OpportunityCluster
                        clusters = [OpportunityCluster(**cj) for cj in existing_run.stage2_clusters]
                    else:
                        clusters = []
                    skip_to_research = True

                else:
                    # Resume from analyzing/reporting — load cached clusters + evidence/research
                    if existing_run and existing_run.stage2_clusters:
                        from app.analyzers.stage2_cluster import OpportunityCluster
                        clusters = [OpportunityCluster(**cj) for cj in existing_run.stage2_clusters]
                    else:
                        clusters = []
                    return SharedPipelineResult(
                        filtered_posts=filtered_posts, clusters=clusters,
                        total_scanned=total_scanned, source_breakdown=source_breakdown,
                        run_id=run_id,
                        evidence_results=existing_run.shared_evidence if existing_run else None,
                        research_results=existing_run.shared_research if existing_run else None,
                    )

            if resume_from == "filtering" and not skip_to_research:
                # Skip collection, re-run stage 1
                logger.info("Skipping collection (resuming from filtering)")
                existing_run = await self.pipeline_run_repo.get_run(run_id) if self.pipeline_run_repo else None
                total_scanned = existing_run.posts_collected if existing_run else 0
                source_breakdown = existing_run.source_breakdown or {} if existing_run else {}
                from datetime import timedelta
                since = existing_run.started_at - timedelta(minutes=5) if existing_run else datetime.now(timezone.utc)
                all_collected_for_filter = await self.raw_post_repo.get_posts_since(since)
                skip_collection = True
            elif not skip_to_research:
                skip_collection = False
            else:
                skip_collection = True  # skip_to_research: skip collection/filter/cluster

            if not skip_collection:
                # Step 1: Get ALL active sources across all users
                sources = await self.source_repo.list_all_active_sources()
                if not sources:
                    logger.warning("No active sources found")
                    return None

                logger.info(f"Found {len(sources)} active sources across all users")

                # Step 2: Collect posts from all sources concurrently
                all_collected = []
                source_breakdown: dict[str, int] = {}
                total_sources = len(sources)
                completed_count = 0

                # Initialize all sources as "active" so the UI shows them immediately
                collect_items: list[dict] = [
                    {"status": "active", "label": f"{s.platform}/{s.identifier}"}
                    for s in sources
                ]
                await _progress("collecting", "Starting collection", 0, total_sources, items=collect_items)

                # Deferred last_run updates — collected during concurrent tasks,
                # applied sequentially afterwards to avoid AsyncSession conflicts.
                last_run_updates: list[dict] = []

                async def _collect_one(idx: int, source):
                    nonlocal completed_count
                    platform = source.platform
                    label = f"{platform}/{source.identifier}"
                    collector = self.collectors.get(platform)
                    if not collector:
                        logger.warning(
                            f"No collector for platform '{platform}', skipping {source.name}"
                        )
                        completed_count += 1
                        collect_items[idx] = {"status": "done", "label": label, "meta": "no collector"}
                        await _progress("collecting", label, completed_count, total_sources, items=collect_items)
                        return None, platform

                    config = {
                        "identifier": source.identifier,
                        "hot_limit": (source.config or {}).get("hot_limit", 50),
                        "new_limit": (source.config or {}).get("new_limit", 30),
                    }
                    if source.config:
                        for key, value in source.config.items():
                            if key not in config:
                                config[key] = value
                    # Reddit has internal semaphore queuing (64 subs, 5 at a time)
                    # so its sources need a longer timeout to account for queue wait.
                    per_source_timeout = 300 if platform == "reddit" else 120
                    t0 = time.monotonic()
                    try:
                        posts = await asyncio.wait_for(collector.collect(config), timeout=per_source_timeout)
                        elapsed_ms = int((time.monotonic() - t0) * 1000)
                        completed_count += 1
                        collect_items[idx] = {"status": "done", "label": label, "meta": f"{len(posts)} posts"}
                        await _progress("collecting", label, completed_count, total_sources, items=collect_items)
                        logger.info(
                            f"Collected {len(posts)} posts from {platform}/{source.identifier}"
                        )
                        last_run_updates.append({
                            "source_id": source.id,
                            "status": "success",
                            "post_count": len(posts),
                            "duration_ms": elapsed_ms,
                        })
                        return posts, platform
                    except asyncio.TimeoutError:
                        elapsed_ms = int((time.monotonic() - t0) * 1000)
                        completed_count += 1
                        collect_items[idx] = {"status": "done", "label": label, "meta": "timeout"}
                        await _progress("collecting", f"{label} (timeout)", completed_count, total_sources, items=collect_items)
                        logger.warning(
                            f"Timeout collecting from {platform}/{source.identifier} after {per_source_timeout}s"
                        )
                        last_run_updates.append({
                            "source_id": source.id,
                            "status": "error",
                            "duration_ms": elapsed_ms,
                            "error": f"Timeout after {per_source_timeout}s",
                        })
                        return None, platform
                    except Exception as e:
                        elapsed_ms = int((time.monotonic() - t0) * 1000)
                        completed_count += 1
                        collect_items[idx] = {"status": "done", "label": label, "meta": "failed"}
                        await _progress("collecting", f"{label} (failed)", completed_count, total_sources, items=collect_items)
                        logger.error(
                            f"Failed to collect from {platform}/{source.identifier}: {e}"
                        )
                        last_run_updates.append({
                            "source_id": source.id,
                            "status": "error",
                            "duration_ms": elapsed_ms,
                            "error": str(e)[:500],
                        })
                        return None, platform

                async with stage_timeout(settings.stage_timeout_collecting, "collecting", run_id, self.pipeline_run_repo):
                    results = await asyncio.gather(*[_collect_one(i, s) for i, s in enumerate(sources)])

                    # Apply last_run updates sequentially (safe for single session)
                    for upd in last_run_updates:
                        try:
                            await self.source_repo.update_last_run(**upd)
                        except Exception:
                            logger.warning(f"Failed to update last_run for source {upd['source_id']}")

                    for posts, platform in results:
                        if posts is not None:
                            all_collected.extend(posts)
                            source_breakdown[platform] = (
                                source_breakdown.get(platform, 0) + len(posts)
                            )

                    # Cap GitHub posts to prevent over-representation (32% → ~15%)
                    GITHUB_CAP = 300
                    github_posts = [p for p in all_collected if p.source == "github"]
                    if len(github_posts) > GITHUB_CAP:
                        github_posts.sort(key=lambda p: p.score, reverse=True)
                        keep_ids = {p.source_id for p in github_posts[:GITHUB_CAP]}
                        before = len(all_collected)
                        all_collected = [
                            p for p in all_collected
                            if p.source != "github" or p.source_id in keep_ids
                        ]
                        logger.info(
                            f"GitHub cap: {len(github_posts)} → {GITHUB_CAP} "
                            f"(removed {before - len(all_collected)} low-score posts)"
                        )
                        source_breakdown["github"] = GITHUB_CAP

                    # Cross-source dedup by source_id (same issue may appear in multiple queries)
                    seen_ids: set[str] = set()
                    deduped: list = []
                    for p in all_collected:
                        if p.source_id not in seen_ids:
                            seen_ids.add(p.source_id)
                            deduped.append(p)
                    if len(deduped) < len(all_collected):
                        logger.info(
                            f"Deduped {len(all_collected)} → {len(deduped)} posts "
                            f"({len(all_collected) - len(deduped)} cross-query duplicates removed)"
                        )
                    all_collected = deduped

                    if not all_collected:
                        logger.warning("No posts collected from any source")
                        return SharedPipelineResult(
                            filtered_posts=[],
                            clusters=[],
                            total_scanned=0,
                            source_breakdown=source_breakdown,
                            run_id=run_id,
                        )

                    # Enrich posts with empty content using top_comments
                    enriched = 0
                    for p in all_collected:
                        if (not p.content or not p.content.strip()) and p.top_comments:
                            bodies = [
                                (c.get("body") or c.get("text") or "")[:300]
                                for c in p.top_comments[:3]
                                if isinstance(c, dict) and (c.get("body") or c.get("text"))
                            ]
                            if bodies:
                                p.content = " | ".join(bodies)
                                if len(p.content) > 3000:
                                    p.content = p.content[:3000]
                                enriched += 1
                    if enriched:
                        logger.info(f"Enriched {enriched} empty-content posts from top_comments")

                    # Step 3: Save raw posts (dedup)
                    new_count = await self.raw_post_repo.upsert_posts(all_collected)
                    total_scanned = len(all_collected)
                    logger.info(f"Saved {new_count} new posts ({total_scanned} total scanned)")

                    # Checkpoint: collection done
                    if self.pipeline_run_repo and run_id:
                        await self.pipeline_run_repo.mark_stage_done(
                            run_id, "collection", status="filtering",
                            posts_collected=total_scanned, source_breakdown=source_breakdown,
                        )

                    # Send sampled post titles so the frontend can show real labels
                    post_sample_items = [
                        {"status": "done", "label": f"{p.source}: {p.title[:60]}"}
                        for p in all_collected[:40]
                    ]
                    await _progress("collecting", f"Collected {total_scanned} posts", total_scanned, total_scanned, items=post_sample_items)

                # Build posts_for_filter from collected posts
                posts_for_filter = [
                    {
                        "source_id": p.source_id,
                        "source": p.source,
                        "community": p.community,
                        "language": p.language,
                        "title": p.title,
                        "content": p.content,
                        "top_comments": p.top_comments,
                        "url": getattr(p, "url", ""),
                        "score": p.score,
                        "num_comments": p.num_comments,
                        "author": p.author,
                        "posted_at": p.posted_at,
                    }
                    for p in all_collected
                ]
            elif not skip_to_research:
                # Resume from filtering: build posts_for_filter from DB
                posts_for_filter = [
                    {
                        "source_id": p.source_id,
                        "source": p.source,
                        "community": p.community,
                        "language": p.language,
                        "title": p.title,
                        "content": p.content,
                        "top_comments": p.top_comments,
                        "url": getattr(p, "url", ""),
                        "score": p.score,
                        "num_comments": p.num_comments,
                        "author": p.author,
                        "posted_at": p.posted_at,
                    }
                    for p in all_collected_for_filter
                ]

            if not skip_to_research:
                # Step 4: Stage 1 - Rough filter (with pain_type)
                await _progress("filtering", f"Filtering {total_scanned} posts", 0, total_scanned)

                async def _stage1_progress(current: int, total: int):
                    await _progress("filtering", "Filtering posts", current, total)

                async with stage_timeout(settings.stage_timeout_filtering, "filtering", run_id, self.pipeline_run_repo):
                    filtered_posts = await self.rough_filter.filter_batch(
                        posts_for_filter, on_progress=_stage1_progress,
                    )
                logger.info(
                    f"Stage 1: {len(filtered_posts)}/{total_scanned} posts passed rough filter"
                )

                # Send filtered post titles as items
                filtered_items = [
                    {"status": "done", "label": f"{p.get('source','')}: {p.get('title','')[:60]}"}
                    for p in filtered_posts[:40]
                ]
                await _progress("filtering", f"{len(filtered_posts)} posts passed", len(filtered_posts), total_scanned, items=filtered_items)

                # Checkpoint: stage1 done — persist results to raw_posts
                if self.pipeline_run_repo and run_id:
                    stage1_results = {}
                    passed_ids = {p["source_id"] for p in filtered_posts}
                    for p in filtered_posts:
                        stage1_results[p["source_id"]] = {
                            "passed": True,
                            "score": p.get("opportunity_score", 0),
                            "pain_type": p.get("pain_type", ""),
                        }
                    for p in posts_for_filter:
                        if p["source_id"] not in passed_ids:
                            stage1_results[p["source_id"]] = {"passed": False, "score": 0, "pain_type": ""}
                    await self.raw_post_repo.update_stage1_results(run_id, stage1_results)
                    await self.pipeline_run_repo.mark_stage_done(
                        run_id, "stage1", status="clustering", posts_filtered=len(filtered_posts),
                    )

                if not filtered_posts:
                    return SharedPipelineResult(
                        filtered_posts=[],
                        clusters=[],
                        total_scanned=total_scanned,
                        source_breakdown=source_breakdown,
                        run_id=run_id,
                    )

                # Step 5: Stage 2 - Cluster (gate is inside clusterer)
                await _progress("clustering", f"Clustering {len(filtered_posts)} posts", 0, 0)
                async with stage_timeout(settings.stage_timeout_clustering, "clustering", run_id, self.pipeline_run_repo):
                    clusters = await self.clusterer.cluster(
                        filtered_posts, max_clusters=settings.max_analysis_clusters,
                    )

                logger.info(
                    f"Stage 2: {len(filtered_posts)} posts grouped into {len(clusters)} clusters"
                )

                # Send cluster names as items
                cluster_items = [
                    {"status": "done", "label": c.title, "meta": f"{len(c.posts)} posts"}
                    for c in clusters
                ]
                await _progress(
                    "clustering", f"Formed {len(clusters)} clusters",
                    len(clusters), len(clusters),
                    items=cluster_items,
                )

                # Checkpoint: stage2 done
                if self.pipeline_run_repo and run_id:
                    from dataclasses import asdict
                    clusters_json = [asdict(c) for c in clusters]
                    for cj in clusters_json:
                        for post in cj.get("posts", []):
                            for key, val in list(post.items()):
                                if isinstance(val, datetime):
                                    post[key] = val.isoformat()
                    await self.pipeline_run_repo.mark_stage_done(
                        run_id, "stage2", status="researching",
                        clusters_formed=len(clusters), stage2_clusters=clusters_json,
                    )

            # Step 3: Evidence Extraction (shared — objective, no user dependency)
            evidence_results: list[dict] | None = None
            research_results: list[dict] | None = None

            if self.evidence_extractor and self.market_researcher and clusters:
                async with stage_timeout(settings.stage_timeout_research, "researching", run_id, self.pipeline_run_repo):
                    async def _evidence_progress(current, total):
                        await _progress("researching", "Extracting evidence from posts", current, total)

                    evidence_results = await self.evidence_extractor.extract_all(
                        clusters, on_progress=_evidence_progress,
                    )

                    logger.info(
                        f"Shared Step 1: Evidence — {len(clusters)} clusters extracted"
                    )

                    # Checkpoint: evidence done
                    if self.pipeline_run_repo and run_id:
                        await self.pipeline_run_repo.mark_stage_done(
                            run_id, "evidence",
                            shared_evidence=evidence_results,
                        )

                    # Step 4: Market Research (shared — objective, all deep)
                    async def _research_progress(current, total):
                        await _progress("researching", "Researching markets", current, total)

                    research_items = [
                        {
                            "title": c.title,
                            "summary": c.summary,
                            "evidence": evidence_results[i],
                            "is_deep": True,  # all clusters get deep research
                        }
                        for i, c in enumerate(clusters)
                    ]
                    research_results = await self.market_researcher.research_all(
                        research_items, on_progress=_research_progress,
                    )
                    logger.info(f"Shared Step 2: Market research completed for {len(research_results)} clusters")

                    # Checkpoint: research done
                    if self.pipeline_run_repo and run_id:
                        await self.pipeline_run_repo.mark_stage_done(
                            run_id, "research",
                            shared_research=research_results,
                        )

                    # Mark shared stages as completed
                    if self.pipeline_run_repo and run_id:
                        await self.pipeline_run_repo.update_run(run_id, status="completed", completed_at=datetime.now(timezone.utc))
            else:
                # No shared evidence/research to run — mark completed from stage2
                if self.pipeline_run_repo and run_id:
                    await self.pipeline_run_repo.update_run(run_id, status="completed", completed_at=datetime.now(timezone.utc))

            return SharedPipelineResult(
                filtered_posts=filtered_posts,
                clusters=clusters,
                total_scanned=total_scanned,
                source_breakdown=source_breakdown,
                run_id=run_id,
                evidence_results=evidence_results,
                research_results=research_results,
            )

    @observe(name="per-user-stages")
    async def run_for_user(
        self, user_id: uuid.UUID, shared_result: SharedPipelineResult,
        progress_callback: ProgressCallback | None = None,
    ) -> dict:
        """Run per-user Stage 3-4: deep analysis + report generation.

        Uses user-specific preferences to produce personalized opportunities and reports.
        """
        logger.info(f"Pipeline per-user stages for user {user_id}")

        async def _progress(stage: str, detail: str, current: int = 0, total: int = 0, items: list[dict] | None = None):
            if progress_callback:
                await progress_callback(stage, detail, current, total, items=items)

        # Create or resume user run
        run_id = shared_result.run_id

        with propagate_attributes(session_id=str(run_id) if run_id else None):

            user_run_id: uuid.UUID | None = None
            resume_user_from: str | None = None

            if self.pipeline_run_repo and run_id:
                existing_ur = await self.pipeline_run_repo.get_user_run_by_run_and_user(run_id, user_id)
                if existing_ur and existing_ur.status == "failed":
                    user_run_id = existing_ur.id
                    resume_user_from = existing_ur.failed_stage
                    await self.pipeline_run_repo.update_user_run(
                        user_run_id, status="matching", failed_stage=None, error_message=None
                    )
                    logger.info(f"Resuming user run {user_run_id} from {resume_user_from}")
                elif not existing_ur:
                    try:
                        ur = await self.pipeline_run_repo.create_user_run(run_id, user_id)
                        user_run_id = ur.id
                    except Exception:
                        logger.warning(f"Failed to create user run for user {user_id}, skipping tracking")
                        await self.pipeline_run_repo.session.rollback()
                        user_run_id = None
                else:
                    user_run_id = existing_ur.id

            # Fetch user's preferred language
            user_repo = UserRepo(self.source_repo.session)
            user = await user_repo.get_by_id(user_id)
            from app.config import DEFAULT_LANGUAGE
            user_lang = user.language if user and user.language else DEFAULT_LANGUAGE

            # Fetch user narrative for Stage 4 personalized briefing
            pref_profile = await self.preference_repo.get_current(user_id=user_id)
            user_narrative = pref_profile.narrative_summary if pref_profile else None

            # Build pipeline_stats from shared result + pipeline run record
            pipeline_stats = {
                "posts_collected": shared_result.total_scanned,
                "stage1_passed": len(shared_result.filtered_posts),
                "clusters_formed": len(shared_result.clusters),
                "source_breakdown": shared_result.source_breakdown,
                "platform_count": len(shared_result.source_breakdown) if shared_result.source_breakdown else 0,
            }
            if self.pipeline_run_repo and run_id:
                try:
                    pr = await self.pipeline_run_repo.get_run(run_id)
                    if pr:
                        pipeline_stats["posts_collected"] = pr.posts_collected or pipeline_stats["posts_collected"]
                        pipeline_stats["stage1_passed"] = pr.posts_filtered or pipeline_stats["stage1_passed"]
                        pipeline_stats["clusters_formed"] = pr.clusters_formed or pipeline_stats["clusters_formed"]
                except Exception:
                    pass  # Fall back to shared_result data

            # If no clusters from shared stages, generate empty report
            if not shared_result.clusters:
                report = await self.report_generator.generate(
                    [],
                    pipeline_stats=pipeline_stats,
                    user_narrative=user_narrative,
                    language=user_lang,
                )
                report["user_id"] = user_id
                report["status"] = "completed"
                saved_report = await self.report_repo.create(**report)
                if self.user_repo:
                    await self.user_repo.update(user_id, last_pipeline_at=datetime.now(timezone.utc))
                return {
                    "status": "no_clusters",
                    "report_id": str(saved_report.id),
                    "posts_scanned": shared_result.total_scanned,
                }

            # Resume logic: load cached results for completed per-user stages
            skip_matching = False
            skip_stage3 = False
            historical_matches: dict[int, dict] = {}
            history_contexts: dict[int, str] = {}
            prematch_results: list[PreMatchResult] | None = None
            personalization_directives: dict[int, dict] | None = None

            if resume_user_from in ("analyzing", "reporting"):
                # Load cached 2.5 + 2.7 results instead of recomputing
                cached_ur = await self.pipeline_run_repo.get_user_run(user_run_id)
                if cached_ur and cached_ur.stage2_5_historical:
                    historical_matches = {int(k): v for k, v in cached_ur.stage2_5_historical.items()}
                    for idx, match in historical_matches.items():
                        count = match.get("occurrence_count", 1)
                        first = match.get("first_seen_at", "unknown")
                        history_contexts[idx] = (
                            f"This opportunity has been seen {count} time(s) before, "
                            f"first appearing on {first}. It is a recurring pattern. "
                            f"Consider how the situation has evolved."
                        )

                if cached_ur and cached_ur.stage2_7_prematch:
                    prematch_results = [PreMatchResult(**d) for d in cached_ur.stage2_7_prematch]
                    personalization_directives = {
                        i: {
                            "relevance_type": r.relevance_type,
                            "match_score": r.match_score,
                            "connection": r.connection,
                            "analysis_angle": r.analysis_angle,
                        }
                        for i, r in enumerate(prematch_results)
                    }

                skip_matching = True
                logger.info(f"Loaded cached stage 2.5/2.7 results for user {user_id}")

            if resume_user_from == "reporting":
                # Clean up opportunities from the previous failed attempt to avoid duplicates
                if run_id:
                    deleted = await self.opportunity_repo.delete_by_user_and_run(user_id, run_id)
                    if deleted:
                        logger.info(f"Deleted {deleted} stale opportunities for user {user_id} run {run_id} before retry")

            if not skip_matching:
                try:
                    # Stage 2.5: Historical opportunity matching
                    if progress_callback:
                        await progress_callback("analyzing", "Matching historical opportunities...", 0, 0)
                    historical_matches = await self._match_historical_opportunities(
                        shared_result.clusters, user_id
                    )

                    # Build history context strings for Stage 3
                    for idx, match in historical_matches.items():
                        count = match["occurrence_count"]
                        first = match.get("first_seen_at", "unknown")
                        history_contexts[idx] = (
                            f"This opportunity has been seen {count} time(s) before, "
                            f"first appearing on {first}. It is a recurring pattern. "
                            f"Consider how the situation has evolved."
                        )

                    # Checkpoint: Stage 2.5 done
                    if self.pipeline_run_repo and user_run_id:
                        hist_json = {}
                        for idx, match in historical_matches.items():
                            hist_json[str(idx)] = {
                                k: (str(v) if isinstance(v, (uuid.UUID, datetime)) else v)
                                for k, v in match.items()
                            }
                        await self.pipeline_run_repo.mark_user_stage_done(
                            user_run_id, "stage2_5", status="matching",
                            stage2_5_historical=hist_json,
                        )

                    # Stage 3: Deep analysis with fast scoring + user-specific preferences
                    await _progress(
                        "analyzing",
                        f"Scoring {len(shared_result.clusters)} clusters",
                        0, len(shared_result.clusters),
                    )

                    # Aggregate behavioral feedback into facts
                    await self._aggregate_feedback(user_id)

                    # Consolidate facts if needed (before analysis)
                    if self.fact_consolidator and self.fact_repo:
                        fact_count = await self.fact_repo.count_active(user_id)
                        if fact_count > 10:
                            preference = await self.preference_repo.get_current(user_id=user_id)
                            stated = preference.user_stated_profile if preference else ""
                            await self.fact_consolidator.consolidate(user_id, stated_profile=stated, language=user_lang)

                    # Build preference profile from fact list
                    preference_profile, fact_id_map = await self._build_fact_profile(user_id)

                    # Stage 2.7: Profile pre-matching
                    prematch_results = None
                    if self.pre_matcher and preference_profile:
                        await _progress("analyzing", "Matching clusters to your profile...", 0, 0)
                        prematch_results = await self.pre_matcher.prematch(
                            shared_result.clusters, preference_profile,
                        )
                        logger.info(
                            f"Stage 2.7: Pre-matched {len(prematch_results)} clusters "
                            f"({sum(1 for r in prematch_results if r.relevance_type == 'core_match')} core, "
                            f"{sum(1 for r in prematch_results if r.relevance_type == 'adjacent')} adjacent, "
                            f"{sum(1 for r in prematch_results if r.relevance_type == 'discovery')} discovery)"
                        )

                    # Build personalization directives from prematch results
                    personalization_directives = None
                    if prematch_results:
                        personalization_directives = {
                            i: {
                                "relevance_type": r.relevance_type,
                                "match_score": r.match_score,
                                "connection": r.connection,
                                "analysis_angle": r.analysis_angle,
                            }
                            for i, r in enumerate(prematch_results)
                        }

                    # Checkpoint: Stage 2.7 done
                    if self.pipeline_run_repo and user_run_id:
                        from dataclasses import asdict
                        prematch_json = [asdict(r) for r in prematch_results] if prematch_results else None
                        await self.pipeline_run_repo.mark_user_stage_done(
                            user_run_id, "stage2_7", status="analyzing",
                            stage2_7_prematch=prematch_json,
                        )

                except Exception as e:
                    if self.pipeline_run_repo and user_run_id:
                        await self.pipeline_run_repo.mark_user_failed(user_run_id, "matching", str(e))
                    raise
            else:
                # When skipping matching, still need preference profile + fact_id_map
                await self._aggregate_feedback(user_id)
                if self.fact_consolidator and self.fact_repo:
                    fact_count = await self.fact_repo.count_active(user_id)
                    if fact_count > 10:
                        preference = await self.preference_repo.get_current(user_id=user_id)
                        stated = preference.user_stated_profile if preference else ""
                        await self.fact_consolidator.consolidate(user_id, stated_profile=stated, language=user_lang)
                preference_profile, fact_id_map = await self._build_fact_profile(user_id)

            cluster_data_signals = {}

            try:
                # Check if new 3-step pipeline is available
                if self.evidence_extractor and self.market_researcher and self.deep_synthesizer:
                    # Use shared evidence/research from shared stages
                    evidence_results = shared_result.evidence_results
                    research_results = shared_result.research_results

                    if not evidence_results or not research_results:
                        raise ValueError(
                            "Shared evidence/research not available. "
                            "Run shared stages with evidence_extractor and market_researcher."
                        )

                    # ── Deep Synthesis (per-user, personalized) ──────────────
                    async def _step3_progress(current, total):
                        items_to_send = [
                            {"status": "done", "label": shared_result.clusters[i].title}
                            for i in range(min(current, len(shared_result.clusters)))
                        ]
                        if current < total and current < len(shared_result.clusters):
                            items_to_send.append({
                                "status": "active",
                                "label": shared_result.clusters[current].title,
                            })
                        await _progress("analyzing", "Deep analyzing clusters", current, total, items=items_to_send)

                    synthesis_items = []
                    for i, cluster in enumerate(shared_result.clusters):
                        data_signals = self._compute_data_signals(cluster)
                        cluster_data_signals[i] = data_signals

                        # Determine trend_direction from historical match
                        match = historical_matches.get(i)
                        if match:
                            occ = match["occurrence_count"]
                            trend_dir = "rising" if occ >= 4 else ("stable" if occ >= 2 else "new")
                        else:
                            trend_dir = "new"

                        synthesis_items.append({
                            "cluster": cluster,
                            "evidence": evidence_results[i],
                            "research": research_results[i],
                            "data_signals": data_signals,
                            "preference_profile": preference_profile,
                            "language": user_lang,
                            "personalization_directive": personalization_directives.get(i) if personalization_directives else None,
                            "history_context": history_contexts.get(i, ""),
                            "trend_direction": trend_dir,
                        })

                    opportunity_dicts = await self.deep_synthesizer.synthesize_all(
                        synthesis_items, on_progress=_step3_progress,
                    )
                    logger.info(f"Step 3: Synthesis completed for {len(opportunity_dicts)} opportunities")

                else:
                    # Fallback to old single-call approach
                    analyze_items: list[dict] = []
                    clusters_for_analysis = shared_result.clusters

                    async def _stage3_progress(current: int, total: int):
                        # Build items: first `current` clusters are done
                        if current > len(analyze_items):
                            for i in range(len(analyze_items), min(current, len(clusters_for_analysis))):
                                analyze_items.append({
                                    "status": "done",
                                    "label": clusters_for_analysis[i].title,
                                })
                        # Show next cluster as active if there is one
                        items_to_send = list(analyze_items)
                        if current < total and current < len(clusters_for_analysis):
                            items_to_send.append({
                                "status": "active",
                                "label": clusters_for_analysis[current].title,
                            })
                        await _progress("analyzing", "Deep analyzing clusters", current, total, items=items_to_send)

                    opportunity_dicts = await self.deep_analyzer.analyze_all(
                        shared_result.clusters,
                        preference_profile=preference_profile,
                        on_progress=_stage3_progress,
                        max_deep_analyze=30,
                        language=user_lang,
                        history_contexts=history_contexts if history_contexts else None,
                        personalization_directives=personalization_directives,
                    )

                logger.info(
                    f"Stage 3: {len(opportunity_dicts)} opportunities analyzed for user {user_id}"
                )

                # Inject trend + platform metadata + user_id + run_id + matched fact IDs
                now = datetime.now(timezone.utc)
                for i, (opp, cluster) in enumerate(zip(opportunity_dicts, shared_result.clusters)):
                    opp["user_id"] = user_id
                    opp["run_id"] = run_id

                    if prematch_results and i < len(prematch_results):
                        opp["relevance_type"] = prematch_results[i].relevance_type

                    pain_types = [
                        p.get("pain_type")
                        for p in cluster.posts
                        if p.get("pain_type")
                    ]
                    if pain_types:
                        opp["pain_type"] = max(set(pain_types), key=pain_types.count)

                    match = historical_matches.get(i)
                    if match:
                        opp["occurrence_count"] = match["occurrence_count"] + 1
                        raw_first = match.get("first_seen_at")
                        if isinstance(raw_first, str):
                            try:
                                raw_first = datetime.fromisoformat(raw_first)
                            except (ValueError, TypeError):
                                raw_first = None
                        opp["first_seen_at"] = raw_first or now
                        opp["last_seen_at"] = now
                        if opp["occurrence_count"] >= 4:
                            opp["trend_direction"] = "rising"
                        elif opp["occurrence_count"] >= 2:
                            opp["trend_direction"] = "stable"
                        else:
                            opp["trend_direction"] = "new"
                        try:
                            await self.opportunity_repo.update_occurrence(
                                uuid.UUID(match["id"]),
                                occurrence_count=opp["occurrence_count"],
                                last_seen_at=now,
                            )
                        except Exception:
                            logger.warning(f"Failed to update historical opp {match['id']}")
                    else:
                        opp["first_seen_at"] = now
                        opp["last_seen_at"] = now
                        opp["occurrence_count"] = 1
                        opp["trend_direction"] = "new"

                    platforms = {}
                    for p in cluster.posts:
                        src = p.get("source", "unknown")
                        platforms[src] = platforms.get(src, 0) + 1
                    opp["source_platforms"] = platforms
                    opp["cross_platform_count"] = len(platforms)

                    # Map matched_fact_ids: prefer prematch results over LLM-guessed ones
                    if prematch_results and i < len(prematch_results):
                        short_ids = prematch_results[i].matched_fact_ids
                    else:
                        short_ids = opp.get("matched_fact_ids", [])

                    if short_ids and fact_id_map:
                        full_ids = [
                            fact_id_map[sid] for sid in short_ids
                            if sid in fact_id_map
                        ]
                        opp["matched_fact_ids"] = full_ids if full_ids else None
                    else:
                        opp["matched_fact_ids"] = None

                    opp["data_signals"] = cluster_data_signals.get(i) or self._compute_data_signals(cluster)
                    self._verify_user_voices(opp, cluster)

                # Normalize scores within this batch (relative ranking)
                ScoringAnchors.normalize_batch(opportunity_dicts)

                # Save opportunities
                saved_opportunities = await self.opportunity_repo.create_many(opportunity_dicts)
                for opp, saved in zip(opportunity_dicts, saved_opportunities):
                    opp["id"] = str(saved.id)
                logger.info(
                    f"Saved {len(saved_opportunities)} opportunities for user {user_id}"
                )

                # Write trend snapshots
                if self.snapshot_repo and saved_opportunities and run_id:
                    from app.models.opportunity_snapshot import OpportunitySnapshot as SnapshotModel
                    snapshots = []
                    for saved in saved_opportunities:
                        data_sig = saved.data_signals or {}
                        snapshots.append(SnapshotModel(
                            opportunity_id=saved.id,
                            run_id=run_id,
                            snapshot_date=datetime.now(timezone.utc).date(),
                            overall_score=saved.overall_score,
                            post_count=data_sig.get("post_count", 0),
                            total_upvotes=data_sig.get("total_upvotes", 0),
                            total_comments=data_sig.get("total_comments", 0),
                            platform_count=data_sig.get("platform_count", 0),
                        ))
                    try:
                        await self.snapshot_repo.bulk_create(snapshots)
                        logger.info(f"Wrote {len(snapshots)} trend snapshots for user {user_id}")
                    except Exception:
                        logger.warning(f"Failed to write trend snapshots for user {user_id}", exc_info=True)

                # Checkpoint: Stage 3 done
                if self.pipeline_run_repo and user_run_id:
                    await self.pipeline_run_repo.mark_user_stage_done(
                        user_run_id, "stage3", status="reporting",
                        opportunities_created=len(saved_opportunities),
                    )

                # Async embedding generation (non-blocking, fire-and-forget)
                if self.embedding_service and saved_opportunities:
                    asyncio.create_task(self._generate_embeddings(saved_opportunities))

            except Exception as e:
                if self.pipeline_run_repo and user_run_id:
                    await self.pipeline_run_repo.mark_user_failed(user_run_id, "analyzing", str(e))
                raise

            # Stage 4: Generate report (wrapped in try/except for run tracking)
            try:
                await _progress("report", "Generating report", 0, 0)
                report_data = await self.report_generator.generate(
                    opportunity_dicts,
                    pipeline_stats=pipeline_stats,
                    user_narrative=user_narrative,
                    language=user_lang,
                )
                report_data["user_id"] = user_id
                report_data["run_id"] = run_id
                report_data["status"] = "completed"

                saved_report = await self.report_repo.create(**report_data)
                logger.info(f"Report saved for user {user_id}, date {report_data['report_date']}")

                # Mark user run completed
                if self.pipeline_run_repo and user_run_id:
                    await self.pipeline_run_repo.update_user_run(
                        user_run_id,
                        status="completed",
                        completed_at=datetime.now(timezone.utc),
                    )

                if self.user_repo:
                    await self.user_repo.update(user_id, last_pipeline_at=datetime.now(timezone.utc))

            except Exception as e:
                if self.pipeline_run_repo and user_run_id:
                    await self.pipeline_run_repo.mark_user_failed(user_run_id, "reporting", str(e))
                raise

            # Top opportunities for the complete event (sorted by score)
            top_opps = sorted(
                opportunity_dicts,
                key=lambda x: x.get("overall_score", 0),
                reverse=True,
            )[:5]

            return {
                "status": "success",
                "user_id": str(user_id),
                "report_id": str(saved_report.id),
                "report_date": str(report_data["report_date"]),
                "posts_scanned": shared_result.total_scanned,
                "posts_filtered": len(shared_result.filtered_posts),
                "clusters": len(shared_result.clusters),
                "opportunities": len(saved_opportunities),
                "source_breakdown": shared_result.source_breakdown,
                "top_opportunities": [
                    {
                        "title": o.get("title", ""),
                        "one_liner": o.get("one_liner", ""),
                        "overall_score": o.get("overall_score", 0),
                        "category": o.get("category", ""),
                        "verdict": o.get("verdict", ""),
                    }
                    for o in top_opps
                ],
            }

    @observe(name="public-report")
    async def run_for_public(self, shared_result: SharedPipelineResult, language: str = "zh") -> dict:
        """Run Stage 3+4 with a generic profile to produce a public report.

        Stores opportunities and report with user_id=None.
        Skips user-specific steps (historical matching, pre-matching, fact loading).
        """
        logger.info(f"Running public report generation (generic profile, lang={language})")
        run_id = shared_result.run_id
        lang = language

        if not shared_result.clusters:
            report_data = await self.report_generator.generate(
                [],
                pipeline_stats={
                    "posts_collected": shared_result.total_scanned,
                    "stage1_passed": len(shared_result.filtered_posts),
                    "clusters_formed": 0,
                    "source_breakdown": shared_result.source_breakdown,
                },
                language=lang,
            )
            report_data["user_id"] = None
            report_data["language"] = lang
            report_data["trigger_type"] = "nightly"
            report_data["status"] = "completed"
            await self.report_repo.create(**report_data)
            return {"status": "no_clusters"}

        generic_directive = "Generic market analysis. Evaluate objectively without user-specific bias."

        # Stage 3: Deep analysis
        if self.evidence_extractor and self.market_researcher and self.deep_synthesizer:
            evidence_results = shared_result.evidence_results or []
            research_results = shared_result.research_results or []

            synthesis_items = []
            for i, cluster in enumerate(shared_result.clusters):
                data_signals = self._compute_data_signals(cluster)
                synthesis_items.append({
                    "cluster": cluster,
                    "evidence": evidence_results[i] if i < len(evidence_results) else {},
                    "research": research_results[i] if i < len(research_results) else {},
                    "data_signals": data_signals,
                    "preference_profile": generic_directive,
                    "language": lang,
                    "personalization_directive": None,
                    "history_context": "",
                    "trend_direction": "new",
                })

            opportunity_dicts = await self.deep_synthesizer.synthesize_all(synthesis_items)
        else:
            opportunity_dicts = await self.deep_analyzer.analyze_all(
                shared_result.clusters,
                preference_profile=generic_directive,
                max_deep_analyze=30,
                language=lang,
            )

        logger.info(f"Public report: {len(opportunity_dicts)} opportunities analyzed")

        # Inject metadata
        now = datetime.now(timezone.utc)
        for i, (opp, cluster) in enumerate(zip(opportunity_dicts, shared_result.clusters)):
            opp["user_id"] = None
            opp["run_id"] = run_id
            opp["first_seen_at"] = now
            opp["last_seen_at"] = now
            opp["occurrence_count"] = 1
            opp["trend_direction"] = "new"

            platforms = {}
            for p in cluster.posts:
                src = p.get("source", "unknown")
                platforms[src] = platforms.get(src, 0) + 1
            opp["source_platforms"] = platforms
            opp["cross_platform_count"] = len(platforms)
            opp["data_signals"] = self._compute_data_signals(cluster)
            self._verify_user_voices(opp, cluster)

        ScoringAnchors.normalize_batch(opportunity_dicts)

        saved_opportunities = await self.opportunity_repo.create_many(opportunity_dicts)
        for opp, saved in zip(opportunity_dicts, saved_opportunities):
            opp["id"] = str(saved.id)

        # Stage 4: Report
        pipeline_stats = {
            "posts_collected": shared_result.total_scanned,
            "stage1_passed": len(shared_result.filtered_posts),
            "clusters_formed": len(shared_result.clusters),
            "source_breakdown": shared_result.source_breakdown,
            "platform_count": len(shared_result.source_breakdown) if shared_result.source_breakdown else 0,
        }

        report_data = await self.report_generator.generate(
            opportunity_dicts,
            pipeline_stats=pipeline_stats,
            language=lang,
        )
        report_data["user_id"] = None
        report_data["run_id"] = run_id
        report_data["language"] = lang
        report_data["trigger_type"] = "nightly"
        report_data["status"] = "completed"

        saved_report = await self.report_repo.create(**report_data)
        logger.info(f"Public report saved: {saved_report.id} (lang={lang})")

        return {
            "status": "success",
            "report_id": str(saved_report.id),
            "opportunities": len(saved_opportunities),
        }

    async def _generate_embeddings(self, opportunities: list) -> None:
        """Background task: generate embeddings for newly saved opportunities."""
        try:
            count = await self.embedding_service.generate_for_opportunities(opportunities)
            logger.info(f"Background embedding generation: {count} embeddings created")
        except Exception:
            logger.warning("Background embedding generation failed", exc_info=True)

    def _compute_data_signals(self, cluster) -> dict:
        """Compute data signals from a cluster's source posts.

        Returns a dict of objective metrics derived from the posts in the cluster.
        """
        posts = cluster.posts
        now = datetime.now(timezone.utc)

        total_upvotes = 0
        total_comments = 0
        platforms: dict[str, int] = {}
        pay_signal_count = 0
        max_single_post_score = 0
        age_days_list: list[float] = []

        for p in posts:
            score = p.get("score", 0) or 0
            num_comments = p.get("num_comments", 0) or 0
            total_upvotes += score
            total_comments += num_comments

            src = p.get("source", "unknown")
            platforms[src] = platforms.get(src, 0) + 1

            if p.get("pain_type") == "willingness_to_pay":
                pay_signal_count += 1

            if score > max_single_post_score:
                max_single_post_score = score

            posted_at = p.get("posted_at")
            if posted_at is not None:
                if isinstance(posted_at, datetime):
                    if posted_at.tzinfo is None:
                        posted_at = posted_at.replace(tzinfo=timezone.utc)
                    age_days = (now - posted_at).total_seconds() / 86400
                elif isinstance(posted_at, (int, float)):
                    posted_dt = datetime.fromtimestamp(posted_at, tz=timezone.utc)
                    age_days = (now - posted_dt).total_seconds() / 86400
                elif isinstance(posted_at, str):
                    try:
                        posted_dt = datetime.fromisoformat(posted_at)
                        if posted_dt.tzinfo is None:
                            posted_dt = posted_dt.replace(tzinfo=timezone.utc)
                        age_days = (now - posted_dt).total_seconds() / 86400
                    except ValueError:
                        age_days = None
                else:
                    age_days = None

                if age_days is not None and age_days >= 0:
                    age_days_list.append(age_days)

        avg_post_age_days = (
            round(sum(age_days_list) / len(age_days_list), 1)
            if age_days_list
            else None
        )

        return {
            "post_count": len(posts),
            "total_upvotes": total_upvotes,
            "total_comments": total_comments,
            "platform_count": len(platforms),
            "platforms": platforms,
            "avg_post_age_days": avg_post_age_days,
            "has_willingness_to_pay": pay_signal_count > 0,
            "pay_signal_count": pay_signal_count,
            "max_single_post_score": max_single_post_score,
        }

    def _verify_user_voices(self, opp: dict, cluster) -> dict:
        """Verify user_voices quotes against the actual post/comment corpus.

        For each voice, checks whether the quote appears in the cluster's posts
        or comments. Sets verified=True/False and injects source_url when
        source_index is a valid post index.
        """
        voices = opp.get("user_voices")
        if voices is None or not isinstance(voices, list):
            return opp

        # Build searchable corpus from all posts in the cluster
        corpus_parts: list[str] = []
        for post in cluster.posts:
            if post.get("content"):
                corpus_parts.append(post["content"])
            for comment in (post.get("top_comments") or []):
                if isinstance(comment, str):
                    corpus_parts.append(comment)
                elif isinstance(comment, dict):
                    # Handle dicts with 'body' or 'text' keys
                    body = comment.get("body") or comment.get("text") or ""
                    if body:
                        corpus_parts.append(body)
        corpus = " ".join(corpus_parts).lower()

        verified_voices: list[dict] = []
        for voice in voices:
            # Handle legacy plain-string format
            if isinstance(voice, str):
                voice = {"quote": voice, "source_index": None, "context": ""}

            quote = voice.get("quote", "")
            quote_lower = quote.lower()

            # Determine verification status
            if len(quote) < 10:
                verified = False
            elif quote_lower in corpus:
                # Exact substring match
                verified = True
            else:
                # Fuzzy check: >=60% of words in quote appear in corpus
                words = quote_lower.split()
                if words:
                    matching = sum(1 for w in words if w in corpus)
                    verified = (matching / len(words)) >= 0.6
                else:
                    verified = False

            voice["verified"] = verified

            # Inject source_url from post URL when source_index is valid
            source_index = voice.get("source_index")
            if isinstance(source_index, int) and 0 <= source_index < len(cluster.posts):
                post = cluster.posts[source_index]
                voice["source_url"] = post.get("url", "")

            verified_voices.append(voice)

        opp["user_voices"] = verified_voices
        return opp

    @observe(name="historical-matching")
    async def _match_historical_opportunities(self, clusters: list, user_id: uuid.UUID) -> dict[int, dict]:
        """Match today's clusters against historical opportunities using fast LLM."""
        historical = await self.opportunity_repo.get_recent_titles(user_id, days=30)
        if not historical:
            return {}

        cluster_lines = "\n".join(f'{i+1}. "{c.title}"' for i, c in enumerate(clusters))
        hist_lines = "\n".join(
            f'{h["id"]}. "{h["title"]}" (seen {h["occurrence_count"]} time(s))'
            for h in historical
        )

        prompt = f"""You are matching today's opportunity clusters with historical opportunities.
Two items match if they describe the SAME underlying user pain point or product opportunity, even if worded differently.

Today's clusters:
{cluster_lines}

Historical opportunities (past 30 days):
{hist_lines}

Return JSON: {{"matches": {{"1": "historical_id_or_null", "2": "historical_id_or_null", ...}}}}
Include an entry for every cluster number. Use the exact historical opportunity ID (UUID) as the value, or null if no match.
Only match if you are confident they describe the same problem. When in doubt, return null."""

        try:
            response = await self.deep_analyzer.llm.analyze(
                prompt, model="fast",
                system_prompt="You are a matching engine. Return only valid JSON."
            )
            data = extract_json(response)
        except Exception:
            logger.warning("Historical matching LLM call failed, skipping")
            return {}

        if not data or "matches" not in data:
            return {}

        hist_by_id = {h["id"]: h for h in historical}
        matches: dict[int, dict] = {}
        for cluster_idx_str, opp_id in data["matches"].items():
            if not opp_id or opp_id == "null":
                continue
            try:
                cluster_idx = int(cluster_idx_str) - 1  # prompt uses 1-based
            except (ValueError, TypeError):
                continue
            if opp_id in hist_by_id and 0 <= cluster_idx < len(clusters):
                matches[cluster_idx] = hist_by_id[opp_id]

        return matches

    async def _aggregate_feedback(self, user_id: uuid.UUID) -> None:
        """Aggregate recent behavioral feedback into user facts.

        Creates negative preference facts from dismiss-with-reason interactions.
        Called before Stage 2.7 to ensure fresh facts are available.
        """
        if not self.interaction_repo or not self.fact_repo:
            return

        from datetime import timedelta
        since = datetime.now(timezone.utc) - timedelta(days=7)
        interactions = await self.interaction_repo.get_since(user_id, since)

        for interaction in interactions:
            if interaction.action != "dismiss":
                continue
            meta = interaction.metadata_ or {}
            reason = meta.get("dismiss_reason")
            if reason == "not_interested":
                # Check if we already have a similar exclusion fact
                existing = await self.fact_repo.get_active_facts(user_id)
                opp_category = meta.get("category", "")
                if opp_category and not any(
                    f.category == "exclusion" and opp_category.lower() in f.fact.lower()
                    for f in existing
                ):
                    await self.fact_repo.create(
                        user_id=user_id,
                        fact=f"Not interested in {opp_category} opportunities",
                        source="learned",
                        category="exclusion",
                    )

    async def _build_fact_profile(self, user_id) -> tuple[str, dict[str, str]]:
        """Build a structured preference profile grouped by category.

        Returns (profile_text, fact_id_map) where fact_id_map maps
        short ID prefixes (first 8 chars) to full UUID strings.
        """
        if not self.fact_repo:
            preference = await self.preference_repo.get_current(user_id=user_id)
            profile = (
                preference.merged_profile
                if preference and preference.merged_profile
                else ""
            )
            return (profile, {})

        facts = await self.fact_repo.get_active_facts(user_id)
        preference = await self.preference_repo.get_current(user_id=user_id)
        stated = preference.user_stated_profile if preference else ""

        if not facts and not stated:
            return ("", {})

        sorted_facts = sorted(
            facts,
            key=lambda f: FactRepo.compute_confidence(f),
            reverse=True,
        )
        top_facts = sorted_facts[:20]

        now = datetime.now(timezone.utc)
        fact_id_map: dict[str, str] = {}
        grouped: dict[str, list[str]] = {}

        for f in top_facts:
            short_id = str(f.id)[:8]
            fact_id_map[short_id] = str(f.id)

            meta = f"{f.evidence_count} evidence"
            last = f.last_reinforced_at
            if last and last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            days = (now - last).days if last else 999
            if days <= 7:
                meta += ", recent"
            else:
                meta += f", {days}d ago"

            line = f"[{short_id}] {f.fact} ({meta})"
            category = f.category or "interest"
            grouped.setdefault(category, []).append(line)

        sections = []

        # Include user's self-description if available
        if stated and stated.strip():
            sections.append(f"## Self Description\n{stated.strip()}")

        for cat_key, heading in CATEGORY_SECTIONS.items():
            if cat_key in grouped:
                sections.append(f"## {heading}\n" + "\n".join(grouped[cat_key]))

        # Any uncategorized facts go under "Other"
        for cat_key, lines in grouped.items():
            if cat_key not in CATEGORY_SECTIONS:
                sections.append(f"## Other\n" + "\n".join(lines))

        return ("\n\n".join(sections), fact_id_map)

    @observe(name="pipeline-run")
    async def run(
        self,
        user_id: uuid.UUID | None = None,
        progress_callback: ProgressCallback | None = None,
        resume_run_id: uuid.UUID | None = None,
    ) -> dict:
        """Run the full pipeline. If user_id is provided, run for that user only.
        Otherwise, run shared stages then per-user stages for all active users.

        Backward-compatible entry point.
        """
        shared_result = await self.run_shared_stages(
            progress_callback=progress_callback,
            resume_run_id=resume_run_id,
        )
        if shared_result is None:
            return {"status": "no_sources", "message": "No active sources configured"}

        if user_id:
            return await self.run_for_user(
                user_id, shared_result, progress_callback=progress_callback,
            )

        # Run for all active users
        user_repo = UserRepo(self.source_repo.session)
        users = await user_repo.list_active()

        if not users:
            logger.warning("No active users found, skipping per-user stages")
            return {
                "status": "no_users",
                "posts_scanned": shared_result.total_scanned,
            }

        async def _run_one_user(user):
            try:
                return await self.run_for_user(user.id, shared_result)
            except Exception as e:
                logger.error(
                    f"Pipeline failed for user {user.id}: {e}", exc_info=True
                )
                return {"status": "error", "user_id": str(user.id), "error": str(e)}

        results = await asyncio.gather(*[_run_one_user(u) for u in users])

        return {
            "status": "success",
            "posts_scanned": shared_result.total_scanned,
            "posts_filtered": len(shared_result.filtered_posts),
            "clusters": len(shared_result.clusters),
            "user_results": results,
        }
