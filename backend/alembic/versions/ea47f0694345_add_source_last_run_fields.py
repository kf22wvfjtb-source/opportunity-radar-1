"""add source last_run fields

Revision ID: ea47f0694345
Revises: 12efe0768750
Create Date: 2026-03-04 23:36:01.431784

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'ea47f0694345'
down_revision: Union[str, Sequence[str], None] = '12efe0768750'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add last_run tracking fields to sources table."""
    op.add_column('sources', sa.Column('last_run_at', postgresql.TIMESTAMP(timezone=True), nullable=True))
    op.add_column('sources', sa.Column('last_run_post_count', sa.Integer(), nullable=True))
    op.add_column('sources', sa.Column('last_run_duration_ms', sa.Integer(), nullable=True))
    op.add_column('sources', sa.Column('last_run_status', sa.String(length=20), nullable=True))
    op.add_column('sources', sa.Column('last_run_error', sa.Text(), nullable=True))


def downgrade() -> None:
    """Remove last_run tracking fields from sources table."""
    op.drop_column('sources', 'last_run_error')
    op.drop_column('sources', 'last_run_status')
    op.drop_column('sources', 'last_run_duration_ms')
    op.drop_column('sources', 'last_run_post_count')
    op.drop_column('sources', 'last_run_at')
