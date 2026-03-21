import asyncio
import json
import logging
import math
from dataclasses import dataclass, field

import numpy as np
from langfuse import observe
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform

from app.llm.base import LLMProvider
from app.llm.embedding_provider import EmbeddingProvider
from app.llm.json_utils import extract_json

logger = logging.getLogger(__name__)

HAC_THRESHOLD = 0.58
HAC_LINKAGE_METHOD = "average"

NAMING_BATCH_SIZE = 30
from app.config import settings
NAMING_CONCURRENCY = settings.stage2_naming_concurrency


@dataclass
class OpportunityCluster:
    title: str
    summary: str
    post_indices: list[int]
    posts: list[dict] = field(default_factory=list)
    pain_type: str = ""
    signal_score: float = 0.0


NAMING_SYSTEM_PROMPT = """You are a product opportunity analyst. Given groups of forum posts that have been algorithmically clustered by topic similarity, your job is to name each cluster with a clear, actionable product opportunity title and write a brief summary."""

NAMING_PROMPT = """Below are clusters of forum posts grouped by topic similarity. For each cluster, provide a product opportunity title and 2-3 sentence summary.

{clusters_text}

Respond ONLY with valid JSON (no markdown, no code blocks):
{{"clusters": [
  {{"index": 0, "title": "Clear product opportunity title", "summary": "2-3 sentence summary of the pain point and opportunity"}},
  ...
]}}

Rules:
- Include a result for EVERY cluster index shown above
- Title should describe a potential product, not just the problem
- Summary should explain the pain point and why it's an opportunity"""

REVIEW_SYSTEM_PROMPT = """You are a product opportunity analyst. You are reviewing a list of named opportunity clusters to find duplicates that describe the same underlying user pain point but were expressed with different tools or terminology."""

REVIEW_PROMPT = """Review these opportunity clusters. Merge any that describe the SAME underlying pain point, even if they mention different tools, platforms, or contexts.

Clusters:
{clusters_text}

Rules:
- Only merge clusters that clearly describe the SAME underlying problem
- "Dentist appointment no-shows" and "Gym class booking frustration" = same underlying pain (service scheduling UX), merge them
- "Freelancer invoice tracking" and "Small restaurant staff scheduling" = different problems, do NOT merge
- When merging, write an improved title that covers the merged clusters

Respond ONLY with valid JSON (no markdown, no code blocks):
{{
  "merge_groups": [[0, 3], [1, 5]],
  "titles": {{"0": "Improved title for merged group 0+3"}}
}}

merge_groups: list of lists. Each inner list contains cluster indices to merge.
titles: new title for the first index in each merge group.
Clusters not in any merge_group stay as-is.
If no merges needed, return {{"merge_groups": [], "titles": {{}}}}"""

SPLIT_POST_THRESHOLD = 8

SPLIT_SYSTEM_PROMPT = """你是产品机会分析师。判断一组帖子是否真的在讨论同一个具体的产品机会或痛点。"""

SPLIT_PROMPT = """簇标题: {cluster_title}
簇摘要: {cluster_summary}

帖子列表:
{posts_text}

判断这些帖子是否聚焦于同一个具体的产品机会/痛点。
- "同一个机会"意味着可以用一句话概括所有帖子的共同需求
- 如果帖子讨论的是不同产品、不同领域、或不同痛点，则不算同一个机会

如果所有帖子聚焦于同一机会，返回:
{{"coherent": true}}

如果不是，按子话题分组（每组至少2帖），返回:
{{"coherent": false, "sub_groups": [
  {{"name": "子话题的产品机会标题", "posts": [0, 1, 2]}},
  {{"name": "子话题的产品机会标题", "posts": [3, 4, 5]}}
]}}

规则:
- 每个子话题标题应描述一个具体的产品机会，不要太笼统
- 每组至少2帖，落单帖子可以不分配
- 只返回 JSON，不要其他内容"""


