"""merge divergent heads

Revision ID: 12efe0768750
Revises: 224436caaa48, e0c04dcf5d88
Create Date: 2026-03-04 23:35:01.008721

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '12efe0768750'
down_revision: Union[str, Sequence[str], None] = ('224436caaa48', 'e0c04dcf5d88')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
