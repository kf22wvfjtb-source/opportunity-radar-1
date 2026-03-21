from app.services.seed import (
    TIER1_SUBREDDITS, TIER2_SUBREDDITS, HN_SOURCES, V2EX_SOURCES,
    RSS_SOURCES, JIKE_SOURCES, GITHUB_SOURCES, PH_SOURCES, XHS_SOURCES,
    _PLATFORM_SOURCES,
)


def test_tier1_has_expected_subreddits():
    identifiers = [s["identifier"] for s in TIER1_SUBREDDITS]
    # Original tech subreddits
    assert "SaaS" in identifiers
    assert "startups" in identifiers
    assert "webdev" in identifiers
    assert "selfhosted" in identifiers
    assert "devops" in identifiers
    assert "sideproject" in identifiers
    assert "indiehackers" in identifiers
    # Life/consumer verticals
    assert "parenting" in identifiers
    assert "personalfinance" in identifiers
    assert "homeimprovement" in identifiers
    # Industry/business verticals
    assert "ecommerce" in identifiers
    assert len(TIER1_SUBREDDITS) == 26


def test_tier2_has_expected_subreddits():
    identifiers = [s["identifier"] for s in TIER2_SUBREDDITS]
    assert "ProductManagement" in identifiers
    assert "automation" in identifiers
    assert "AppIdeas" in identifiers
    assert "microsaas" in identifiers
    # Life verticals
    assert "SkincareAddiction" in identifiers
    assert "languagelearning" in identifiers
    assert len(TIER2_SUBREDDITS) == 25


def test_all_reddit_sources_have_required_fields():
    for source in TIER1_SUBREDDITS + TIER2_SUBREDDITS:
        assert "platform" in source
        assert "name" in source
        assert "identifier" in source
        assert "tier" in source
        assert "config" in source
        assert source["platform"] == "reddit"


def test_no_duplicate_identifiers_within_platform():
    for platform, (main_list, tier2_list) in _PLATFORM_SOURCES.items():
        all_sources = list(main_list)
        if tier2_list:
            all_sources.extend(tier2_list)
        ids = [s["identifier"] for s in all_sources]
        assert len(ids) == len(set(ids)), f"{platform} has duplicate identifiers"


def test_all_configs_have_limits():
    for source in TIER1_SUBREDDITS + TIER2_SUBREDDITS:
        assert "hot_limit" in source["config"]
        assert "new_limit" in source["config"]


def test_hn_sources_structure():
    assert len(HN_SOURCES) == 6
    identifiers = [s["identifier"] for s in HN_SOURCES]
    assert "topstories" in identifiers
    assert "askstories" in identifiers
    assert "showstories" in identifiers
    for source in HN_SOURCES:
        assert source["platform"] == "hn"
        assert "hot_limit" in source["config"]


def test_v2ex_sources_structure():
    assert len(V2EX_SOURCES) == 9
    identifiers = [s["identifier"] for s in V2EX_SOURCES]
    assert "create" in identifiers
    assert "programmer" in identifiers
    assert "qna" in identifiers
    for source in V2EX_SOURCES:
        assert source["platform"] == "v2ex"
        assert "hot_limit" in source["config"]


def test_rss_sources_structure():
    assert len(RSS_SOURCES) >= 30  # 22 tier1 + 9 tier2
    for source in RSS_SOURCES:
        assert source["platform"] == "rss"
        assert "hot_limit" in source["config"]
        assert "language" in source["config"]
        assert source["config"]["language"] in ("zh", "en")


def test_rss_sources_have_tiers():
    tier1 = [s for s in RSS_SOURCES if s["tier"] == 1]
    tier2 = [s for s in RSS_SOURCES if s["tier"] == 2]
    assert len(tier1) >= 20
    assert len(tier2) >= 9


