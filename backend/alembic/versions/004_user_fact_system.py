"""Add user_facts table and preference_match_reason to opportunities"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB, TIMESTAMP

revision = "004_user_fact_system"
down_revision = "003_scheduled_task_ux"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_facts",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("fact", sa.Text(), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("created_at", TIMESTAMP(timezone=True), nullable=False),
        sa.Column("last_reinforced_at", TIMESTAMP(timezone=True), nullable=False),
        sa.Column("evidence_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("contradict_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("evidence_refs", JSONB(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
    )

    # Add preference_match_reason to opportunities table
    op.add_column("opportunities", sa.Column("preference_match_reason", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("opportunities", "preference_match_reason")
    op.drop_table("user_facts")
