"""Add briefing fields to opportunities and daily_reports"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "005_daily_briefing_fields"
down_revision = "004_user_fact_system"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("opportunities", sa.Column("signal_hook", sa.Text(), nullable=True))
    op.add_column("opportunities", sa.Column("tldr", JSONB(), nullable=True))
    op.add_column("daily_reports", sa.Column("briefing_intro", sa.Text(), nullable=True))
    op.add_column("daily_reports", sa.Column("funnel_stats", JSONB(), nullable=True))
    op.add_column("daily_reports", sa.Column("weekly_comparison", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("opportunities", "signal_hook")
    op.drop_column("opportunities", "tldr")
    op.drop_column("daily_reports", "briefing_intro")
    op.drop_column("daily_reports", "funnel_stats")
    op.drop_column("daily_reports", "weekly_comparison")
