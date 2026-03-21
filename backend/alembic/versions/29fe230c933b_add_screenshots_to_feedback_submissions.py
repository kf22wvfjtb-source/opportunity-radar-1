"""add screenshots to feedback_submissions

Revision ID: 29fe230c933b
Revises: 141ba927f438
Create Date: 2026-03-17 21:39:29.046844

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '29fe230c933b'
down_revision: Union[str, Sequence[str], None] = '141ba927f438'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('feedback_submissions', sa.Column('screenshots', postgresql.JSONB(astext_type=sa.Text()), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('feedback_submissions', 'screenshots')
