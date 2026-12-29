"""add token usage to calls

Revision ID: 9b2d4e6f8a10
Revises: fb61c1e53f01
Create Date: 2026-12-29 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '9b2d4e6f8a10'
down_revision: Union[str, Sequence[str], None] = 'fb61c1e53f01'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'calls',
        sa.Column('token_usage', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('calls', 'token_usage')
