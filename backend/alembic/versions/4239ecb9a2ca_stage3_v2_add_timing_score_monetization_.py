"""stage3 v2: add timing_score, monetization_score, scoring_reasoning, action_plan, barriers, differentiation_angle, market_assessment, confidence_level

Revision ID: 4239ecb9a2ca
Revises: 020be74723b4
Create Date: 2026-03-06 23:46:08.513648

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '4239ecb9a2ca'
down_revision: Union[str, Sequence[str], None] = '020be74723b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('opportunities', sa.Column('timing_score', sa.Float(), nullable=False, server_default='0.0'))
    op.add_column('opportunities', sa.Column('monetization_score', sa.Float(), nullable=False, server_default='0.0'))
    op.add_column('opportunities', sa.Column('scoring_reasoning', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('opportunities', sa.Column('action_plan', postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column('opportunities', sa.Column('barriers', sa.Text(), nullable=True))
    op.add_column('opportunities', sa.Column('differentiation_angle', sa.Text(), nullable=True))
    op.add_column('opportunities', sa.Column('market_assessment', sa.Text(), nullable=True))
    op.add_column('opportunities', sa.Column('confidence_level', sa.String(length=20), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('opportunities', 'confidence_level')
    op.drop_column('opportunities', 'market_assessment')
    op.drop_column('opportunities', 'differentiation_angle')
    op.drop_column('opportunities', 'barriers')
    op.drop_column('opportunities', 'action_plan')
    op.drop_column('opportunities', 'scoring_reasoning')
    op.drop_column('opportunities', 'monetization_score')
    op.drop_column('opportunities', 'timing_score')
