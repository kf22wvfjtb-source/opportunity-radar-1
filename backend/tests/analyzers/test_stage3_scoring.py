import pytest
from app.analyzers.stage3_scoring import ScoringAnchors


class TestPainAnchor:
    def test_high_pain_blocking_with_engagement(self):
        pain_points = [{"severity": "blocking"}, {"severity": "blocking"}]
        data_signals = {"total_upvotes": 50, "total_comments": 20}
        low, high = ScoringAnchors.pain_anchor(pain_points, data_signals)
        assert low == 7 and high == 9

    def test_high_pain_single_blocking_high_engagement(self):
        pain_points = [{"severity": "blocking"}]
        data_signals = {"total_upvotes": 150, "total_comments": 60}
        low, high = ScoringAnchors.pain_anchor(pain_points, data_signals)
        assert low == 7 and high == 9

    def test_medium_pain(self):
        pain_points = [{"severity": "painful"}, {"severity": "painful"}]
        data_signals = {"total_upvotes": 30, "total_comments": 10}
        low, high = ScoringAnchors.pain_anchor(pain_points, data_signals)
        assert low == 5 and high == 7

    def test_medium_pain_high_engagement(self):
        pain_points = [{"severity": "annoying"}]
        data_signals = {"total_upvotes": 80, "total_comments": 30}
        low, high = ScoringAnchors.pain_anchor(pain_points, data_signals)
        assert low == 5 and high == 7

    def test_moderate_engagement(self):
        pain_points = [{"severity": "annoying"}]
        data_signals = {"total_upvotes": 25, "total_comments": 10}
        low, high = ScoringAnchors.pain_anchor(pain_points, data_signals)
        assert low == 3 and high == 5

    def test_low_pain(self):
        pain_points = [{"severity": "annoying"}]
        data_signals = {"total_upvotes": 5, "total_comments": 2}
        low, high = ScoringAnchors.pain_anchor(pain_points, data_signals)
        assert low == 1 and high == 4

    def test_empty_pain_points(self):
        pain_points = []
        data_signals = {"total_upvotes": 5, "total_comments": 2}
        low, high = ScoringAnchors.pain_anchor(pain_points, data_signals)
        assert low == 1 and high == 4

    def test_empty_data_signals(self):
        pain_points = [{"severity": "blocking"}, {"severity": "blocking"}]
        data_signals = {}
        low, high = ScoringAnchors.pain_anchor(pain_points, data_signals)
        assert low == 7 and high == 9


class TestMarketAnchor:
    def test_high_market(self):
        data_signals = {"platform_count": 4, "post_count": 20}
        low, high = ScoringAnchors.market_anchor(data_signals)
        assert low == 7 and high == 9

    def test_medium_high_market_by_platforms(self):
        data_signals = {"platform_count": 3, "post_count": 3}
        low, high = ScoringAnchors.market_anchor(data_signals)
        assert low == 5 and high == 7

    def test_medium_high_market_by_posts(self):
        data_signals = {"platform_count": 1, "post_count": 10}
        low, high = ScoringAnchors.market_anchor(data_signals)
        assert low == 5 and high == 7

    def test_medium_market(self):
        data_signals = {"platform_count": 2, "post_count": 3}
        low, high = ScoringAnchors.market_anchor(data_signals)
        assert low == 3 and high == 5

    def test_low_market(self):
        data_signals = {"platform_count": 1, "post_count": 2}
        low, high = ScoringAnchors.market_anchor(data_signals)
        assert low == 1 and high == 4

    def test_empty_signals(self):
        data_signals = {}
        low, high = ScoringAnchors.market_anchor(data_signals)
        assert low == 1 and high == 4


class TestCompetitionAnchor:
    def test_blue_ocean(self):
        competitors = []
        low, high = ScoringAnchors.competition_anchor(competitors)
        assert low == 8 and high == 10

    def test_few_paid_competitors(self):
        competitors = [{"pricing": "$10/mo"}, {"pricing": "$20/mo"}]
        low, high = ScoringAnchors.competition_anchor(competitors)
        assert low == 6 and high == 8

    def test_few_competitors_with_free(self):
        competitors = [{"pricing": "Free"}, {"pricing": "$10/mo"}]
        low, high = ScoringAnchors.competition_anchor(competitors)
        assert low == 4 and high == 6

    def test_moderate_competition(self):
        competitors = [{"pricing": "Free"}, {"pricing": "$10/mo"},
                       {"pricing": "$20/mo"}, {"pricing": "$5/mo"}]
        low, high = ScoringAnchors.competition_anchor(competitors)
        assert low == 4 and high == 6

    def test_red_ocean(self):
        competitors = [{"pricing": "Free"}, {"pricing": "$10/mo"}, {"pricing": "$5/mo"},
                       {"pricing": "Open Source"}, {"pricing": "$20/mo"}]
        low, high = ScoringAnchors.competition_anchor(competitors)
        assert low == 1 and high == 4

    def test_open_source_counts_as_free(self):
        competitors = [{"pricing": "Open Source"}, {"pricing": "$10/mo"}]
        low, high = ScoringAnchors.competition_anchor(competitors)
        assert low == 4 and high == 6

    def test_missing_pricing_field(self):
        competitors = [{"name": "CompetitorA"}]
        low, high = ScoringAnchors.competition_anchor(competitors)
        assert low == 6 and high == 8


