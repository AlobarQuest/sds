"""The migrations, on PostgreSQL: up, down, and what they leave."""

import ast
import logging
import subprocess
import sys

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import text

from sds.record.member_entries import MemberName
from sds.record.migrate import (
    VERSIONS,
    Standing,
    are_applied,
    downgrade,
    last_migration,
    migrate,
    number_of,
    standing,
)
from sds.record.samples import about_member, every_kind
from sds.record.table import METADATA


def test_the_code_and_the_migrations_hold_the_same_table(database):
    with database.engine("owner").connect() as connection:
        options = {"include_schemas": True, "include_name": lambda name, kind, parents: True}
        context = MigrationContext.configure(connection, opts=options)
        assert [
            change for change in compare_metadata(context, METADATA) if "alembic" not in str(change)
        ] == []
        tables = text(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'record' "
            "ORDER BY table_name"
        )
        columns = text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'record' AND table_name = :table ORDER BY ordinal_position"
        )
        names = connection.execute(tables).scalars().all()
        assert names == sorted(table.name for table in METADATA.sorted_tables)
        for table in METADATA.sorted_tables:
            found = connection.execute(columns, {"table": table.name}).scalars().all()
            assert found == [column.name for column in table.columns]


def test_migrating_twice_changes_nothing(new_database, work):
    database = new_database().in_service()
    with database.engine("owner").connect() as connection:
        assert are_applied(connection, (VERSIONS,))
    for entry in every_kind(work):
        database.record().add(entry)
    database.in_service()
    assert database.record().entries(work) == every_kind(work)


def test_an_empty_record_goes_down_and_up_again(new_database, work):
    database = new_database().in_service()
    downgrade(database.engine("owner"))
    with database.engine("owner").connect() as connection:
        assert connection.execute(text("SELECT to_regnamespace('record')")).scalar() is None
        assert not are_applied(connection, (VERSIONS,))
    database.in_service()
    database.record().add(every_kind(work)[0])
    assert len(database.record().entries(work)) == 1
    database.member_record().add(about_member(MemberName("client", "member"))[0])


def test_going_down_is_refused_when_it_loses_an_entry(new_database, work):
    database = new_database().in_service()
    database.record().add(every_kind(work)[0])
    with pytest.raises(RuntimeError, match="loses"):
        downgrade(database.engine("owner"))
    assert len(database.record().entries(work)) == 1


def test_a_migration_that_stops_leaves_nothing(new_database):
    database = new_database()
    with database.engine("owner").begin() as connection:
        connection.execute(text("CREATE SCHEMA record"))
        connection.execute(text("CREATE FUNCTION record.give_number() RETURNS int RETURN 1"))
    with pytest.raises(Exception, match="already exists"):
        migrate(database.engine("owner"))
    with database.engine("owner").connect() as connection:
        assert connection.execute(text("SELECT to_regclass('record.entries')")).scalar() is None
        assert not are_applied(connection, (VERSIONS,))


def test_importing_the_record_migrates_nothing_and_sets_up_no_logging():
    code = (
        "import logging, pathlib, sds.record, importlib\n"
        "for path in sorted(pathlib.Path(sds.record.__path__[0]).glob('*.py')):\n"
        "    importlib.import_module(f'sds.record.{path.stem}')\n"
        "print(logging.getLogger().handlers, logging.getLogger('alembic').level)\n"
    )
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True)
    assert (done.returncode, done.stdout.strip()) == (0, "[] 0"), done.stderr


def test_migrating_sets_up_no_logging(new_database):
    before = logging.getLogger("alembic").handlers, logging.getLogger("alembic").level
    new_database().in_service()
    assert (logging.getLogger("alembic").handlers, logging.getLogger("alembic").level) == before


def test_each_migration_is_named_as_its_file_and_numbered_in_order():
    names = sorted(path.stem for path in VERSIONS.glob("*.py"))
    assert [number_of(name) for name in names] == list(range(1, len(names) + 1))
    assert last_migration() == names[-1]
    for name in names:
        assert f'"{name}"\n' in (VERSIONS / f"{name}.py").read_text().partition("down_")[0]


@pytest.mark.parametrize(
    ("applied", "stands"),
    [
        (last_migration(), Standing.CURRENT),
        ("0001_baseline", Standing.BEHIND),
        ("0003_next", Standing.ONE_AHEAD),
        ("0004_two_ahead", Standing.UNKNOWN),
        ("0002_another", Standing.UNKNOWN),
        ("next", Standing.UNKNOWN),
    ],
)
def test_a_record_stands_by_the_last_migration_applied(new_database, applied, stands):
    database = new_database().migrated()
    with database.engine("owner").begin() as connection:
        connection.execute(text("UPDATE alembic_version SET version_num = :n"), {"n": applied})
        assert standing(connection) is stands


def test_a_record_with_no_migration_is_behind(new_database):
    with new_database().engine("owner").connect() as connection:
        assert standing(connection) is Standing.BEHIND


def test_no_migration_imports_the_record():
    """What a migration did once stays what it does, whatever the code becomes."""
    for path in VERSIONS.glob("*.py"):
        names = [
            alias.name if isinstance(node, ast.Import) else node.module
            for node in ast.walk(ast.parse(path.read_text()))
            if isinstance(node, (ast.Import, ast.ImportFrom))
            for alias in node.names
        ]
        assert names
        assert not [name for name in names if str(name).startswith("sds")]
