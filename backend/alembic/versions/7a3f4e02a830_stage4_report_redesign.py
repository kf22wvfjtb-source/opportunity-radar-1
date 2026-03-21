"""stage4 report redesign

Revision ID: 7a3f4e02a830
Revises: bac1078d469b
Create Date: 2026-03-07 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

# revision identifiers, used by Alembic.
revision: str = '7a3f4e02a830'
down_revision: Union[str, Sequence[str], None] = 'bac1078d469b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Rename executive_summary to briefing, drop briefing_intro, trend_notes, weekly_comparison."""
    # Rename executive_summary -> briefing
    op.alter_column(
        "daily_reports",
        "executive_summary",
        new_column_name="briefing",
    )

    # Drop removed columns
    op.drop_column("daily_reports", "briefing_intro")
    op.drop_column("daily_reports", "trend_notes")
    op.drop_column("daily_reports", "weekly_comparison")


def downgrade() -> None:
    """Restore original columns."""
    # Re-add dropped columns
    op.add_column(
        "daily_reports",
        sa.Column("weekly_comparison", JSONB(), nullable=True),
    )
    op.add_column(
        "daily_reports",
        sa.Column("trend_notes", sa.Text(), nullable=True),
    )
    op.add_column(
        "daily_reports",
        sa.Column("briefing_intro", sa.Text(), nullable=True),
    )

    # Rename briefing -> executive_summary
    op.alter_column(
        "daily_reports",
        "briefing",
        new_column_name="executive_summary",
    )
