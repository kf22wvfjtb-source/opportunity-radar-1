"""add data_signals to opportunities

Revision ID: 224436caaa48
Revises: 004_user_fact_system
Create Date: 2026-03-04 20:39:49.795932

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '224436caaa48'
down_revision: Union[str, Sequence[str], None] = '004_user_fact_system'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add data_signals JSONB column to opportunities table."""
    op.add_column('opportunities', sa.Column('data_signals', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    """Remove data_signals column from opportunities table."""
    op.drop_column('opportunities', 'data_signals')