class TestTimingAnchor:
    def test_hot_timing(self):
        data_signals = {"avg_post_age_days": 3.0}
        timing_signals = {"recent_developments": "New launch in space"}
        low, high = ScoringAnchors.timing_anchor(data_signals, "rising", timing_signals)
        assert low == 7 and high == 9

    def test_hot_timing_new_trend(self):
        data_signals = {"avg_post_age_days": 5.0}
        timing_signals = {"recent_developments": "Major funding round"}
        low, high = ScoringAnchors.timing_anchor(data_signals, "new", timing_signals)
        assert low == 7 and high == 9

    def test_moderate_timing(self):
        data_signals = {"avg_post_age_days": 10.0}
        timing_signals = {"recent_developments": "Some updates"}
        low, high = ScoringAnchors.timing_anchor(data_signals, "stable", timing_signals)
        assert low == 5 and high == 7

    def test_declining(self):
        data_signals = {"avg_post_age_days": 30.0}
        timing_signals = {"recent_developments": "None found"}
        low, high = ScoringAnchors.timing_anchor(data_signals, "declining", timing_signals)
        assert low == 1 and high == 3

    def test_no_age_data_stable(self):
        data_signals = {}
        timing_signals = None
        low, high = ScoringAnchors.timing_anchor(data_signals, "stable", timing_signals)
        assert low == 3 and high == 5

    def test_no_age_data_declining(self):
        data_signals = {}
        timing_signals = None
        low, high = ScoringAnchors.timing_anchor(data_signals, "declining", timing_signals)
        assert low == 1 and high == 3

    def test_none_trend(self):
        data_signals = {"avg_post_age_days": 20.0}
        timing_signals = None
        low, high = ScoringAnchors.timing_anchor(data_signals, None, timing_signals)
        assert low == 3 and high == 5

    def test_recent_but_no_developments(self):
        """Recent posts + rising trend but no recent_developments => not top tier"""
        data_signals = {"avg_post_age_days": 3.0}
        timing_signals = {"recent_developments": "None found"}
        low, high = ScoringAnchors.timing_anchor(data_signals, "rising", timing_signals)
        assert low == 5 and high == 7


class TestMonetizationAnchor:
    def test_strong_signals(self):
        pay_signals = ["would pay $20/mo", "shut up and take my money"]
        monetization_evidence = {"paying_user_signals": "Users pay $15/mo for X"}
        pricing_landscape = "Typical SaaS pricing $10-30/mo"
        low, high = ScoringAnchors.monetization_anchor(pay_signals, pricing_landscape, monetization_evidence)
        assert low == 7 and high == 9

    def test_moderate_signals(self):
        pay_signals = ["would pay for this"]
        monetization_evidence = None
        pricing_landscape = "SaaS pricing $10-20/mo"
        low, high = ScoringAnchors.monetization_anchor(pay_signals, pricing_landscape, monetization_evidence)
        assert low == 4 and high == 6

    def test_pricing_data_only(self):
        pay_signals = []
        monetization_evidence = None
        pricing_landscape = "Competitors charge $5-15/mo"
        low, high = ScoringAnchors.monetization_anchor(pay_signals, pricing_landscape, monetization_evidence)
        assert low == 4 and high == 6

    def test_weak_signals(self):
        pay_signals = []
        monetization_evidence = None
        pricing_landscape = ""
        low, high = ScoringAnchors.monetization_anchor(pay_signals, pricing_landscape, monetization_evidence)
        assert low == 2 and high == 4

    def test_none_monetization_evidence(self):
        pay_signals = ["would pay $50"]
        monetization_evidence = {"paying_user_signals": None}
        pricing_landscape = ""
        low, high = ScoringAnchors.monetization_anchor(pay_signals, pricing_landscape, monetization_evidence)
        assert low == 4 and high == 6


