"""aws_encryption_and_tenant_isolation

Revision ID: 006_aws_enc_tenant_iso
Revises: 005_sync_platform_settings
Create Date: 2026-12-23 15:20:00.000000

"""
from __future__ import annotations

import json
import os
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from cryptography.fernet import Fernet

revision: str = "006_aws_enc_tenant_iso"
down_revision: str | None = "005_sync_platform_settings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ORPHANED_TENANT = "__orphaned__"
TENANT_TABLES = (
    "security_findings",
    "chaos_experiments",
    "simulation_scenarios",
    "recovery_objectives",
    "resilience_debt",
    "audit_events",
)


def _get_fernet_from_env(purpose: str) -> Fernet:
    raw_key = os.environ.get("ATLAS_DATA_ENCRYPTION_KEY", "").strip()
    if not raw_key:
        raise RuntimeError(
            f"ATLAS_DATA_ENCRYPTION_KEY must be set to a valid Fernet key to {purpose}."
        )
    try:
        return Fernet(raw_key.encode("utf-8"))
    except Exception as exc:
        raise RuntimeError(
            f"ATLAS_DATA_ENCRYPTION_KEY is invalid; cannot {purpose}."
        ) from exc


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. AWSConnection encrypted external_id column & safe encryption backfill
    if "aws_connections" in existing_tables:
        aws_cols = {c["name"] for c in inspector.get_columns("aws_connections")}
        if "external_id_encrypted" not in aws_cols:
            op.add_column("aws_connections", sa.Column("external_id_encrypted", sa.Text(), nullable=True))

        plain_rows = bind.execute(
            sa.text(
                "SELECT id, external_id FROM aws_connections "
                "WHERE external_id IS NOT NULL AND TRIM(external_id) != ''"
            )
        ).fetchall()

        if plain_rows:
            fernet = _get_fernet_from_env("encrypt existing plaintext AWS external_id values")
            for row_id, plain_ext in plain_rows:
                cleaned = str(plain_ext).strip()
                encrypted = fernet.encrypt(cleaned.encode("utf-8")).decode("utf-8")
                # Verify round-trip before clearing plaintext
                verified = fernet.decrypt(encrypted.encode("utf-8")).decode("utf-8")
                if verified != cleaned:
                    raise RuntimeError("Encryption round-trip verification failed for aws_connections.")
                bind.execute(
                    sa.text(
                        "UPDATE aws_connections SET external_id_encrypted = :enc, external_id = NULL "
                        "WHERE id = :row_id"
                    ),
                    {"enc": encrypted, "row_id": row_id},
                )

            remaining = bind.execute(
                sa.text(
                    "SELECT COUNT(*) FROM aws_connections "
                    "WHERE external_id IS NOT NULL AND TRIM(external_id) != '' "
                    "AND (external_id_encrypted IS NULL OR TRIM(external_id_encrypted) = '')"
                )
            ).scalar()
            if remaining:
                raise RuntimeError("Unencrypted external_id rows remain after migration backfill.")

    # 2. Add explicit indexed tenant_id columns to all six tables
    for table_name in TENANT_TABLES:
        if table_name not in existing_tables:
            continue
        cols = {c["name"] for c in inspector.get_columns(table_name)}
        if "tenant_id" not in cols:
            op.add_column(
                table_name,
                sa.Column("tenant_id", sa.String(length=64), server_default=ORPHANED_TENANT, nullable=False),
            )
        indexes = {idx["name"] for idx in inspector.get_indexes(table_name)}
        idx_name = f"ix_{table_name}_tenant_id"
        if idx_name not in indexes:
            op.create_index(idx_name, table_name, ["tenant_id"], unique=False)

    # 3. Deterministic tenant_id backfill (preserves '__orphaned__' for unresolvable rows)
    if "security_findings" in existing_tables:
        bind.execute(
            sa.text(
                """
                UPDATE security_findings
                SET tenant_id = (
                    SELECT change_requests.tenant_id
                    FROM change_requests
                    WHERE change_requests.id = security_findings.change_request_id
                )
                WHERE change_request_id IS NOT NULL
                  AND EXISTS (
                      SELECT 1 FROM change_requests
                      WHERE change_requests.id = security_findings.change_request_id
                  )
                """
            )
        )
        # Live AWS findings with change_request_id=NULL store tenant_id in evidence JSON
        orphan_sf = bind.execute(
            sa.text(
                "SELECT id, evidence FROM security_findings "
                "WHERE tenant_id = :orphaned AND evidence IS NOT NULL"
            ),
            {"orphaned": ORPHANED_TENANT},
        ).fetchall()
        for sf_id, ev_raw in orphan_sf:
            ev_obj = ev_raw
            if isinstance(ev_raw, str):
                try:
                    ev_obj = json.loads(ev_raw)
                except ValueError:
                    ev_obj = None
            if isinstance(ev_obj, dict):
                ev_tenant = ev_obj.get("tenant_id")
                if isinstance(ev_tenant, str) and ev_tenant.strip():
                    bind.execute(
                        sa.text("UPDATE security_findings SET tenant_id = :t WHERE id = :sf_id"),
                        {"t": ev_tenant.strip(), "sf_id": sf_id},
                    )

    if "chaos_experiments" in existing_tables:
        bind.execute(
            sa.text(
                """
                UPDATE chaos_experiments
                SET tenant_id = (
                    SELECT change_requests.tenant_id
                    FROM change_requests
                    WHERE change_requests.id = chaos_experiments.change_request_id
                )
                WHERE change_request_id IS NOT NULL
                  AND EXISTS (
                      SELECT 1 FROM change_requests
                      WHERE change_requests.id = chaos_experiments.change_request_id
                  )
                """
            )
        )
        bind.execute(
            sa.text(
                """
                UPDATE chaos_experiments
                SET tenant_id = (
                    SELECT users.tenant_id
                    FROM users
                    WHERE users.id = chaos_experiments.created_by_id
                )
                WHERE tenant_id = :orphaned
                  AND created_by_id IS NOT NULL
                  AND EXISTS (
                      SELECT 1 FROM users
                      WHERE users.id = chaos_experiments.created_by_id
                  )
                """
            ),
            {"orphaned": ORPHANED_TENANT},
        )

    if "simulation_scenarios" in existing_tables:
        bind.execute(
            sa.text(
                """
                UPDATE simulation_scenarios
                SET tenant_id = (
                    SELECT change_requests.tenant_id
                    FROM change_requests
                    WHERE change_requests.id = simulation_scenarios.change_request_id
                )
                WHERE change_request_id IS NOT NULL
                  AND EXISTS (
                      SELECT 1 FROM change_requests
                      WHERE change_requests.id = simulation_scenarios.change_request_id
                  )
                """
            )
        )
        bind.execute(
            sa.text(
                """
                UPDATE simulation_scenarios
                SET tenant_id = (
                    SELECT users.tenant_id
                    FROM users
                    WHERE users.id = simulation_scenarios.created_by_id
                )
                WHERE tenant_id = :orphaned
                  AND created_by_id IS NOT NULL
                  AND EXISTS (
                      SELECT 1 FROM users
                      WHERE users.id = simulation_scenarios.created_by_id
                  )
                """
            ),
            {"orphaned": ORPHANED_TENANT},
        )

    if "recovery_objectives" in existing_tables:
        bind.execute(
            sa.text(
                """
                UPDATE recovery_objectives
                SET tenant_id = (
                    SELECT users.tenant_id
                    FROM users
                    WHERE users.id = recovery_objectives.owner_id
                )
                WHERE owner_id IS NOT NULL
                  AND EXISTS (
                      SELECT 1 FROM users
                      WHERE users.id = recovery_objectives.owner_id
                  )
                """
            )
        )

    if "resilience_debt" in existing_tables:
        bind.execute(
            sa.text(
                """
                UPDATE resilience_debt
                SET tenant_id = (
                    SELECT change_requests.tenant_id
                    FROM change_requests
                    WHERE change_requests.id = resilience_debt.change_request_id
                )
                WHERE change_request_id IS NOT NULL
                  AND EXISTS (
                      SELECT 1 FROM change_requests
                      WHERE change_requests.id = resilience_debt.change_request_id
                  )
                """
            )
        )
        bind.execute(
            sa.text(
                """
                UPDATE resilience_debt
                SET tenant_id = (
                    SELECT users.tenant_id
                    FROM users
                    WHERE users.id = resilience_debt.reported_by_id
                )
                WHERE tenant_id = :orphaned
                  AND reported_by_id IS NOT NULL
                  AND EXISTS (
                      SELECT 1 FROM users
                      WHERE users.id = resilience_debt.reported_by_id
                  )
                """
            ),
            {"orphaned": ORPHANED_TENANT},
        )

    if "audit_events" in existing_tables:
        bind.execute(
            sa.text(
                """
                UPDATE audit_events
                SET tenant_id = (
                    SELECT users.tenant_id
                    FROM users
                    WHERE users.id = audit_events.user_id
                )
                WHERE user_id IS NOT NULL
                  AND EXISTS (
                      SELECT 1 FROM users
                      WHERE users.id = audit_events.user_id
                  )
                """
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # 1. Decrypt external_id_encrypted back to external_id BEFORE dropping column (never lose data)
    if "aws_connections" in existing_tables:
        aws_cols = {c["name"] for c in inspector.get_columns("aws_connections")}
        if "external_id_encrypted" in aws_cols:
            enc_rows = bind.execute(
                sa.text(
                    "SELECT id, external_id_encrypted FROM aws_connections "
                    "WHERE external_id_encrypted IS NOT NULL AND TRIM(external_id_encrypted) != ''"
                )
            ).fetchall()
            if enc_rows:
                fernet = _get_fernet_from_env(
                    "decrypt external_id_encrypted during downgrade without data loss"
                )
                for row_id, enc_val in enc_rows:
                    try:
                        decrypted = fernet.decrypt(str(enc_val).encode("utf-8")).decode("utf-8")
                    except Exception as exc:
                        raise RuntimeError(
                            "Failed to decrypt external_id_encrypted during downgrade; aborting to prevent data loss."
                        ) from exc
                    bind.execute(
                        sa.text(
                            "UPDATE aws_connections SET external_id = :plain WHERE id = :row_id"
                        ),
                        {"plain": decrypted, "row_id": row_id},
                    )
            op.drop_column("aws_connections", "external_id_encrypted")

    # 2. Drop tenant_id indexes and columns in reverse order
    for table_name in reversed(TENANT_TABLES):
        if table_name not in existing_tables:
            continue
        indexes = {idx["name"] for idx in inspector.get_indexes(table_name)}
        idx_name = f"ix_{table_name}_tenant_id"
        if idx_name in indexes:
            op.drop_index(idx_name, table_name=table_name)
        cols = {c["name"] for c in inspector.get_columns(table_name)}
        if "tenant_id" in cols:
            op.drop_column(table_name, "tenant_id")
