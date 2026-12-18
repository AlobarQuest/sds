"""The footprint's migrations: the command the npm toolchain module declares that the member picks,
the folder in the member that holds its migrations, and the landlord's names for the databases they
run on (D-166, D-172)."""

from dataclasses import FrozenInstanceError

import pytest

from sds.members_and_directives.footprint import MakePart, Migrations

MIGRATIONS = Migrations("migrate", "db/migrations", ("db-resource-1",))
# Distinctive, so a test can show a refusal repeats no value.
MARKED = "marked-value"


def test_a_make_part_has_no_migrations_unless_given(member):
    assert MakePart(member, "app-a-repository").migrations is None
    part = MakePart(member, "app-a-repository", migrations=MIGRATIONS)
    assert part.migrations == MIGRATIONS


def test_the_migrations_hold_a_file_under_their_folder_and_no_other():
    assert MIGRATIONS.holds("db/migrations/0002_orders.sql")
    assert MIGRATIONS.holds("db/migrations/old/0001_start.sql")
    assert not MIGRATIONS.holds("db/migrations")
    assert not MIGRATIONS.holds("db/migrations-old/0001_start.sql")
    assert not MIGRATIONS.holds("app/db/migrations/0001_start.sql")


@pytest.mark.parametrize(
    "path",
    [
        "db/migrations/../src/app.js",
        "./db/migrations/0001_start.sql",
        "db/migrations/./0001_start.sql",
        "db/migrations//0001_start.sql",
        "db/migrations/old/",
    ],
)
def test_a_path_with_a_dot_segment_or_one_check_path_refuses_isnt_held(path):
    assert not MIGRATIONS.holds(path)


@pytest.mark.parametrize(
    "wrong",
    [
        ("test", "db/migrations", ("db-resource-1",)),
        (MARKED, "db/migrations", ("db-resource-1",)),
        ("migrate", "/db/migrations", ("db-resource-1",)),
        ("migrate", "db/migrations/", ("db-resource-1",)),
        ("migrate", "db/../migrations", ("db-resource-1",)),
        ("migrate", "", ("db-resource-1",)),
        ("migrate", "db/migrations", ()),
        ("migrate", "db/migrations", ["db-resource-1"]),
        ("migrate", "db/migrations", (MARKED.upper(),)),
        ("migrate", "db/migrations", ("db-resource-1", "db-resource-1")),
    ],
    ids=str,
)
def test_migrations_of_another_shape_are_refused_without_repeating_a_value(wrong):
    with pytest.raises(ValueError) as refused:
        Migrations(*wrong)
    assert MARKED not in str(refused.value).lower()


@pytest.mark.parametrize("wrong", [("migrate", "db/migrations"), "migrate"])
def test_a_make_parts_migrations_are_migrations_or_none(member, wrong):
    with pytest.raises(ValueError):
        MakePart(member, "app-a-repository", migrations=wrong)


def test_migrations_cant_be_changed():
    with pytest.raises(FrozenInstanceError):
        setattr(MIGRATIONS, "command", "test")