class TestValidateScores:
    def test_clamp_outlier(self):
        scores = {"pain_score": 9.5, "market_score": 3.0}
        anchors = {"pain": (5, 7), "market": (3, 5)}
        result = ScoringAnchors.validate_scores(scores, anchors)
        assert result["pain_score"] == 8.5  # clamped to 7 + 1.5

    def test_within_range_unchanged(self):
        scores = {"pain_score": 6.0}
        anchors = {"pain": (5, 7)}
        result = ScoringAnchors.validate_scores(scores, anchors)
        assert result["pain_score"] == 6.0

    def test_clamp_below_range(self):
        scores = {"pain_score": 1.0}
        anchors = {"pain": (5, 7)}
        result = ScoringAnchors.validate_scores(scores, anchors)
        assert result["pain_score"] == 3.5  # clamped to 5 - 1.5

    def test_multiple_dimensions(self):
        scores = {
            "pain_score": 9.0,
            "market_score": 1.0,
            "competition_score": 5.0,
            "timing_score": 8.0,
            "monetization_score": 3.0,
        }
        anchors = {
            "pain": (5, 7),
            "market": (5, 7),
            "competition": (4, 6),
            "timing": (3, 5),
            "monetization": (2, 4),
        }
        result = ScoringAnchors.validate_scores(scores, anchors)
        assert result["pain_score"] == 8.5
        assert result["market_score"] == 3.5
        assert result["competition_score"] == 5.0  # within range
        assert result["timing_score"] == 6.5  # clamped to 5 + 1.5
        assert result["monetization_score"] == 3.0  # within extended range

    def test_missing_anchor_dimension_unchanged(self):
        scores = {"pain_score": 9.0, "feasibility_score": 7.0}
        anchors = {"pain": (5, 7)}
        result = ScoringAnchors.validate_scores(scores, anchors)
        assert result["pain_score"] == 8.5
        assert result["feasibility_score"] == 7.0  # no anchor for feasibility

    def test_original_scores_not_mutated(self):
        scores = {"pain_score": 9.5}
        anchors = {"pain": (5, 7)}
        result = ScoringAnchors.validate_scores(scores, anchors)
        assert scores["pain_score"] == 9.5  # original unchanged
        assert result["pain_score"] == 8.5


class TestComputeConfidence:
    def test_high_confidence(self):
        anchors = {"pain": (7, 9), "market": (6, 8), "competition": (5, 7)}
        assert ScoringAnchors.compute_confidence(anchors) == "high"

    def test_medium_confidence(self):
        # avg_width = (3+2+3)/3 = 2.67 → medium (<=2.8)
        anchors = {"pain": (5, 8), "market": (6, 8), "competition": (3, 6)}
        assert ScoringAnchors.compute_confidence(anchors) == "medium"

    def test_low_confidence(self):
        # avg_width = (3+3+3)/3 = 3.0 → low (>2.8)
        anchors = {"pain": (5, 8), "market": (4, 7), "competition": (3, 6)}
        assert ScoringAnchors.compute_confidence(anchors) == "low"

    def test_empty_anchors(self):
        assert ScoringAnchors.compute_confidence({}) == "low"

    def test_single_narrow_anchor(self):
        anchors = {"pain": (7, 9)}
        assert ScoringAnchors.compute_confidence(anchors) == "high"

    def test_boundary_width_2(self):
        # avg_width = 2.0 exactly => "high"
        anchors = {"pain": (5, 7), "market": (4, 6)}
        assert ScoringAnchors.compute_confidence(anchors) == "high"

    def test_boundary_width_3(self):
        # avg_width = 3.0 exactly => "low" (>2.8)
        anchors = {"pain": (4, 7), "market": (3, 6)}
        assert ScoringAnchors.compute_confidence(anchors) == "low"


