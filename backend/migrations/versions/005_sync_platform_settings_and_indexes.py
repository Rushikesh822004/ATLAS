"""sync_platform_settings_and_indexes

Revision ID: 005_sync_platform_settings
Revises: 004_aws_connections
Create Date: 2026-12-22 17:10:00.000000

"""
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '005_sync_platform_settings'
down_revision: str | None = '004_aws_connections'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if 'tenant_platform_settings' not in existing_tables:
        op.create_table(
            'tenant_platform_settings',
            sa.Column('tenant_id', sa.String(length=64), server_default='default', nullable=False),
            sa.Column('default_region', sa.String(length=50), server_default='us-east-1', nullable=False),
            sa.Column('require_change_description', sa.Boolean(), server_default=sa.false(), nullable=False),
            sa.Column('allow_engineer_simulations', sa.Boolean(), server_default=sa.true(), nullable=False),
            sa.Column('updated_by_id', sa.Uuid().with_variant(sa.UUID(), 'postgresql'), nullable=True),
            sa.Column('id', sa.Uuid().with_variant(sa.UUID(), 'postgresql'), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
            sa.ForeignKeyConstraint(['updated_by_id'], ['users.id'], ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id'),
        )

    tps_indexes = {idx['name'] for idx in sa.inspect(bind).get_indexes('tenant_platform_settings')}
    if 'ix_tenant_platform_settings_tenant_id' not in tps_indexes:
        op.create_index(
            'ix_tenant_platform_settings_tenant_id',
            'tenant_platform_settings',
            ['tenant_id'],
            unique=True,
        )

    if 'aws_connections' in set(sa.inspect(bind).get_table_names()):
        aws_indexes = {idx['name'] for idx in sa.inspect(bind).get_indexes('aws_connections')}
        if 'ix_aws_connections_tenant_id' not in aws_indexes:
            op.create_index(
                'ix_aws_connections_tenant_id',
                'aws_connections',
                ['tenant_id'],
                unique=False,
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if 'aws_connections' in existing_tables:
        aws_indexes = {idx['name'] for idx in inspector.get_indexes('aws_connections')}
        if 'ix_aws_connections_tenant_id' in aws_indexes:
            op.drop_index('ix_aws_connections_tenant_id', table_name='aws_connections')

    if 'tenant_platform_settings' in existing_tables:
        tps_indexes = {idx['name'] for idx in inspector.get_indexes('tenant_platform_settings')}
        if 'ix_tenant_platform_settings_tenant_id' in tps_indexes:
            op.drop_index('ix_tenant_platform_settings_tenant_id', table_name='tenant_platform_settings')
        op.drop_table('tenant_platform_settings')
