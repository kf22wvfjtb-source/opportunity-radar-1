"""User system: accounts, per-user data, notes, translations

- Create users table
- Add user_id FK to: sources, opportunities, user_preference_profiles,
  opportunity_feedback, daily_reports
- Update unique constraints for per-user isolation
- Create opportunity_notes table
- Create translations table

Revision ID: 002_user_system
Revises: 001_phase_1_1
Create Date: 2026-03-01
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "002_user_system"
down_revision = "001_phase_1_1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ═══════════ 1. Create users table ═══════════
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("display_name", sa.String(100), nullable=False),
        sa.Column("language", sa.String(10), nullable=False, server_default="zh"),
        sa.Column("avatar_url", sa.String(512), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("notification_preferences", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_users_email", "users", ["email"])

    # ═══════════ 2. Add user_id to existing tables ═══════════

    # --- sources ---
    op.add_column(
        "sources",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=True,
        ),
    )
    op.create_index("ix_sources_user_id", "sources", ["user_id"])
    # Update unique constraint: (platform, identifier) -> (user_id, platform, identifier)
    op.drop_constraint("uq_source_platform_identifier", "sources", type_="unique")
    op.create_unique_constraint(
        "uq_source_user_platform_identifier",
        "sources",
        ["user_id", "platform", "identifier"],
    )

    # --- opportunities ---
    op.add_column(
        "opportunities",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=True,
        ),
    )
    op.create_index("ix_opportunities_user_id", "opportunities", ["user_id"])

    # --- user_preference_profiles ---
    op.add_column(
        "user_preference_profiles",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_user_preference_profiles_user_id",
        "user_preference_profiles",
        ["user_id"],
    )

    # --- opportunity_feedback ---
    op.add_column(
        "opportunity_feedback",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_opportunity_feedback_user_id", "opportunity_feedback", ["user_id"]
    )

    # --- daily_reports ---
    op.add_column(
        "daily_reports",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=True,
        ),
    )
    op.create_index("ix_daily_reports_user_id", "daily_reports", ["user_id"])
    # Change unique constraint: report_date alone -> (user_id, report_date)
    # Use IF EXISTS because the constraint may not exist in all environments
    op.execute("ALTER TABLE daily_reports DROP CONSTRAINT IF EXISTS daily_reports_report_date_key")
    op.create_unique_constraint(
        "uq_report_user_date", "daily_reports", ["user_id", "report_date"]
    )

    # ═══════════ 3. Create opportunity_notes table ═══════════
    op.create_table(
        "opportunity_notes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id"),
            nullable=False,
        ),
        sa.Column(
            "opportunity_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("opportunities.id"),
            nullable=False,
        ),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("user_id", "opportunity_id", name="uq_note_user_opportunity"),
    )
    op.create_index("ix_opportunity_notes_user_id", "opportunity_notes", ["user_id"])
    op.create_index(
        "ix_opportunity_notes_opportunity_id",
        "opportunity_notes",
        ["opportunity_id"],
    )

    # ═══════════ 4. Create translations table ═══════════
    op.create_table(
        "translations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("entity_type", sa.String(50), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("language", sa.String(10), nullable=False),
        sa.Column("fields", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "entity_type",
            "entity_id",
            "language",
            name="uq_translation_entity_language",
        ),
    )
    op.create_index("ix_translations_entity_id", "translations", ["entity_id"])


def downgrade() -> None:
    # Drop translations
    op.drop_index("ix_translations_entity_id", table_name="translations")
    op.drop_table("translations")

    # Drop opportunity_notes
    op.drop_index("ix_opportunity_notes_opportunity_id", table_name="opportunity_notes")
    op.drop_index("ix_opportunity_notes_user_id", table_name="opportunity_notes")
    op.drop_table("opportunity_notes")

    # daily_reports: restore original unique constraint
    op.drop_constraint("uq_report_user_date", "daily_reports", type_="unique")
    op.create_unique_constraint(
        "daily_reports_report_date_key", "daily_reports", ["report_date"]
    )
    op.drop_index("ix_daily_reports_user_id", table_name="daily_reports")
    op.drop_column("daily_reports", "user_id")

    # opportunity_feedback
    op.drop_index("ix_opportunity_feedback_user_id", table_name="opportunity_feedback")
    op.drop_column("opportunity_feedback", "user_id")

    # user_preference_profiles
    op.drop_index(
        "ix_user_preference_profiles_user_id",
        table_name="user_preference_profiles",
    )
    op.drop_column("user_preference_profiles", "user_id")

    # opportunities
    op.drop_index("ix_opportunities_user_id", table_name="opportunities")
    op.drop_column("opportunities", "user_id")

    # sources: restore original unique constraint
    op.drop_constraint(
        "uq_source_user_platform_identifier", "sources", type_="unique"
    )
    op.create_unique_constraint(
        "uq_source_platform_identifier", "sources", ["platform", "identifier"]
    )
    op.drop_index("ix_sources_user_id", table_name="sources")
    op.drop_column("sources", "user_id")

    # Drop users table
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
