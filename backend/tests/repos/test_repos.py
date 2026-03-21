import uuid
from unittest.mock import AsyncMock, MagicMock

from app.repos.raw_post_repo import RawPostRepo
from app.repos.opportunity_repo import OpportunityRepo
from app.repos.report_repo import ReportRepo
from app.repos.source_repo import SourceRepo
from app.repos.preference_repo import PreferenceRepo
from app.repos.feedback_repo import FeedbackRepo


def test_all_repos_instantiate():
    session = AsyncMock()
    assert RawPostRepo(session) is not None
    assert OpportunityRepo(session) is not None
    assert ReportRepo(session) is not None
    assert SourceRepo(session) is not None
    assert PreferenceRepo(session) is not None
    assert FeedbackRepo(session) is not None


def test_raw_post_repo_has_required_methods():
    repo = RawPostRepo(AsyncMock())
    assert hasattr(repo, "upsert_posts")
    assert hasattr(repo, "get_posts_since")
    assert hasattr(repo, "get_by_ids")


def test_opportunity_repo_has_required_methods():
    repo = OpportunityRepo(AsyncMock())
    assert hasattr(repo, "create")
    assert hasattr(repo, "create_many")
    assert hasattr(repo, "get_by_id")
    assert hasattr(repo, "list_opportunities")
    assert hasattr(repo, "update_status")
    assert hasattr(repo, "count")


def test_report_repo_has_required_methods():
    repo = ReportRepo(AsyncMock())
    assert hasattr(repo, "create")
    assert hasattr(repo, "get_by_date")
    assert hasattr(repo, "list_reports")


def test_source_repo_has_required_methods():
    repo = SourceRepo(AsyncMock())
    assert hasattr(repo, "create")
    assert hasattr(repo, "list_active")
    assert hasattr(repo, "delete")
    assert hasattr(repo, "list_all")


def test_preference_repo_has_required_methods():
    repo = PreferenceRepo(AsyncMock())
    assert hasattr(repo, "get_current")
    assert hasattr(repo, "create")
    assert hasattr(repo, "update_stated_profile")
    assert hasattr(repo, "update_learned_profile")


def test_feedback_repo_has_required_methods():
    repo = FeedbackRepo(AsyncMock())
    assert hasattr(repo, "create")
    assert hasattr(repo, "get_all")
    assert hasattr(repo, "count_since")
    assert hasattr(repo, "count_total")
