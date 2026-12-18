"""Make's statement for a candidate: one item, "run the member's migrations on this database", for
each database the footprint names for the member's migrations, when the round's commit changes a
file under the folder that holds them; none otherwise (D-121, D-172). A module writes it from the
round's write and the footprint, never a model (rules 22, 34)."""

import pytest

from sds.make import launch_calls
from sds.make.asking import Answered
from sds.make.candidate import Candidate
from sds.make.statement import migrations_statement
from sds.members_and_directives.footprint import MakePart, Migrations
from sds.members_and_directives.people import Client, Member
from sds.modules.github.branch_writer import Removed
from sds.modules.github.round_write import RoundWrite, RoundWriteAnswer, WrittenBlob
from sds.propose.what_it_may_touch import ItemKind

MEMBER = Member("app-a", Client("client-a", "a passkey"))
MIGRATIONS = Migrations("migrate", "db/migrations", ("db-resource-1", "db-resource-2"))
PART = MakePart(MEMBER, "repository-resource-1", migrations=MIGRATIONS)
HEAD, COMMIT = "a" * 40, "e" * 40
BOTH = ((ItemKind.DATABASE, "db-resource-1"), (ItemKind.DATABASE, "db-resource-2"))


def written(*files):
    answer = RoundWriteAnswer(
        RoundWrite.WRITTEN, commit=COMMIT, branch="sds/work-1/round-1", files=files
    )
    return Answered(answer, "the round's write")


def blob(path):
    return WrittenBlob(path, "100644", "f" * 40)


@pytest.mark.parametrize(
    "paths",
    [
        ["db/migrations/0002_orders.sql"],
        ["app/menu.py", "db/migrations/0002_orders.sql", "db/migrations/0003_items.sql"],
    ],
)
def test_a_changed_migration_states_each_of_the_footprints_databases_once(paths):
    assert migrations_statement(PART, paths) == BOTH


@pytest.mark.parametrize(
    "paths",
    [
        [],
        ["app/menu.py"],
        ["db/migrations-old/0001.sql", "db/migrations"],
        ["x/db/migrations/1.sql"],
    ],
)
def test_no_changed_migration_states_nothing(paths):
    assert migrations_statement(PART, paths) == ()


def test_a_member_with_no_migrations_states_nothing():
    part = MakePart(MEMBER, "repository-resource-1")
    assert migrations_statement(part, ["db/migrations/0002_orders.sql"]) == ()


def test_the_candidate_made_holds_the_statement_for_a_changed_migration():
    returned = launch_calls.made(written(blob("db/migrations/0002_orders.sql")), HEAD, PART)
    assert returned.made is not None
    assert returned.made.candidate == Candidate(commit=COMMIT, base=HEAD, statement=BOTH)


def test_a_removed_migration_is_a_changed_one():
    returned = launch_calls.made(written(Removed("db/migrations/0001_start.sql")), HEAD, PART)
    assert returned.made is not None
    assert returned.made.candidate.statement == BOTH


def test_the_candidate_made_holds_no_statement_when_no_migration_changed():
    returned = launch_calls.made(written(blob("app/menu.py")), HEAD, PART)
    assert returned.made is not None
    assert returned.made.candidate == Candidate(commit=COMMIT, base=HEAD)
