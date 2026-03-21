"""add is_admin to users

Revision ID: cfabe143147e
Revises: ea47f0694345
Create Date: 2026-03-05 07:42:51.213458

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'cfabe143147e'
down_revision: Union[str, Sequence[str], None] = 'ea47f0694345'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('users', sa.Column('is_admin', sa.Boolean(), nullable=False, server_default=sa.text('false')))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('users', 'is_admin')
