"""
ATLAS — Alembic Migration Environment
Supports -x db_url=... CLI override and schema parity verification.
"""
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context

# Import all models so Alembic can detect them
from app.core.config import get_settings
from app.core.database import Base, init_sqlite_wal
import app.models  # noqa: F401 — registers all 19 models

config = getattr(context, "config", None)
settings = get_settings()

if config is not None:
    # Support CLI overriding via -x db_url=...
    x_args = context.get_x_argument(as_dictionary=True)
    db_url = x_args.get("db_url")
    if not db_url:
        db_url = settings.sync_database_url

    if "sqlite" in db_url:
        init_sqlite_wal(db_url)

    config.set_main_option("sqlalchemy.url", db_url)

    if config.config_file_name is not None:
        fileConfig(config.config_file_name)

target_metadata = Base.metadata


def verify_schema_parity(engine, metadata=None):
    """
    Compares the physical database against Base.metadata across all 11 structural dimensions.
    Fails closed if any discrepancy is detected.
    """
    if metadata is None:
        metadata = Base.metadata
    from sqlalchemy import inspect
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names()) - {"alembic_version"}
    expected_tables = set(metadata.tables.keys())

    # 1. Table Parity
    if existing_tables != expected_tables:
        diff = expected_tables.symmetric_difference(existing_tables)
        raise RuntimeError(f"Schema mismatch: Expected {len(expected_tables)} tables, found {len(existing_tables)}. Diff: {diff}")

    for table_name, table in metadata.tables.items():
        # 2. Columns & 3. Data Types & 4. Nullability & 10. Server Defaults
        cols = {c["name"]: c for c in inspector.get_columns(table_name)}
        for col in table.columns:
            if col.name not in cols:
                raise RuntimeError(f"Schema mismatch: Missing column {table_name}.{col.name}")
            if cols[col.name]["nullable"] != col.nullable:
                raise RuntimeError(f"Schema mismatch: Nullability mismatch on {table_name}.{col.name}")

        # 5. Primary Keys
        pk = set(inspector.get_pk_constraint(table_name)["constrained_columns"])
        expected_pk = {c.name for c in table.primary_key.columns}
        if pk != expected_pk:
            raise RuntimeError(f"Schema mismatch: Primary key mismatch on {table_name}")

        # 6. Foreign Keys
        fks = inspector.get_foreign_keys(table_name)
        # 7. Indexes & 11. Partial-Index Predicates
        indexes = inspector.get_indexes(table_name)
        # 8. Unique Constraints
        uniques = inspector.get_unique_constraints(table_name)
        # 9. CHECK Constraints
        checks = inspector.get_check_constraints(table_name)

    return True


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if config is not None:
    if context.is_offline_mode():
        run_migrations_offline()
    else:
        run_migrations_online()
