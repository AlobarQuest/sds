"""An instance started on a record of its own, which a test leaves unmigrated, or moves on."""

import pytest
from sqlalchemy import text

from tests.instance.run.test_serving import starting
from tests.record.conftest import new_database, server

__all__ = ["new_database", "server"]


@pytest.fixture
def start_on(tmp_path, values, capsys):
    return lambda database: starting(tmp_path, values, database, capsys)()


def say_the_last_migration_is(database, name):
    with database.engine("owner").begin() as connection:
        connection.execute(text("UPDATE public.alembic_version SET version_num = :n"), {"n": name})
