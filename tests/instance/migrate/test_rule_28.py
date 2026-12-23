"""Rule 28, the part of the check on a copy: it never writes to the record itself, whatever its
answer, and what the running part may do to the record stays as it was."""

import pytest
from sqlalchemy import text

from tests.instance.migrate.conftest import everything_in

STATEMENTS = {
    "passed": ("CREATE TABLE record.other (x int)",),
    "failed": (
        "ALTER TABLE record.entries DISABLE TRIGGER refuse_change",
        "TRUNCATE record.entries",
    ),
    "couldn't check": ("DROP TABLE record.member_entries",),
}
LET_IN = text(
    "SELECT c.relname, c.relacl::text FROM pg_class c "
    "JOIN pg_namespace n ON n.oid = c.relnamespace "
    "WHERE n.nspname = 'record' ORDER BY 1"
)


def granted(database):
    with database.engine("owner").connect() as connection:
        held = connection.execute(LET_IN).all()
    database.close()
    return held


@pytest.mark.parametrize("answer", STATEMENTS)
def test_rule_28_the_check_on_a_copy_never_writes_to_the_record(
    in_service, settings_for, checking, next_migration, answer
):
    before, let_in = everything_in(in_service), granted(in_service)
    versions = next_migration(*STATEMENTS[answer])
    _code, [logged] = checking(settings_for(in_service), versions=versions)
    assert logged["answer"] == answer
    assert everything_in(in_service) == before
    assert granted(in_service) == let_in
