"""Make's statement for a candidate, written by this module from the round's write and the
footprint, never by a model (D-121; rules 22 and 34).

When the round's commit changes a file in the folder the footprint's migrations name, written or
removed, the statement names running the member's migrations on each database they run on, one
item for each, in the footprint's order (D-172). Otherwise, and for a member with no migrations, it
names nothing. Verify compares each item with what the approved version may touch.
"""

from collections.abc import Iterable

from sds.members_and_directives.footprint import MakePart
from sds.propose.what_it_may_touch import ItemKind


def migrations_statement(part: MakePart, paths: Iterable[str]) -> tuple[tuple[ItemKind, str], ...]:
    """The databases to migrate, as statement items, when any of `paths` is a migration."""
    migrations = part.migrations
    if migrations is None or not any(migrations.holds(path) for path in paths):
        return ()
    return tuple((ItemKind.DATABASE, database) for database in migrations.databases)
