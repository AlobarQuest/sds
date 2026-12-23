"""The migration run's caller (D-172): one POST of the app, the database, the declared command's
name, the merged commit, and the ask id; and done with the exit code alone, the landlord's refusal,
or couldn't check, read from its reply."""

from dataclasses import replace

import pytest

from sds.identity_and_secrets.landlord_migrate import (
    MIGRATE_PATH,
    Migrate,
    MigrateAnswer,
)
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.identity_and_secrets.store import Read
from tests.identity_and_secrets.landlord.conftest import CredentialAnswer, reply
from tests.identity_and_secrets.landlord.migrate.conftest import ASKED, RUN, ran


@pytest.mark.parametrize("code", [0, 1, 255])
def test_a_run_gives_done_with_its_exit_code_alone(migrations, landlord, code):
    landlord.answer(reply(200, ran(exit_code=code)))
    assert migrations.migrate(RUN) == MigrateAnswer(Migrate.DONE, exit_code=code)
    [sent] = landlord.sent
    assert (sent.method, sent.path, sent.json) == ("POST", MIGRATE_PATH, ASKED)


@pytest.mark.parametrize(
    "refusal",
    [
        Refusal.NOT_ON_THE_LIST,
        Refusal.COMMIT_NOT_ON_BRANCH,
        Refusal.WRONG_DATABASE,
        Refusal.BUILD_FAILED,
    ],
)
def test_each_of_the_landlords_refusals_is_refused_by_name(migrations, landlord, refusal):
    landlord.answer(reply(403, {"refused": refusal.value}))
    answer = migrations.migrate(RUN)
    assert (answer.answer, answer.refusal) == (Migrate.REFUSED, refusal)


@pytest.mark.parametrize("refused", [Refusal.OVER_SHARE.value, "made-up"])
def test_a_403_that_isnt_one_of_the_runs_refusals_couldnt_check(migrations, landlord, refused):
    landlord.answer(reply(403, {"refused": refused}))
    assert migrations.migrate(RUN).answer is Migrate.COULDNT_CHECK


@pytest.mark.parametrize("field", ["app", "database"])
def test_a_name_of_another_shape_is_refused_and_nothing_is_sent(migrations, landlord, field):
    answer = migrations.migrate(replace(RUN, **{field: "Not A Name"}))
    assert (answer.answer, answer.refusal) == (Migrate.REFUSED, Refusal.NOT_A_NAME)
    assert landlord.sent == []


@pytest.mark.parametrize(
    "wrong",
    [
        {"ask_id": "Not An Id"},
        {"ask_id": 7},
        {"commit": "main"},
        {"command": "test"},
        {"command": "npm run migrate"},
        {"command": ["migrate"]},
        {"app": 7},
        {"database": None},
    ],
    ids=str,
)
def test_a_run_of_another_shape_is_the_callers_mistake(wrong):
    with pytest.raises(ValueError):
        replace(RUN, **wrong)


def test_a_credential_not_placed_is_couldnt_check_and_nothing_is_sent(migrations, landlord, placed):
    placed.answer = CredentialAnswer(Read.NOT_THERE)
    assert migrations.migrate(RUN).answer is Migrate.COULDNT_CHECK
    assert landlord.sent == []


def test_an_answer_can_only_be_compared_with_is():
    answer = MigrateAnswer(Migrate.COULDNT_CHECK, reason="made up")
    with pytest.raises(TypeError):
        bool(answer)
    with pytest.raises(TypeError):
        bool(answer.answer)


@pytest.mark.parametrize(
    "wrong",
    [
        {"answer": Migrate.DONE},
        {"answer": Migrate.DONE, "exit_code": 256},
        {"answer": Migrate.DONE, "exit_code": True},
        {"answer": Migrate.REFUSED, "exit_code": 0, "refusal": Refusal.NOT_ON_THE_LIST},
        {"answer": Migrate.COULDNT_CHECK, "exit_code": 0, "reason": "made up"},
        {"answer": Migrate.COULDNT_CHECK},
    ],
    ids=str,
)
def test_an_answer_gives_only_what_its_kind_gives(wrong):
    with pytest.raises(ValueError):
        MigrateAnswer(**wrong)
