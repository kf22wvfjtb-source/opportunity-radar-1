"""account commercialization: email verify, tos, oauth fields

Revision ID: 936412dac259
Revises: 4239ecb9a2ca
Create Date: 2026-03-07 10:59:38.974632

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '936412dac259'
down_revision: Union[str, Sequence[str], None] = '4239ecb9a2ca'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Add new columns for email verification, ToS acceptance, and OAuth support
    op.add_column('users', sa.Column('is_email_verified', sa.Boolean(),
                                     nullable=False, server_default=sa.text('false')))
    op.add_column('users', sa.Column('tos_accepted_at',
                                     postgresql.TIMESTAMP(timezone=True), nullable=True))
    op.add_column('users', sa.Column('tos_version', sa.String(length=20), nullable=True))
    op.add_column('users', sa.Column('oauth_provider', sa.String(length=20), nullable=True))
    op.add_column('users', sa.Column('oauth_provider_id', sa.String(length=255), nullable=True))
    # Make password_hash nullable for OAuth users who have no password
    op.alter_column('users', 'password_hash',
               existing_type=sa.VARCHAR(length=255),
               nullable=True)


def downgrade() -> None:
    """Downgrade schema."""
    # Restore password_hash to NOT NULL
    op.alter_column('users', 'password_hash',
               existing_type=sa.VARCHAR(length=255),
               nullable=False)
    # Drop new columns
    op.drop_column('users', 'oauth_provider_id')
    op.drop_column('users', 'oauth_provider')
    op.drop_column('users', 'tos_version')
    op.drop_column('users', 'tos_accepted_at')
    op.drop_column('users', 'is_email_verified')