class TestOverallScore:
    def test_formula(self):
        scores = {
            "pain_score": 8.0, "market_score": 6.0, "competition_score": 5.0,
            "feasibility_score": 7.0, "timing_score": 6.0,
            "monetization_score": 5.0, "preference_match_score": 7.0,
        }
        result = ScoringAnchors.compute_overall(scores)
        expected = round(8*2.5 + 6*1.5 + 5*1.0 + 7*1.5 + 6*1.0 + 5*1.0 + 7*1.5, 1)
        assert result == expected

    def test_all_zeros(self):
        scores = {
            "pain_score": 0, "market_score": 0, "competition_score": 0,
            "feasibility_score": 0, "timing_score": 0,
            "monetization_score": 0, "preference_match_score": 0,
        }
        assert ScoringAnchors.compute_overall(scores) == 0.0

    def test_all_tens(self):
        scores = {
            "pain_score": 10, "market_score": 10, "competition_score": 10,
            "feasibility_score": 10, "timing_score": 10,
            "monetization_score": 10, "preference_match_score": 10,
        }
        # Total weight = 2.5+1.5+1.0+1.5+1.0+1.0+1.5 = 10.0
        assert ScoringAnchors.compute_overall(scores) == 100.0

    def test_missing_scores_default_to_zero(self):
        scores = {"pain_score": 8.0}
        result = ScoringAnchors.compute_overall(scores)
        assert result == round(8.0 * 2.5, 1)

    def test_rounding(self):
        scores = {
            "pain_score": 7.3, "market_score": 5.7, "competition_score": 4.1,
            "feasibility_score": 6.9, "timing_score": 5.5,
            "monetization_score": 4.8, "preference_match_score": 6.2,
        }
        expected = round(
            7.3*2.5 + 5.7*1.5 + 4.1*1.0 + 6.9*1.5 + 5.5*1.0 + 4.8*1.0 + 6.2*1.5,
            1
        )
        assert ScoringAnchors.compute_overall(scores) == expected


class TestNormalizeBatch:
    def test_even_distribution(self):
        """Quantile normalization should produce evenly spaced scores."""
        opps = [{"overall_score": s} for s in [52, 54, 55, 58, 65]]
        ScoringAnchors.normalize_batch(opps)
        scores = [o["overall_score"] for o in opps]
        # Rank 0→20, Rank 1→38.75, Rank 2→57.5, Rank 3→76.25, Rank 4→95
        assert scores[0] == 20.0
        assert scores[-1] == 95.0
        # Evenly spaced: each gap should be equal
        gaps = [scores[i+1] - scores[i] for i in range(len(scores)-1)]
        assert all(abs(g - gaps[0]) < 0.2 for g in gaps)

    def test_tight_cluster_still_spreads(self):
        """Even if raw scores differ by <1 point, output should span full range."""
        opps = [{"overall_score": s} for s in [60.0, 60.3, 60.5, 60.8, 61.0]]
        ScoringAnchors.normalize_batch(opps)
        scores = [o["overall_score"] for o in opps]
        assert scores[0] == 20.0
        assert scores[-1] == 95.0

    def test_ties_get_same_score(self):
        """Tied raw scores should receive the same normalized score."""
        opps = [{"overall_score": s} for s in [50, 60, 60, 70]]
        ScoringAnchors.normalize_batch(opps)
        scores = [o["overall_score"] for o in opps]
        assert scores[0] == 20.0   # rank 0
        assert scores[1] == scores[2]  # tied
        assert scores[3] == 95.0   # rank 3
        # Tied score = average of positions 1 and 2: (45 + 70) / 2 = 57.5
        assert scores[1] == 57.5

    def test_all_same_score(self):
        """All identical scores should get the midpoint."""
        opps = [{"overall_score": 55} for _ in range(5)]
        ScoringAnchors.normalize_batch(opps)
        for o in opps:
            assert o["overall_score"] == 57.5  # (20 + 95) / 2

    def test_single_item_unchanged(self):
        """A single opportunity should not be modified."""
        opps = [{"overall_score": 42}]
        ScoringAnchors.normalize_batch(opps)
        assert opps[0]["overall_score"] == 42

    def test_two_items(self):
        """Two items should map to floor and ceiling."""
        opps = [{"overall_score": 30}, {"overall_score": 31}]
        ScoringAnchors.normalize_batch(opps)
        assert opps[0]["overall_score"] == 20.0
        assert opps[1]["overall_score"] == 95.0

    def test_preserves_ordering(self):
        """Normalized scores must preserve the original ordering."""
        import random
        raw = [random.uniform(40, 70) for _ in range(20)]
        opps = [{"overall_score": s} for s in raw]
        original_order = sorted(range(len(opps)), key=lambda i: raw[i])
        ScoringAnchors.normalize_batch(opps)
        normalized = [opps[i]["overall_score"] for i in original_order]
        for i in range(len(normalized) - 1):
            assert normalized[i] <= normalized[i+1]

    def test_custom_floor_ceiling(self):
        """Custom floor/ceiling parameters should be respected."""
        opps = [{"overall_score": 10}, {"overall_score": 20}, {"overall_score": 30}]
        ScoringAnchors.normalize_batch(opps, floor=0, ceiling=100)
        assert opps[0]["overall_score"] == 0.0
        assert opps[1]["overall_score"] == 50.0
        assert opps[2]["overall_score"] == 100.0
