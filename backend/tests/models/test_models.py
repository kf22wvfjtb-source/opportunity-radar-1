"""Tests for SQLAlchemy models - table names, instantiation, and defaults."""
import uuid
from datetime import date, datetime, timezone

from app.models.raw_post import RawPost
from app.models.opportunity import Opportunity
from app.models.daily_report import DailyReport
from app.models.feedback import OpportunityFeedback
from app.models.preference import UserPreferenceProfile
from app.models.source import Source
from app.models.opportunity_link import OpportunityLink
from app.models.database import Base


class TestTableNames:
    """Verify all model classes have correct __tablename__."""

    def test_raw_post_tablename(self):
        assert RawPost.__tablename__ == "raw_posts"

    def test_opportunity_tablename(self):
        assert Opportunity.__tablename__ == "opportunities"

    def test_daily_report_tablename(self):
        assert DailyReport.__tablename__ == "daily_reports"

    def test_feedback_tablename(self):
        assert OpportunityFeedback.__tablename__ == "opportunity_feedback"

    def test_preference_tablename(self):
        assert UserPreferenceProfile.__tablename__ == "user_preference_profiles"

    def test_source_tablename(self):
        assert Source.__tablename__ == "sources"


class TestModelInstantiation:
    """Verify models can be instantiated with required fields."""

    def test_raw_post_instantiation(self):
        post = RawPost(
            source="reddit",
            source_id="abc123",
            community="SaaS",
            title="Test post",
        )
        assert post.source == "reddit"
        assert post.source_id == "abc123"
        assert post.community == "SaaS"
        assert post.title == "Test post"

    def test_opportunity_instantiation(self):
        opp = Opportunity(title="Build a SaaS tool")
        assert opp.title == "Build a SaaS tool"

    def test_daily_report_instantiation(self):
        report = DailyReport(report_date=date(2026, 1, 15))
        assert report.report_date == date(2026, 1, 15)

    def test_feedback_instantiation(self):
        opp_id = uuid.uuid4()
        feedback = OpportunityFeedback(
            opportunity_id=opp_id, action="interested"
        )
        assert feedback.opportunity_id == opp_id
        assert feedback.action == "interested"

    def test_preference_instantiation(self):
        pref = UserPreferenceProfile()
        assert pref is not None

    def test_source_instantiation(self):
        src = Source(
            platform="reddit",
            name="r/SaaS",
            identifier="SaaS",
        )
        assert src.platform == "reddit"
        assert src.name == "r/SaaS"
        assert src.identifier == "SaaS"


class TestFieldDefaults:
    """Verify key field defaults work correctly at column level.

    SQLAlchemy 2.0 column defaults are applied at INSERT time, not during
    Python __init__. We verify defaults are configured on the Column objects.
    """

    def test_raw_post_score_default(self):
        col = RawPost.__table__.c.score
        assert col.default is not None
        assert col.default.arg == 0

    def test_raw_post_num_comments_default(self):
        col = RawPost.__table__.c.num_comments
        assert col.default is not None
        assert col.default.arg == 0

    def test_raw_post_nullable_fields(self):
        post = RawPost(
            source="reddit",
            source_id="def456",
            community="startups",
            title="Another post",
        )
        assert post.content is None
        assert post.url is None
        assert post.metadata_extra is None

    def test_raw_post_collected_at_has_default(self):
        col = RawPost.__table__.c.collected_at
        assert col.default is not None

    def test_opportunity_score_defaults(self):
        for col_name in [
            "pain_score", "market_score", "feasibility_score",
            "competition_score", "preference_match_score", "overall_score",
        ]:
            col = Opportunity.__table__.c[col_name]
            assert col.default is not None, f"{col_name} missing default"
            assert col.default.arg == 0.0, f"{col_name} default != 0.0"

    def test_opportunity_status_default(self):
        col = Opportunity.__table__.c.status
        assert col.default is not None
        assert col.default.arg == "new"

    def test_preference_version_default(self):
        col = UserPreferenceProfile.__table__.c.version
        assert col.default is not None
        assert col.default.arg == 1

    def test_preference_sample_size_default(self):
        col = UserPreferenceProfile.__table__.c.sample_size
        assert col.default is not None
        assert col.default.arg == 0

    def test_source_tier_default(self):
        col = Source.__table__.c.tier
        assert col.default is not None
        assert col.default.arg == 1

    def test_source_is_active_default(self):
        col = Source.__table__.c.is_active
        assert col.default is not None
        assert col.default.arg is True

    def test_source_config_nullable(self):
        src = Source(
            platform="hn",
            name="Hacker News",
            identifier="hn_top",
        )
        assert src.config is None


