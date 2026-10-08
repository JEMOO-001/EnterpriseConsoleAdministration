import io
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.util.exc import CommandError
from sqlalchemy.engine import Connection

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"


class SchemaMigrator:
    """Versioned operation-storage schema: Alembic revisions, never an unversioned create_all."""

    def __init__(self, directory: Path = MIGRATIONS):
        self._directory = directory
        self._scripts = ScriptDirectory.from_config(self._config())

    def _config(self, **options) -> Config:
        config = Config(**options)
        # ConfigParser interpolation treats "%" specially.
        config.set_main_option("script_location", str(self._directory).replace("%", "%%"))
        return config

    @property
    def head(self) -> str:
        return self._scripts.get_current_head()

    def is_known(self, revision: str) -> bool:
        try:
            return self._scripts.get_revision(revision) is not None
        except CommandError:
            return False

    @staticmethod
    def current(connection: Connection) -> str | None:
        return MigrationContext.configure(connection).get_current_revision()

    def upgrade(self, connection: Connection, target: str = "head") -> None:
        config = self._config()
        config.attributes["connection"] = connection
        command.upgrade(config, target)

    def downgrade(self, connection: Connection, target: str) -> None:
        config = self._config()
        config.attributes["connection"] = connection
        command.downgrade(config, target)

    def offline_sql(self, dialect_url: str) -> str:
        """Render the upgrade DDL for a dialect without connecting (for review or a DBA run)."""
        buffer = io.StringIO()
        config = self._config(output_buffer=buffer)
        config.set_main_option("sqlalchemy.url", dialect_url.replace("%", "%%"))
        command.upgrade(config, "head", sql=True)
        return buffer.getvalue()
