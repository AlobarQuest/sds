"""The landlord's run of a member app's migrations as a module call: the ask, the reply, and the
reply's strict read (rule 30), and the one ask id for each run a work asks (rule 21)."""

import json
from datetime import UTC, datetime

import pytest

from sds.identity_and_secrets import backup_call, migrate_call
from sds.identity_and_secrets.landlord_migrate import (
    Migrate,
    MigrateAnswer,
    MigrationRun,
    couldnt_migrate,
)
from sds.identity_and_secrets.landlord_replies import Refusal, is_a_name
from sds.orchestrator.work_name import work_name

STARTED = datetime(2026, 12, 17, 2, 0, tzinfo=UTC)
WORK = work_name("work-1", STARTED)
COMMIT = "c" * 40
DATABASE = "member-a-db"
ASK_ID = migrate_call.ask_id_of(WORK, COMMIT, DATABASE)
RUN = MigrationRun(
    app="member-a-app", database=DATABASE, command="migrate", commit=COMMIT, ask_id=ASK_ID
)
MARKER = "zz-migrate-marker"


def test_a_runs_ask_id_is_a_landlord_name_and_the_same_for_the_work_commit_and_database():
    assert is_a_name(ASK_ID)
    assert migrate_call.ask_id_of(WORK, COMMIT, DATABASE) == ASK_ID
    assert migrate_call.ask_id_of(WORK, "d" * 40, DATABASE) != ASK_ID
    assert migrate_call.ask_id_of(WORK, COMMIT, "member-a-cache") != ASK_ID
    assert migrate_call.ask_id_of(work_name("work-2", STARTED), COMMIT, DATABASE) != ASK_ID


def test_a_work_recreated_under_the_same_id_asks_with_another_ask_id():
    recreated = work_name("work-1", datetime(2026, 12, 18, 9, 30, tzinfo=UTC))
    assert migrate_call.ask_id_of(recreated, COMMIT, DATABASE) != ASK_ID


def test_the_ask_is_read_back_as_it_was_written_and_isnt_a_backups():
    text = migrate_call.ask(RUN)
    assert migrate_call.asked(text) == RUN
    assert migrate_call.ASK_KEYS != backup_call.ASK_KEYS
    with pytest.raises(ValueError):
        backup_call.asked(text)


@pytest.mark.parametrize(
    "changed",
    [{"command": "test"}, {"commit": "c" * 7}, {"app": "Not A Name"}, {"database": 7}, {"x": "y"}],
)
def test_an_ask_of_another_shape_is_refused(changed):
    body = json.loads(migrate_call.ask(RUN)) | changed
    with pytest.raises(ValueError):
        migrate_call.asked(json.dumps(body))


@pytest.mark.parametrize(
    "answer",
    [
        MigrateAnswer(Migrate.DONE, exit_code=0),
        MigrateAnswer(Migrate.DONE, exit_code=255),
        MigrateAnswer(Migrate.REFUSED, refusal=Refusal.NOT_ON_THE_LIST),
        MigrateAnswer(Migrate.REFUSED, refusal=Refusal.WRONG_DATABASE),
        MigrateAnswer(Migrate.REFUSED, refusal=Refusal.BUILD_FAILED),
    ],
)
def test_each_answer_is_read_back_as_it_was_written(answer):
    assert migrate_call.read_reply(migrate_call.reply(RUN, answer), RUN) == answer


def test_a_couldnt_check_reply_holds_no_reason_and_reads_back_as_the_modules_own():
    text = migrate_call.reply(RUN, couldnt_migrate(MARKER))
    assert MARKER not in text
    assert migrate_call.read_reply(text, RUN).reason == migrate_call.COULDNT_MIGRATE


def _done(**changed):
    return json.dumps(
        json.loads(migrate_call.reply(RUN, MigrateAnswer(Migrate.DONE, exit_code=0))) | changed
    )


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        (f"not json {MARKER}", migrate_call.NOT_AN_OBJECT),
        (_done(answer=MARKER), migrate_call.NOT_AN_ANSWER),
        (_done(refused="not_on_the_list"), migrate_call.NOT_ITS_KEYS),
        (_done(database="member-a-other"), migrate_call.NOT_ASKED),
        (_done(commit="d" * 40), migrate_call.NOT_ASKED),
        (_done(exit_code=256), migrate_call.NOT_AN_EXIT_CODE),
        (_done(exit_code=True), migrate_call.NOT_AN_EXIT_CODE),
        (
            json.dumps(
                json.loads(
                    migrate_call.reply(
                        RUN, MigrateAnswer(Migrate.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
                    )
                )
                | {"refused": MARKER}
            ),
            migrate_call.NOT_A_REFUSAL,
        ),
    ],
)
def test_a_reply_not_of_its_shape_is_couldnt_check_in_fixed_words(text, reason):
    answer = migrate_call.read_reply(text, RUN)
    assert (answer.answer, answer.reason) == (Migrate.COULDNT_CHECK, reason)