class TestBaseMetadata:
    """Verify all models are registered with Base metadata."""

    def test_all_tables_in_metadata(self):
        table_names = set(Base.metadata.tables.keys())
        expected = {
            "raw_posts",
            "opportunities",
            "daily_reports",
            "opportunity_feedback",
            "user_preference_profiles",
            "sources",
            "opportunity_links",
        }
        assert expected.issubset(table_names), (
            f"Missing tables: {expected - table_names}"
        )

    def test_seven_tables_registered(self):
        assert len(Base.metadata.tables) >= 7


class TestUUIDDefaults:
    """Verify UUID primary keys get default values via column defaults."""

    def test_raw_post_id_column_has_default(self):
        col = RawPost.__table__.c.id
        assert col.default is not None

    def test_opportunity_id_column_has_default(self):
        col = Opportunity.__table__.c.id
        assert col.default is not None

    def test_daily_report_id_column_has_default(self):
        col = DailyReport.__table__.c.id
        assert col.default is not None

    def test_feedback_id_column_has_default(self):
        col = OpportunityFeedback.__table__.c.id
        assert col.default is not None

    def test_preference_id_column_has_default(self):
        col = UserPreferenceProfile.__table__.c.id
        assert col.default is not None

    def test_source_id_column_has_default(self):
        col = Source.__table__.c.id
        assert col.default is not None


class TestIndexes:
    """Verify important indexes exist on key columns."""

    def test_raw_post_source_indexed(self):
        col = RawPost.__table__.c.source
        assert col.index is True

    def test_raw_post_community_indexed(self):
        col = RawPost.__table__.c.community
        assert col.index is True

    def test_raw_post_source_id_unique(self):
        col = RawPost.__table__.c.source_id
        assert col.unique is True

    def test_opportunity_category_indexed(self):
        col = Opportunity.__table__.c.category
        assert col.index is True

    def test_opportunity_overall_score_indexed(self):
        col = Opportunity.__table__.c.overall_score
        assert col.index is True

    def test_opportunity_status_indexed(self):
        col = Opportunity.__table__.c.status
        assert col.index is True

    def test_daily_report_date_indexed(self):
        col = DailyReport.__table__.c.report_date
        assert col.index is True

    def test_feedback_opportunity_id_indexed(self):
        col = OpportunityFeedback.__table__.c.opportunity_id
        assert col.index is True

    def test_source_platform_identifier_unique_constraint(self):
        """Source uses composite unique constraint (user_id, platform, identifier)."""
        constraints = Source.__table__.constraints
        uq = [c for c in constraints if hasattr(c, "columns") and c.name == "uq_source_user_platform_identifier"]
        assert len(uq) == 1
        col_names = {c.name for c in uq[0].columns}
        assert col_names == {"user_id", "platform", "identifier"}


class TestForeignKeys:
    """Verify foreign key relationships."""

    def test_feedback_has_fk_to_opportunity(self):
        col = OpportunityFeedback.__table__.c.opportunity_id
        fk_targets = [fk.target_fullname for fk in col.foreign_keys]
        assert "opportunities.id" in fk_targets