def test_rss_sources_include_rsshub_routes():
    identifiers = [s["identifier"] for s in RSS_SOURCES]
    # 36Kr via RSSHub
    assert "36kr/information/happy_life" in identifiers
    assert "36kr/information/travel" in identifiers
    # iFanr via RSSHub
    assert "ifanr/index" in identifiers
    # Coolapk via RSSHub
    assert "coolapk/hot" in identifiers


def test_jike_sources_structure():
    assert len(JIKE_SOURCES) == 11
    for source in JIKE_SOURCES:
        assert source["platform"] == "jike"
        assert "hot_limit" in source["config"]
        assert "language" in source["config"]
        assert source["config"]["language"] == "zh"


def test_jike_sources_have_tiers():
    tier1 = [s for s in JIKE_SOURCES if s["tier"] == 1]
    tier2 = [s for s in JIKE_SOURCES if s["tier"] == 2]
    assert len(tier1) == 8
    assert len(tier2) == 3


def test_jike_sources_identifiers():
    identifiers = [s["identifier"] for s in JIKE_SOURCES]
    # Search queries
    assert "search:有没有工具" in identifiers
    assert "search:AI工具" in identifiers
    assert "search:不方便" in identifiers
    # Topic IDs
    assert "59fc1b0b86ebf4001104608d" in identifiers
    assert "564c2ce508987312006e2326" in identifiers


def test_github_sources_structure():
    assert len(GITHUB_SOURCES) == 30
    for source in GITHUB_SOURCES:
        assert source["platform"] == "github"
        assert "hot_limit" in source["config"]


def test_github_sources_have_tiers():
    tier1 = [s for s in GITHUB_SOURCES if s["tier"] == 1]
    tier2 = [s for s in GITHUB_SOURCES if s["tier"] == 2]
    assert len(tier1) == 20
    assert len(tier2) == 10


def test_github_sources_unique_identifiers():
    ids = [s["identifier"] for s in GITHUB_SOURCES]
    assert len(ids) == len(set(ids)), "GitHub sources must have unique identifiers"


def test_github_sources_cover_all_modes():
    modes = set(s["config"]["type"] for s in GITHUB_SOURCES)
    assert modes == {"search", "discussion", "repo_issues", "trending"}


def test_github_sources_signal_types():
    signal_types = set(s["config"].get("signal_type", "") for s in GITHUB_SOURCES)
    expected = {
        "demand_gap", "alternative", "workaround", "abandoned",
        "feature_gap", "unresolved_pain", "trending",
        "discussion", "repo_monitor", "trending_repo",
    }
    assert signal_types == expected


def test_ph_sources_structure():
    assert len(PH_SOURCES) == 12
    identifiers = [s["identifier"] for s in PH_SOURCES]
    assert "health-fitness" in identifiers
    assert "education" in identifiers
    assert "fintech" in identifiers


def test_xhs_sources_structure():
    assert len(XHS_SOURCES) == 13
    for source in XHS_SOURCES:
        assert source["platform"] == "xiaohongshu"
        assert source["identifier"].startswith("search:")
    identifiers = [s["identifier"] for s in XHS_SOURCES]
    assert "search:宝藏App" in identifiers
    assert "search:育儿好物App" in identifiers


def test_platform_sources_complete():
    """All platforms are registered in _PLATFORM_SOURCES."""
    expected_platforms = {
        "reddit", "hn", "v2ex", "jike", "rss", "github",
        "stackoverflow", "producthunt", "devto", "lobsters",
        "discourse", "freelancer", "lemmy", "juejin", "sspai",
        "xiaohongshu", "twitter",
    }
    assert set(_PLATFORM_SOURCES.keys()) == expected_platforms


def test_total_source_count():
    """Verify we have a healthy number of sources."""
    total = 0
    for main_list, tier2_list in _PLATFORM_SOURCES.values():
        total += len(main_list)
        if tier2_list:
            total += len(tier2_list)
    assert total >= 210, f"Expected 210+ sources, got {total}"
