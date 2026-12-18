"""The secret store station takes a migrations' run's call through the migrate caller the wiring
joins, names the member as acted on only when the run is done, whatever its exit code (rule 25), and
refuses a run's call with no caller joined, or one that names nothing it may act on, before anything
is asked."""

import pytest

from sds.identity_and_secrets import migrate_call
from sds.identity_and_secrets.landlord_migrate import (
    Migrate,
    MigrateAnswer,
    MigrationRun,
    couldnt_migrate,
)
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.modules.secret_store.station import NAMES_NOTHING, NO_MIGRATIONS, SecretStoreStation
from tests.modules.secret_store.conftest import ACTOR, MEMBER, NOW, WORK_NAME, secret_store_call

RUN = MigrationRun(
    app="member-a-app",
    database="member-a-db",
    command="migrate",
    commit="c" * 40,
    ask_id=migrate_call.ask_id_of(WORK_NAME, "c" * 40, "member-a-db"),
)


class Migrations:
    def __init__(self, answer):
        self.answer = answer
        self.asked = []

    def migrate(self, run):
        self.asked.append(run)
        return self.answer


def station_with(caller, migrations):
    return SecretStoreStation(ACTOR, caller, clock=lambda: NOW, migrations=migrations)


@pytest.mark.parametrize("code", [0, 1])
def test_a_done_run_names_the_member_it_acted_on_and_its_exit_code(caller, code):
    migrations = Migrations(MigrateAnswer(Migrate.DONE, exit_code=code))

    reply = station_with(caller, migrations).call(secret_store_call(migrate_call.ask(RUN)))

    assert migrations.asked == [RUN]
    assert reply.acted_on == (MEMBER,)
    assert migrate_call.read_reply(reply.data, RUN).exit_code == code


@pytest.mark.parametrize(
    "answer",
    [
        MigrateAnswer(Migrate.REFUSED, refusal=Refusal.NOT_ON_THE_LIST),
        couldnt_migrate("made-up"),
    ],
)
def test_a_run_not_done_acted_on_nothing(caller, answer):
    reply = station_with(caller, Migrations(answer)).call(secret_store_call(migrate_call.ask(RUN)))

    assert reply.acted_on == ()
    assert migrate_call.read_reply(reply.data, RUN).answer is answer.answer


@pytest.mark.parametrize(
    ("joined", "may_act_on", "message"),
    [(False, (MEMBER,), NO_MIGRATIONS), (True, (), NAMES_NOTHING)],
    ids=["no caller joined", "names nothing"],
)
def test_a_run_that_cant_be_asked_is_refused_before_anything_is_asked(
    caller, joined, may_act_on, message
):
    migrations = Migrations(MigrateAnswer(Migrate.DONE, exit_code=0))
    station = station_with(caller, migrations if joined else None)

    with pytest.raises(ValueError, match=message):
        station.call(secret_store_call(migrate_call.ask(RUN), may_act_on=may_act_on))

    assert migrations.asked == []
