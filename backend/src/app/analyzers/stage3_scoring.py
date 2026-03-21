"""
Scoring anchors for Stage 3 deep analysis.

Provides data-grounded score ranges that constrain LLM scoring,
ensuring scores are backed by objective data rather than LLM hallucination.
"""


class ScoringAnchors:
    """Static methods for data-driven score anchor computation,
    score validation, confidence computation, and overall score calculation."""

    MAX_DEVIATION = 1.5

    @staticmethod
    def pain_anchor(pain_points: list[dict], data_signals: dict) -> tuple[int, int]:
        """Compute score anchor range for pain severity dimension.

        Higher range = more severe, widespread pain.
        """
        blocking_count = sum(1 for p in pain_points if p.get("severity") == "blocking")
        painful_count = sum(1 for p in pain_points if p.get("severity") == "painful")
        engagement = data_signals.get("total_upvotes", 0) + data_signals.get("total_comments", 0)

        if blocking_count >= 2 or (blocking_count >= 1 and engagement > 200):
            return (7, 9)
        elif painful_count >= 2 or engagement > 100:
            return (5, 7)
        elif engagement > 30:
            return (3, 5)
        else:
            return (1, 4)

    @staticmethod
    def market_anchor(data_signals: dict) -> tuple[int, int]:
        """Compute score anchor range for market validation dimension.

        Higher range = stronger cross-platform signal of market demand.
        Considers both breadth (platforms, post count) and intensity
        (high engagement on single posts).
        """
        platform_count = data_signals.get("platform_count", 1)
        post_count = data_signals.get("post_count", 1)
        max_post_score = data_signals.get("max_single_post_score", 0)
        total_engagement = (
            data_signals.get("total_upvotes", 0)
            + data_signals.get("total_comments", 0)
        )

        if platform_count >= 4 and post_count >= 15:
            return (7, 9)
        elif platform_count >= 3 or post_count >= 10:
            return (5, 7)
        elif platform_count >= 2 or post_count >= 5:
            return (3, 5)
        elif max_post_score >= 200 or total_engagement >= 300:
            # Few posts but viral engagement — strong demand signal
            return (4, 6)
        elif max_post_score >= 50 or total_engagement >= 100:
            return (3, 5)
        else:
            return (1, 4)

    @staticmethod
    def competition_anchor(competitors: list[dict]) -> tuple[int, int]:
        """Compute score anchor range for competition dimension.

        Note: HIGH score = GOOD (less competition, more opportunity).
        """
        competitor_count = len(competitors)
        has_free = any(
            "free" in c.get("pricing", "").lower() or "open source" in c.get("pricing", "").lower()
            for c in competitors
        )

        if competitor_count == 0:
            return (8, 10)
        elif competitor_count <= 2 and not has_free:
            return (6, 8)
        elif competitor_count <= 4:
            return (4, 6)
        else:
            return (1, 4)

    @staticmethod
    def timing_anchor(
        data_signals: dict,
        trend_direction: str | None,
        timing_signals: dict | None,
    ) -> tuple[int, int]:
        """Compute score anchor range for timing dimension.

        Higher range = better timing (recent, trending, active development).
        """
        avg_age = data_signals.get("avg_post_age_days")
        trend = trend_direction
        has_recent_dev = bool(
            timing_signals
            and timing_signals.get("recent_developments", "None found") != "None found"
        )

        if avg_age is not None and avg_age < 7 and trend in ("new", "rising") and has_recent_dev:
            return (7, 9)
        elif avg_age is not None and avg_age < 14 and trend != "declining":
            return (5, 7)
        elif trend == "declining":
            return (1, 3)
        else:
            return (3, 5)

    @staticmethod
    def monetization_anchor(
        pay_signals: list,
        pricing_landscape: str,
        monetization_evidence: dict | None,
    ) -> tuple[int, int]:
        """Compute score anchor range for monetization potential dimension.

        Higher range = stronger evidence of willingness to pay.
        """
        pay_signal_count = len(pay_signals)
        has_pricing_data = bool(pricing_landscape)
        has_paying_examples = bool(
            monetization_evidence and monetization_evidence.get("paying_user_signals")
        )

        if pay_signal_count >= 2 and has_paying_examples:
            return (7, 9)
        elif pay_signal_count >= 1 or has_pricing_data:
            return (4, 6)
        else:
            return (2, 4)

    @staticmethod
    def feasibility_anchor(
        competitors: list[dict],
        open_source_options: list[dict],
    ) -> tuple[int, int]:
        """Compute score anchor range for feasibility dimension.

        More building blocks (OSS options) and existing competitors
        indicate a solvable problem = higher feasibility floor.
        """
        oss_count = len(open_source_options)
        has_competitors = len(competitors) > 0

        if oss_count >= 3:
            return (5, 8)
        elif oss_count >= 1:
            return (4, 7)
        elif has_competitors:
            return (3, 6)
        else:
            return (2, 5)

    @staticmethod
    def validate_scores(scores: dict, anchors: dict) -> dict:
        """Clamp LLM-assigned scores to within MAX_DEVIATION of anchor ranges.

        Returns a new dict with clamped scores; does not mutate the input.
        """
        result = dict(scores)
        for dim in ["pain", "market", "competition", "feasibility", "timing", "monetization"]:
            if dim not in anchors:
                continue
            low, high = anchors[dim]
            key = f"{dim}_score"
            try:
                score = float(result.get(key, 5.0))
            except (TypeError, ValueError):
                score = 5.0
            clamped = max(low - ScoringAnchors.MAX_DEVIATION, min(high + ScoringAnchors.MAX_DEVIATION, score))
            if clamped != score:
                result[key] = round(clamped, 1)
        return result

    @staticmethod
    def compute_confidence(anchors: dict) -> str:
        """Compute confidence level based on how narrow the anchor ranges are.

        Narrower ranges = more data-grounded = higher confidence.
        """
        if not anchors:
            return "low"
        widths = [high - low for low, high in anchors.values()]
        avg_width = sum(widths) / len(widths)
        if avg_width <= 2.5:
            return "high"
        elif avg_width <= 2.8:
            return "medium"
        else:
            return "low"

    @staticmethod
    def compute_overall(scores: dict) -> float:
        """Compute weighted overall score from individual dimension scores.

        Weights: pain=2.5, market=1.5, competition=1.0, feasibility=1.5,
                 timing=1.0, monetization=1.0, preference_match=1.5
        Total weight = 10.0, so overall range is 0-100.
        """
        overall = (
            scores.get("pain_score", 0) * 2.5
            + scores.get("market_score", 0) * 1.5
            + scores.get("competition_score", 0) * 1.0
            + scores.get("feasibility_score", 0) * 1.5
            + scores.get("timing_score", 0) * 1.0
            + scores.get("monetization_score", 0) * 1.0
            + scores.get("preference_match_score", 0) * 1.5
        )
        return round(overall, 1)

    @staticmethod
    def normalize_batch(opportunities: list[dict], floor: float = 20, ceiling: float = 95) -> None:
        """Normalize overall_score using quantile ranking for even distribution.

        Instead of linear interpolation (which preserves clustered distributions),
        this maps each opportunity's rank position to an evenly-spaced score
        between floor and ceiling. Guarantees visual differentiation regardless
        of how tight the raw score distribution is.

        Ties receive the average of their positional scores.
        """
        if len(opportunities) < 2:
            return

        # Sort by raw score to determine rank
        sorted_opps = sorted(opportunities, key=lambda o: o.get("overall_score", 0))
        n = len(sorted_opps)

        # All same score → assign midpoint
        if sorted_opps[0].get("overall_score", 0) == sorted_opps[-1].get("overall_score", 0):
            mid = round((floor + ceiling) / 2, 1)
            for o in opportunities:
                o["overall_score"] = mid
            return

        # Assign evenly-spaced scores based on rank position
        # Handle ties: group by raw score, assign average positional score
        i = 0
        while i < n:
            j = i
            raw = sorted_opps[i].get("overall_score", 0)
            while j < n and sorted_opps[j].get("overall_score", 0) == raw:
                j += 1
            # Average positional score for this tie group
            avg_score = sum(
                floor + (k / (n - 1)) * (ceiling - floor) for k in range(i, j)
            ) / (j - i)
            for k in range(i, j):
                sorted_opps[k]["overall_score"] = round(avg_score, 1)
            i = j
