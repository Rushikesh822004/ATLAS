"""add_accepted_at_to_resilience_debt

Revision ID: 002_add_accepted_at
Revises: 001_initial_19_models
Create Date: 2026-11-19 17:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '002_add_accepted_at'
down_revision: Union[str, None] = '001_initial_19_models'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'resilience_debt',
        sa.Column('accepted_at', sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column('resilience_debt', 'accepted_at')

