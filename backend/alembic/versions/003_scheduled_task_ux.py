"""add notifications table and daily_report execution fields

- Create notifications table for user-facing notifications
- Add trigger_type, started_at, completed_at, status, error_message
  columns to daily_reports for execution tracking

Revision ID: 003_scheduled_task_ux
Revises: 002_user_system
Create Date: 2026-03-01
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "003_scheduled_task_ux"
down_revision = "002_user_system"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ═══════════ 1. Create notifications table ═══════════
    op.create_table(
        "notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("type", sa.String(50), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "is_read", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])

    # ═══════════ 2. Add execution tracking columns to daily_reports ═══════════
    op.add_column(
        "daily_reports", sa.Column("trigger_type", sa.String(20), nullable=True)
    )
    op.add_column(
        "daily_reports",
        sa.Column("started_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
    )
    op.add_column(
        "daily_reports",
        sa.Column("completed_at", postgresql.TIMESTAMP(timezone=True), nullable=True),
    )
    op.add_column(
        "daily_reports", sa.Column("status", sa.String(20), nullable=True)
    )
    op.add_column(
        "daily_reports", sa.Column("error_message", sa.Text(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("daily_reports", "error_message")
    op.drop_column("daily_reports", "status")
    op.drop_column("daily_reports", "completed_at")
    op.drop_column("daily_reports", "started_at")
    op.drop_column("daily_reports", "trigger_type")
    op.drop_index("ix_notifications_user_id", table_name="notifications")
    op.drop_table("notifications")
