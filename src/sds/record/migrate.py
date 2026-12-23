"""Apply the migrations, and say where a record stands beside them. Nothing calls this when it's
imported.

Each migration's name is its file's, and starts with its number, one more than the one before it.
A release adds one migration at most (`sds.record.last_release` holds it), so a record one number
past this code's last migration is one release ahead of it.
"""

import os
from collections.abc import Sequence
from enum import Enum
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, Engine

HOME = Path(__file__).parent / "schema"
VERSIONS = HOME / "versions"


class Standing(Enum):
    """Where a record stands beside the migrations the code holds."""

    CURRENT = "every migration is applied"
    BEHIND = "a migration isn't applied yet"
    ONE_AHEAD = "it's one release ahead"
    UNKNOWN = "its migrations aren't this code's, or the next release's"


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
    return set(applied_to(connection)) == set(ScriptDirectory.from_config(config).get_heads())


def standing(connection: Connection, versions: Sequence[Path] = (VERSIONS,)) -> Standing:
    """A record with no migration applied is behind."""
    held = ScriptDirectory.from_config(_config(connection, versions))
    applied, last = set(applied_to(connection)), set(held.get_heads())
    if applied == last:
        return Standing.CURRENT
    if applied <= {path.stem for folder in versions for path in folder.glob("*.py")}:
        return Standing.BEHIND
    numbers = [number_of(name) for name in (*applied, *last)]
    if len(numbers) == 2 and None not in numbers and numbers[0] == (numbers[1] or 0) + 1:
        return Standing.ONE_AHEAD
    return Standing.UNKNOWN


def applied_to(connection: Connection) -> tuple[str, ...]:
    """The name of the last migration applied, or none."""
    return MigrationContext.configure(connection).get_current_heads()


def last_migration() -> str:
    """The name of this code's last migration."""
    config = Config()
    config.set_main_option("script_location", _escaped(HOME))
    [last] = ScriptDirectory.from_config(config).get_heads()
    return last


def number_of(migration: str) -> int | None:
    """The number a migration's name starts with, or None for a name with none."""
    number, _, rest = migration.partition("_")
    return int(number) if rest and number.isascii() and number.isdigit() else None


def _config(connection: Connection, versions: Sequence[Path]) -> Config:
    config = Config()
    config.set_main_option("script_location", _escaped(HOME))
    config.set_main_option("path_separator", "os")
    config.set_main_option("version_locations", _escaped(os.pathsep.join(map(str, versions))))
    config.attributes["connection"] = connection
    return config


def _escaped(value: object) -> str:
    return str(value).replace("%", "%%")
