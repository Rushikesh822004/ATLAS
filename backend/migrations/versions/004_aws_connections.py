"""add_aws_connections_table

Revision ID: 004_aws_connections
Revises: 003_snapshot_tenant_id
Create Date: 2026-12-19 16:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '004_aws_connections'
down_revision: Union[str, None] = '003_snapshot_tenant_id'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'aws_connections',
        sa.Column('id', sa.CHAR(length=36), nullable=False),
        sa.Column('tenant_id', sa.String(length=64), server_default='default', nullable=False),
        sa.Column('created_by_id', sa.CHAR(length=36), nullable=True),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('account_id', sa.String(length=32), nullable=True),
        sa.Column('role_arn', sa.String(length=512), nullable=True),
        sa.Column('external_id', sa.String(length=255), nullable=True),
        sa.Column('region', sa.String(length=50), server_default='us-east-1', nullable=False),
        sa.Column('connection_mode', sa.String(length=50), server_default='sts_assume_role', nullable=False),
        sa.Column('status', sa.String(length=40), server_default='not_connected', nullable=False),
        sa.Column('last_validated_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_error', sa.Text(), nullable=True),
        sa.Column('service_permissions', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['created_by_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('idx_aws_conn_tenant', 'aws_connections', ['tenant_id'], unique=False)


def downgrade() -> None:
    op.drop_index('idx_aws_conn_tenant', table_name='aws_connections')
    op.drop_table('aws_connections')

