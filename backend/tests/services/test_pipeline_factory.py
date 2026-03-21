from unittest.mock import patch, MagicMock

from app.collectors.hn_collector import HNCollector
from app.collectors.v2ex_collector import V2EXCollector
from app.collectors.rss_collector import RSSCollector
from app.collectors.reddit_collector import RedditCollector
from app.collectors.jike_collector import JikeCollector
from app.services.pipeline_factory import (
    create_collectors,
    DEFAULT_POSITIVE_KEYWORDS,
    DEFAULT_NEGATIVE_KEYWORDS,
    DEFAULT_POSITIVE_KEYWORDS_ZH,
    DEFAULT_NEGATIVE_KEYWORDS_ZH,
)


class TestCreateCollectors:
    def test_always_has_hn(self):
        """HN collector should always be created (no auth needed)."""
        with patch("app.services.pipeline_factory.settings") as mock_settings:
            mock_settings.v2ex_token = ""
            mock_settings.rsshub_url = "https://rsshub.app"
            mock_settings.jike_refresh_token = ""
            collectors = create_collectors()

        assert "hn" in collectors
        assert isinstance(collectors["hn"], HNCollector)

    def test_always_has_v2ex(self):
        """V2EX collector should always be created."""
        with patch("app.services.pipeline_factory.settings") as mock_settings:
            mock_settings.v2ex_token = ""
            mock_settings.rsshub_url = "https://rsshub.app"
            mock_settings.jike_refresh_token = ""
            collectors = create_collectors()

        assert "v2ex" in collectors
        assert isinstance(collectors["v2ex"], V2EXCollector)

    def test_always_has_rss(self):
        """RSS collector should always be created."""
        with patch("app.services.pipeline_factory.settings") as mock_settings:
            mock_settings.v2ex_token = ""
            mock_settings.rsshub_url = "https://rsshub.app"
            mock_settings.jike_refresh_token = ""
            collectors = create_collectors()

        assert "rss" in collectors
        assert isinstance(collectors["rss"], RSSCollector)

    def test_reddit_always_created(self):
        """Reddit collector uses public JSON endpoints — no credentials needed."""
        with patch("app.services.pipeline_factory.settings") as mock_settings:
            mock_settings.v2ex_token = ""
            mock_settings.rsshub_url = "https://rsshub.app"
            mock_settings.jike_refresh_token = ""
            collectors = create_collectors()

        assert "reddit" in collectors
        assert isinstance(collectors["reddit"], RedditCollector)

    def test_jike_requires_refresh_token(self):
        """Jike collector should only be created with refresh token."""
        with patch("app.services.pipeline_factory.settings") as mock_settings:
            mock_settings.v2ex_token = ""
            mock_settings.rsshub_url = "https://rsshub.app"
            mock_settings.jike_refresh_token = ""
            collectors = create_collectors()

        assert "jike" not in collectors

    def test_jike_created_with_token(self):
        """Jike collector should be created when refresh token is set."""
        with patch("app.services.pipeline_factory.settings") as mock_settings:
            mock_settings.v2ex_token = ""
            mock_settings.rsshub_url = "https://rsshub.app"
            mock_settings.jike_refresh_token = "my_refresh_token"
            with patch("app.collectors.jike_collector.TOKEN_CACHE_PATH") as mock_path:
                mock_path.exists.return_value = False
                collectors = create_collectors()

        assert "jike" in collectors
        assert isinstance(collectors["jike"], JikeCollector)

    def test_minimum_collectors(self):
        """With no optional credentials, should have always-on collectors."""
        with patch("app.services.pipeline_factory.settings") as mock_settings:
            mock_settings.v2ex_token = ""
            mock_settings.rsshub_url = "https://rsshub.app"
            mock_settings.jike_refresh_token = ""
            mock_settings.xiaohongshu_cookie = ""
            mock_settings.producthunt_token = ""
            mock_settings.twitter_api_key = ""
            collectors = create_collectors()

        # Always-on collectors: reddit, hn, v2ex, rss, github, stackoverflow,
        # devto, lobsters, discourse, freelancer, lemmy, juejin, sspai
        # (no jike/producthunt/xiaohongshu/twitter without keys)
        assert len(collectors) == 13

    def test_maximum_collectors(self):
        """With all credentials, should have all collectors."""
        with patch("app.services.pipeline_factory.settings") as mock_settings:
            mock_settings.v2ex_token = "tok"
            mock_settings.rsshub_url = "https://rsshub.app"
            mock_settings.jike_refresh_token = "refresh"
            mock_settings.github_token = "ghp_test"
            mock_settings.stackoverflow_api_key = "sokey"
            mock_settings.producthunt_token = "phtoken"
            mock_settings.xiaohongshu_cookie = "web_session=abc123"
            mock_settings.twitter_api_key = "twkey"
            with patch("app.collectors.jike_collector.TOKEN_CACHE_PATH") as mock_path:
                mock_path.exists.return_value = False
                collectors = create_collectors()

        assert len(collectors) == 17
        assert "reddit" in collectors
        assert "jike" in collectors
        assert "producthunt" in collectors
        assert "xiaohongshu" in collectors
        assert "twitter" in collectors


class TestKeywordLists:
    def test_en_positive_not_empty(self):
        assert len(DEFAULT_POSITIVE_KEYWORDS) > 10

    def test_en_negative_not_empty(self):
        assert len(DEFAULT_NEGATIVE_KEYWORDS) > 3

    def test_zh_positive_not_empty(self):
        assert len(DEFAULT_POSITIVE_KEYWORDS_ZH) > 10

    def test_zh_negative_not_empty(self):
        assert len(DEFAULT_NEGATIVE_KEYWORDS_ZH) > 3

    def test_no_duplicates_en(self):
        assert len(DEFAULT_POSITIVE_KEYWORDS) == len(set(DEFAULT_POSITIVE_KEYWORDS))
        assert len(DEFAULT_NEGATIVE_KEYWORDS) == len(set(DEFAULT_NEGATIVE_KEYWORDS))

    def test_no_duplicates_zh(self):
        assert len(DEFAULT_POSITIVE_KEYWORDS_ZH) == len(set(DEFAULT_POSITIVE_KEYWORDS_ZH))
        assert len(DEFAULT_NEGATIVE_KEYWORDS_ZH) == len(set(DEFAULT_NEGATIVE_KEYWORDS_ZH))

    def test_no_overlap_en(self):
        """Positive and negative keywords should not overlap."""
        pos = set(k.lower() for k in DEFAULT_POSITIVE_KEYWORDS)
        neg = set(k.lower() for k in DEFAULT_NEGATIVE_KEYWORDS)
        assert pos.isdisjoint(neg)

    def test_no_overlap_zh(self):
        """Chinese positive and negative keywords should not overlap."""
        pos = set(DEFAULT_POSITIVE_KEYWORDS_ZH)
        neg = set(DEFAULT_NEGATIVE_KEYWORDS_ZH)
        assert pos.isdisjoint(neg)
