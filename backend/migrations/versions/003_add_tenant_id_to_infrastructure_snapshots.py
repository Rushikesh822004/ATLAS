"""add_tenant_id_to_infrastructure_snapshots

Revision ID: 003_snapshot_tenant_id
Revises: 002_add_accepted_at
Create Date: 2026-11-19 22:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '003_snapshot_tenant_id'
down_revision: Union[str, None] = '002_add_accepted_at'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Add tenant_id column with server_default for safe backwards compatibility
    op.add_column(
        'infrastructure_snapshots',
        sa.Column('tenant_id', sa.String(length=64), server_default='default', nullable=False)
    )
    # 2. Add index for high-performance tenant-scoped queries
    op.create_index(
        op.f('ix_infrastructure_snapshots_tenant_id'),
        'infrastructure_snapshots',
        ['tenant_id'],
        unique=False
    )
    # 3. Safely update existing snapshots: associate with creator user's tenant if known
    op.execute(
        """
        UPDATE infrastructure_snapshots
        SET tenant_id = (SELECT tenant_id FROM users WHERE users.id = infrastructure_snapshots.created_by_id)
        WHERE created_by_id IS NOT NULL AND EXISTS (SELECT 1 FROM users WHERE users.id = infrastructure_snapshots.created_by_id)
        """
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_infrastructure_snapshots_tenant_id'), table_name='infrastructure_snapshots')
    op.drop_column('infrastructure_snapshots', 'tenant_id')

