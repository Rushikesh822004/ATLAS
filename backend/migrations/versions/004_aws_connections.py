"""add_aws_connections_table

Revision ID: 004_aws_connections
Revises: 003_snapshot_tenant_id
Create Date: 2026-12-19 16:40:00.000000

"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '004_aws_connections'
down_revision: str | None = '003_snapshot_tenant_id'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if 'aws_connections' not in existing_tables:
        op.create_table(
            'aws_connections',
            sa.Column('id', sa.Uuid().with_variant(sa.UUID(), 'postgresql'), nullable=False),
            sa.Column('tenant_id', sa.String(length=64), server_default='default', nullable=False),
            sa.Column('created_by_id', sa.Uuid().with_variant(sa.UUID(), 'postgresql'), nullable=True),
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

    existing_indexes = {idx['name'] for idx in inspector.get_indexes('aws_connections')} if 'aws_connections' in set(sa.inspect(bind).get_table_names()) else set()
    if 'idx_aws_conn_tenant' not in existing_indexes and 'ix_aws_connections_tenant_id' not in existing_indexes:
        op.create_index('idx_aws_conn_tenant', 'aws_connections', ['tenant_id'], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if 'aws_connections' in set(inspector.get_table_names()):
        existing_indexes = {idx['name'] for idx in inspector.get_indexes('aws_connections')}
        if 'idx_aws_conn_tenant' in existing_indexes:
            op.drop_index('idx_aws_conn_tenant', table_name='aws_connections')
        op.drop_table('aws_connections')