class OpportunityClusterer:
    def __init__(self, llm: LLMProvider, embedding: EmbeddingProvider):
        self.llm = llm
        self.embedding = embedding

    @staticmethod
    async def _alert_embedding_failure(error: Exception):
        """Notify admins when embedding fails so they can check billing."""
        from sqlalchemy import select
        from app.models.database import async_session
        from app.models.user import User
        from app.repos.notification_repo import NotificationRepo

        try:
            async with async_session() as db:
                result = await db.execute(
                    select(User).where(
                        User.is_admin == True,  # noqa: E712
                        User.is_active == True,  # noqa: E712
                    )
                )
                admins = result.scalars().all()
                if not admins:
                    return

                repo = NotificationRepo(db)
                for admin in admins:
                    await repo.create(
                        user_id=admin.id,
                        type="pipeline_failed_alert",
                        title="embedding_service_down",
                        message=f"Embedding 服务不可用，聚类已降级为单帖模式（top-30）。请检查阿里云账户余额。错误: {str(error)[:300]}",
                        data={"error": str(error)[:2000], "component": "embedding"},
                    )
                logger.warning(f"Embedding failure alert sent to {len(admins)} admin(s)")
        except Exception:
            logger.debug("Failed to send embedding failure alert", exc_info=True)

    @staticmethod
    def _compute_signal_score(cluster: OpportunityCluster) -> float:
        """Compute ranking score from objective data signals."""
        posts = cluster.posts
        post_count = len(posts)

        opp_scores = [p.get("opportunity_score", 0) for p in posts]
        avg_opp = sum(opp_scores) / len(opp_scores) if opp_scores else 0

        # Freelancer "score" is bid amount in dollars, not community engagement
        total_upvotes = sum(
            p.get("score", 0) or 0
            for p in posts
            if p.get("source") != "freelancer"
        )
        total_comments = sum(
            p.get("num_comments", 0) or 0
            for p in posts
            if p.get("source") != "freelancer"
        )

        return (
            post_count * 10
            + avg_opp * 5
            + math.log1p(total_upvotes)
            + math.log1p(total_comments) * 0.5
        )

    def _build_embedding_text(self, post: dict) -> str:
        """Build text to embed, focused on the pain point rather than raw content."""
        parts = [post.get("title", "")]
        keywords = post.get("filter_keywords", [])
        if keywords:
            parts.append("Keywords: " + ", ".join(keywords))
        pain_type = post.get("pain_type", "")
        if pain_type:
            parts.append(f"Type: {pain_type}")
        content = post.get("content", "")
        if content:
            parts.append(content[:800])
        return "\n".join(parts)

    def _hac_cluster(self, embeddings: np.ndarray) -> list[list[int]]:
        """Run HAC on embeddings. Returns list of groups (each a list of indices)."""
        n = embeddings.shape[0]
        if n <= 1:
            return [[i] for i in range(n)]

        # Normalize
        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1, norms)
        normed = embeddings / norms

        # Cosine similarity -> distance
        similarity = normed @ normed.T
        np.clip(similarity, -1.0, 1.0, out=similarity)
        distance = 1.0 - similarity
        np.fill_diagonal(distance, 0.0)
        distance = np.maximum(distance, 0.0)

        condensed = squareform(distance, checks=False)
        Z = linkage(condensed, method=HAC_LINKAGE_METHOD)
        labels = fcluster(Z, t=1.0 - HAC_THRESHOLD, criterion="distance")

        groups: dict[int, list[int]] = {}
        for idx, label in enumerate(labels):
            groups.setdefault(int(label), []).append(idx)

        return list(groups.values())

    async def _name_clusters(
        self, groups: list[list[int]], posts: list[dict]
    ) -> list[dict]:
        """Use LLM to name multi-post clusters. Returns list of {index, title, summary}."""
        multi_groups = [(i, g) for i, g in enumerate(groups) if len(g) > 1]
        if not multi_groups:
            return []

        batches = [
            multi_groups[i : i + NAMING_BATCH_SIZE]
            for i in range(0, len(multi_groups), NAMING_BATCH_SIZE)
        ]
        semaphore = asyncio.Semaphore(NAMING_CONCURRENCY)

        async def _name_batch(batch: list[tuple[int, list[int]]]) -> list[dict]:
            async with semaphore:
                lines = []
                for cluster_idx, (orig_idx, group) in enumerate(batch):
                    post_lines = []
                    for post_idx in group[:10]:
                        p = posts[post_idx]
                        platform = p.get("source", "unknown")
                        post_lines.append(
                            f"  - [{platform}] {p.get('title', '')} | {p.get('content', '')[:150]}"
                        )
                    lines.append(
                        f"[Cluster {cluster_idx}] ({len(group)} posts):\n"
                        + "\n".join(post_lines)
                    )
                clusters_text = "\n\n".join(lines)
                prompt = NAMING_PROMPT.format(clusters_text=clusters_text)

                try:
                    response = await self.llm.analyze(
                        prompt=prompt,
                        model="fast",
                        system_prompt=NAMING_SYSTEM_PROMPT,
                        response_format={"type": "json_object"},
                    )
                    data = extract_json(response)
                    results = data.get("clusters", [])
                    for r in results:
                        local_idx = r.get("index", 0)
                        if 0 <= local_idx < len(batch):
                            r["index"] = batch[local_idx][0]
                    return results
                except Exception as e:
                    logger.warning(f"LLM naming batch failed: {e}")
                    return []

        batch_results = await asyncio.gather(*[_name_batch(b) for b in batches])

        all_names: list[dict] = []
        for batch_result in batch_results:
            all_names.extend(batch_result)
        return all_names

    async def _review_and_merge(
        self, clusters: list[OpportunityCluster]
    ) -> list[OpportunityCluster]:
        """LLM reviews cluster names/summaries and merges 'different tool, same pain' clusters."""
        if len(clusters) <= 1:
            return clusters

        lines = []
        for i, c in enumerate(clusters):
            lines.append(f"[{i}] Title: {c.title}\n    Summary: {c.summary}\n    Posts: {len(c.posts)}")
        clusters_text = "\n\n".join(lines)

        prompt = REVIEW_PROMPT.format(clusters_text=clusters_text)

        try:
            response = await self.llm.analyze(
                prompt=prompt,
                model="fast",
                system_prompt=REVIEW_SYSTEM_PROMPT,
                response_format={"type": "json_object"},
            )
            data = extract_json(response)
            merge_groups = data.get("merge_groups", [])
            titles = data.get("titles", {})

            if not merge_groups:
                return clusters

            merged_indices: set[int] = set()
            result: list[OpportunityCluster] = []

            for group in merge_groups:
                if len(group) < 2:
                    continue
                primary_idx = group[0]
                combined_posts: list[dict] = []
                combined_indices: list[int] = []

                for idx in group:
                    if 0 <= idx < len(clusters):
                        combined_posts.extend(clusters[idx].posts)
                        combined_indices.extend(clusters[idx].post_indices)
                        merged_indices.add(idx)

                new_title = titles.get(str(primary_idx), clusters[primary_idx].title)
                pain_types = [p.get("pain_type", "") for p in combined_posts if p.get("pain_type")]
                dominant_pain = max(set(pain_types), key=pain_types.count) if pain_types else ""

                result.append(OpportunityCluster(
                    title=new_title,
                    summary=clusters[primary_idx].summary,
                    post_indices=combined_indices,
                    posts=combined_posts,
                    pain_type=dominant_pain,
                ))

            for i, c in enumerate(clusters):
                if i not in merged_indices:
                    result.append(c)

            return result

        except Exception as e:
            logger.warning(f"LLM review/merge failed: {e}. Returning unmerged clusters.")
            return clusters

    async def _split_large_clusters(
        self, clusters: list[OpportunityCluster], posts: list[dict]
    ) -> list[OpportunityCluster]:
        """Split clusters with >SPLIT_POST_THRESHOLD posts using LLM sub-topic detection."""
        result: list[OpportunityCluster] = []
        split_tasks = []

        for cluster in clusters:
            if len(cluster.posts) <= SPLIT_POST_THRESHOLD:
                result.append(cluster)
                continue
            split_tasks.append(cluster)

        if not split_tasks:
            return clusters

        logger.info(
            f"Stage 2c.5: Splitting {len(split_tasks)} clusters with >{SPLIT_POST_THRESHOLD} posts"
        )

        semaphore = asyncio.Semaphore(NAMING_CONCURRENCY)

        async def _split_one(cluster: OpportunityCluster) -> list[OpportunityCluster]:
            async with semaphore:
                post_lines = []
                for j, p in enumerate(cluster.posts):
                    src = p.get("source", "unknown")
                    title = p.get("title", "")[:100]
                    post_lines.append(f"[{j}] [{src}] {title}")
                posts_text = "\n".join(post_lines)

                prompt = SPLIT_PROMPT.format(
                    cluster_title=cluster.title,
                    cluster_summary=cluster.summary,
                    posts_text=posts_text,
                )

                try:
                    response = await self.llm.analyze(
                        prompt=prompt,
                        model="fast",
                        system_prompt=SPLIT_SYSTEM_PROMPT,
                        response_format={"type": "json_object"},
                    )
                    data = extract_json(response)

                    if data.get("coherent", False):
                        logger.info(
                            f"  Cluster '{cluster.title[:40]}' ({len(cluster.posts)} posts): coherent, keeping as-is"
                        )
                        return [cluster]

                    sub_groups = data.get("sub_groups", [])
                    if not sub_groups:
                        return [cluster]

                    new_clusters = []
                    for sg in sub_groups:
                        sg_posts = sg.get("posts", [])
                        sg_name = sg.get("name", "Unnamed sub-cluster")
                        if len(sg_posts) < 2:
                            continue

                        sg_actual_posts = []
                        sg_actual_indices = []
                        for local_idx in sg_posts:
                            if 0 <= local_idx < len(cluster.posts):
                                sg_actual_posts.append(cluster.posts[local_idx])
                                sg_actual_indices.append(cluster.post_indices[local_idx])

                        if len(sg_actual_posts) < 2:
                            continue

                        pain_types = [p.get("pain_type", "") for p in sg_actual_posts if p.get("pain_type")]
                        dominant_pain = max(set(pain_types), key=pain_types.count) if pain_types else ""

                        new_clusters.append(OpportunityCluster(
                            title=sg_name,
                            summary=f"Sub-cluster from '{cluster.title[:50]}'",
                            post_indices=sg_actual_indices,
                            posts=sg_actual_posts,
                            pain_type=dominant_pain,
                        ))

                    if new_clusters:
                        logger.info(
                            f"  Cluster '{cluster.title[:40]}' ({len(cluster.posts)} posts) "
                            f"→ split into {len(new_clusters)} sub-clusters"
                        )
                        return new_clusters
                    return [cluster]

                except Exception as e:
                    logger.warning(f"  Split failed for '{cluster.title[:40]}': {e}. Keeping as-is.")
                    return [cluster]

        split_results = await asyncio.gather(*[_split_one(c) for c in split_tasks])

        for sub_clusters in split_results:
            result.extend(sub_clusters)

        return result

    @observe(name="stage2-cluster")
    async def cluster(self, posts: list[dict], max_clusters: int = 0) -> list[OpportunityCluster]:
        """Cluster filtered posts into opportunity groups using embedding + HAC.

        Flow: embed -> HAC -> signal_score gate -> LLM name -> LLM review/merge.

        Args:
            max_clusters: If > 0, gate to top-N clusters by signal_score before
                          LLM naming/review (saves LLM calls on large inputs).
        """
        if not posts:
            return []

        if len(posts) <= 2:
            clusters = [
                OpportunityCluster(
                    title=post["title"],
                    summary=f"Pain point: {post['title']}",
                    post_indices=[i],
                    posts=[post],
                    pain_type=post.get("pain_type", ""),
                )
                for i, post in enumerate(posts)
            ]
            for c in clusters:
                c.signal_score = self._compute_signal_score(c)
            clusters.sort(key=lambda c: c.signal_score, reverse=True)
            return clusters

        # Stage 2a: Embed
        try:
            texts = [self._build_embedding_text(p) for p in posts]
            embeddings = await self.embedding.embed(texts)
            logger.info(f"Stage 2a: Embedded {len(posts)} posts ({embeddings.shape})")
        except Exception as e:
            logger.error(f"Stage 2a embedding failed: {e}. Falling back to 1:1 clusters.")
            await self._alert_embedding_failure(e)
            clusters = [
                OpportunityCluster(
                    title=post["title"],
                    summary=f"Pain point: {post['title']}",
                    post_indices=[i],
                    posts=[post],
                    pain_type=post.get("pain_type", ""),
                )
                for i, post in enumerate(posts)
            ]
            for c in clusters:
                c.signal_score = self._compute_signal_score(c)
            clusters.sort(key=lambda c: c.signal_score, reverse=True)
            if max_clusters > 0 and len(clusters) > max_clusters:
                logger.warning(
                    f"Stage 2 fallback gate: {len(clusters)} → {max_clusters} clusters "
                    f"(embedding unavailable, applying safety cap)"
                )
                clusters = clusters[:max_clusters]
            return clusters

        # Stage 2b: HAC
        groups = self._hac_cluster(embeddings)
        multi_count = sum(1 for g in groups if len(g) > 1)
        single_count = sum(1 for g in groups if len(g) == 1)
        logger.info(
            f"Stage 2b: HAC produced {len(groups)} clusters "
            f"({multi_count} multi-post, {single_count} single-post)"
        )

        # Build preliminary clusters with signal_score (no LLM title yet)
        clusters: list[OpportunityCluster] = []
        for i, group in enumerate(groups):
            group_posts = [posts[idx] for idx in group]
            pain_types = [p.get("pain_type", "") for p in group_posts if p.get("pain_type")]
            dominant_pain = max(set(pain_types), key=pain_types.count) if pain_types else ""

            clusters.append(OpportunityCluster(
                title=posts[group[0]]["title"],  # placeholder title
                summary=f"Pain point: {posts[group[0]]['title']}",
                post_indices=group,
                posts=group_posts,
                pain_type=dominant_pain,
            ))

        for c in clusters:
            c.signal_score = self._compute_signal_score(c)
        clusters.sort(key=lambda c: c.signal_score, reverse=True)

        # Gate: truncate to top-N before expensive LLM naming/review
        pre_gate_count = len(clusters)
        if max_clusters > 0 and len(clusters) > max_clusters:
            clusters = clusters[:max_clusters]
            logger.info(
                f"Stage 2 gate: {pre_gate_count} → {len(clusters)} clusters "
                f"(cutoff signal_score={clusters[-1].signal_score:.1f})"
            )

        # Rebuild groups list for naming (only gated clusters)
        gated_groups = [c.post_indices for c in clusters]

        # Stage 2c: LLM naming (only for gated clusters)
        name_results = await self._name_clusters(gated_groups, posts)
        name_map: dict[int, dict] = {r["index"]: r for r in name_results if "index" in r}

        for i, c in enumerate(clusters):
            if i in name_map:
                c.title = name_map[i].get("title", c.title)
                c.summary = name_map[i].get("summary", c.summary)
            elif len(c.posts) > 1:
                c.summary = f"Cluster of {len(c.posts)} related posts about: {c.title}"

        named_via_llm = sum(1 for i in range(len(clusters)) if i in name_map)
        logger.info(f"Stage 2c: Named {len(clusters)} clusters ({named_via_llm} via LLM)")

        # Stage 2c.5: LLM split large clusters
        pre_split_count = len(clusters)
        clusters = await self._split_large_clusters(clusters, posts)
        if len(clusters) != pre_split_count:
            logger.info(f"Stage 2c.5: {pre_split_count} → {len(clusters)} clusters after splitting")

        # Stage 2d: LLM review and merge (only gated clusters)
        clusters = await self._review_and_merge(clusters)
        logger.info(f"Stage 2d: Final cluster count after review: {len(clusters)}")

        # Recompute signal scores after merges and re-sort
        for c in clusters:
            c.signal_score = self._compute_signal_score(c)
        clusters.sort(key=lambda c: c.signal_score, reverse=True)

        if clusters:
            multi = sum(1 for c in clusters if len(c.posts) > 1)
            logger.info(
                f"Stage 2: Final output — {len(clusters)} clusters "
                f"({multi} multi-post), top signal_score={clusters[0].signal_score:.1f}"
            )

        return clusters
