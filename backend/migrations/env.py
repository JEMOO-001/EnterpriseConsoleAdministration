"""Alembic environment for Console operation storage.

Online upgrades receive an open connection from app.storage, so this file never reads a
database URL or credential. Offline mode renders DDL for a named dialect without connecting.
"""

from alembic import context

from app.storage.schema import metadata

config = context.config

if context.is_offline_mode():
    context.configure(
        url=config.get_main_option("sqlalchemy.url"), target_metadata=metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    connection = config.attributes.get("connection")
    if connection is None:
        raise RuntimeError("Run operation-storage migrations with `python scripts/backend.py migrate`.")
    context.configure(
        connection=connection,
        target_metadata=metadata,
        render_as_batch=connection.dialect.name == "sqlite",
    )
    with context.begin_transaction():
        context.run_migrations()
