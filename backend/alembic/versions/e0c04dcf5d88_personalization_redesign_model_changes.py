"""personalization_redesign_model_changes

Revision ID: e0c04dcf5d88
Revises: 005_daily_briefing_fields
Create Date: 2026-03-02 21:53:50.065305

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'e0c04dcf5d88'
down_revision: Union[str, Sequence[str], None] = '005_daily_briefing_fields'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('user_facts', sa.Column('category', sa.String(length=32), nullable=True))
    op.add_column('user_preference_profiles', sa.Column('narrative_summary', sa.Text(), nullable=True))
    op.add_column('user_preference_profiles', sa.Column('narrative_generated_at', postgresql.TIMESTAMP(timezone=True), nullable=True))
    op.add_column('opportunities', sa.Column('matched_fact_ids', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('opportunities', 'matched_fact_ids')
    op.drop_column('user_preference_profiles', 'narrative_generated_at')
    op.drop_column('user_preference_profiles', 'narrative_summary')
    op.drop_column('user_facts', 'category')
