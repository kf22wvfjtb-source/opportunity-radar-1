"""Phase 1.1: Multi-platform support

- Rename raw_posts.subreddit -> community (with index rename)
- Add raw_posts.language column
- Add opportunity trend/pain_type/platform columns
- Add daily_reports.source_breakdown column
- Create opportunity_links table
- Change sources unique constraint from identifier-only to (platform, identifier)

Revision ID: 001_phase_1_1
Revises:
Create Date: 2026-02-27
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "001_phase_1_1"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- raw_posts ---
    # Drop old index, rename column, create new index
    op.drop_index("ix_raw_posts_subreddit", table_name="raw_posts")
    op.alter_column("raw_posts", "subreddit", new_column_name="community")
    op.create_index("ix_raw_posts_community", "raw_posts", ["community"])

    # Add language column
    op.add_column(
        "raw_posts",
        sa.Column("language", sa.String(10), nullable=False, server_default="en"),
    )
    op.create_index("ix_raw_posts_language", "raw_posts", ["language"])

    # --- sources ---
    # Change unique constraint from identifier-only to (platform, identifier)
    op.drop_constraint("sources_identifier_key", "sources", type_="unique")
    op.create_unique_constraint(
        "uq_source_platform_identifier", "sources", ["platform", "identifier"]
    )

    # --- opportunities ---
    # Pain type classification
    op.add_column(
        "opportunities",
        sa.Column("pain_type", sa.String(50), nullable=True),
    )
    op.create_index("ix_opportunities_pain_type", "opportunities", ["pain_type"])

    # Trend tracking
    op.add_column(
        "opportunities",
        sa.Column("first_seen_at", sa.TIMESTAMP(), nullable=True),
    )
    op.add_column(
        "opportunities",
        sa.Column("last_seen_at", sa.TIMESTAMP(), nullable=True),
    )
    op.add_column(
        "opportunities",
        sa.Column("occurrence_count", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "opportunities",
        sa.Column("trend_direction", sa.String(20), nullable=True),
    )
    op.create_index(
        "ix_opportunities_trend_direction", "opportunities", ["trend_direction"]
    )

    # Multi-platform
    op.add_column(
        "opportunities",
        sa.Column("source_platforms", postgresql.JSONB(), nullable=True),
    )
    op.add_column(
        "opportunities",
        sa.Column("cross_platform_count", sa.Integer(), nullable=False, server_default="1"),
    )

    # --- daily_reports ---
    op.add_column(
        "daily_reports",
        sa.Column("source_breakdown", postgresql.JSONB(), nullable=True),
    )

    # --- opportunity_links (new table) ---
    op.create_table(
        "opportunity_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "opportunity_id_a",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("opportunities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "opportunity_id_b",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("opportunities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("link_type", sa.String(50), nullable=False),
        sa.Column("similarity_score", sa.Float(), server_default="0.0"),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(),
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_opportunity_links_a", "opportunity_links", ["opportunity_id_a"]
    )
    op.create_index(
        "ix_opportunity_links_b", "opportunity_links", ["opportunity_id_b"]
    )


def downgrade() -> None:
    # Drop opportunity_links table
    op.drop_index("ix_opportunity_links_b", table_name="opportunity_links")
    op.drop_index("ix_opportunity_links_a", table_name="opportunity_links")
    op.drop_table("opportunity_links")

    # daily_reports
    op.drop_column("daily_reports", "source_breakdown")

    # opportunities - multi-platform
    op.drop_column("opportunities", "cross_platform_count")
    op.drop_column("opportunities", "source_platforms")

    # opportunities - trend tracking
    op.drop_index("ix_opportunities_trend_direction", table_name="opportunities")
    op.drop_column("opportunities", "trend_direction")
    op.drop_column("opportunities", "occurrence_count")
    op.drop_column("opportunities", "last_seen_at")
    op.drop_column("opportunities", "first_seen_at")

    # opportunities - pain type
    op.drop_index("ix_opportunities_pain_type", table_name="opportunities")
    op.drop_column("opportunities", "pain_type")

    # sources - restore original unique constraint
    op.drop_constraint("uq_source_platform_identifier", "sources", type_="unique")
    op.create_unique_constraint("sources_identifier_key", "sources", ["identifier"])

    # raw_posts
    op.drop_index("ix_raw_posts_language", table_name="raw_posts")
    op.drop_column("raw_posts", "language")

    # Rename community -> subreddit (with index)
    op.drop_index("ix_raw_posts_community", table_name="raw_posts")
    op.alter_column("raw_posts", "community", new_column_name="subreddit")
    op.create_index("ix_raw_posts_subreddit", "raw_posts", ["subreddit"])
