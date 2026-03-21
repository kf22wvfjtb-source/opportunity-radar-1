"""add relevance_type to opportunities

Revision ID: 020be74723b4
Revises: 9b64cf8c1414
Create Date: 2026-03-06 21:27:50.335680

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '020be74723b4'
down_revision: Union[str, Sequence[str], None] = '9b64cf8c1414'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('opportunities', sa.Column('relevance_type', sa.String(length=20), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('opportunities', 'relevance_type')
