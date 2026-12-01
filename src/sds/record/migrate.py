"""Apply the migrations. Nothing calls this when it's imported."""

import os
from collections.abc import Sequence
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, Engine

HOME = Path(__file__).parent / "schema"
VERSIONS = HOME / "versions"


def migrate(engine: Engine, versions: Sequence[Path] = (VERSIONS,)) -> None:
    """Apply all of them as one act, as the record's owner."""
    with engine.begin() as connection:
        migrate_on(connection, versions)


def migrate_on(connection: Connection, versions: Sequence[Path]) -> None:
    command.upgrade(_config(connection, versions), "heads")


def downgrade(engine: Engine) -> None:
    """Take every migration back. Refused when that loses an entry."""
    with engine.begin() as connection:
        command.downgrade(_config(connection, (VERSIONS,)), "base")


def are_applied(connection: Connection, versions: Sequence[Path]) -> bool:
    config = _config(connection, versions)
    applied = MigrationContext.configure(connection).get_current_heads()
    return set(applied) == set(ScriptDirectory.from_config(config).get_heads())


def _config(connection: Connection, versions: Sequence[Path]) -> Config:
    config = Config()
    config.set_main_option("script_location", _escaped(HOME))
    config.set_main_option("path_separator", "os")
    config.set_main_option("version_locations", _escaped(os.pathsep.join(map(str, versions))))
    config.attributes["connection"] = connection
    return config


def _escaped(value: object) -> str:
    return str(value).replace("%", "%%")
