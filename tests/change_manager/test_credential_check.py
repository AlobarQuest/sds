"""Change Manager's check of its own credential (rule 16's probe for a rotation): one read of the
instance's record with the credential as it's placed now and no login. Passed when the instance
refuses only the missing login, failed when it refuses the credential or none is placed, and
couldn't check for anything else. Its path gives the answer alone."""

import json
import secrets

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sds.change_manager.caller import Caller
from sds.change_manager.credential_check import ANSWER_FIELD, credential_check_route
from sds.change_manager.sign_in_parts import CREDENTIAL_CHECK_PATH
from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.placed_file import CredentialAnswer, PlacedFile
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from sds.instance.web import wire
from sds.intake.answers import Refusal, Taken
from tests.change_manager.conftest import (
    INSTANCE,
    INSTANCE_URL,
    MadeUpInstance,
    inert_change_manager,
    to_the_instance,
)

LOGIN_REFUSED = {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: Refusal.LOGIN_REFUSED.name}


def test_the_real_instance_takes_the_placed_credential(real_caller):
    assert real_caller.check_credential() is Answer.PASSED


def test_the_real_instance_refuses_a_value_it_doesnt_list(real_caller, placed):
    placed.holds(SecretValue(f"made-up-other-{secrets.token_hex(16)}"))

    assert real_caller.check_credential() is Answer.FAILED


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (400, LOGIN_REFUSED, Answer.PASSED),
        (403, {"error": {}}, Answer.FAILED),
        (401, {"error": {}}, Answer.FAILED),
        (
            400,
            {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: Refusal.A_SECRET.name},
            Answer.COULDNT_CHECK,
        ),
        (400, {**LOGIN_REFUSED, "more": 1}, Answer.COULDNT_CHECK),
        (200, {"works": []}, Answer.COULDNT_CHECK),
        (503, {wire.TAKEN: Taken.COULDNT_CHECK.value}, Answer.COULDNT_CHECK),
        (500, b"not json", Answer.COULDNT_CHECK),
    ],
)
def test_the_instances_reply_gives_the_answer(caller, instance, status, body, expected):
    instance.replies(status, body)

    assert caller.check_credential() is expected


def test_no_reply_couldnt_check(placed):
    caller = Caller(
        INSTANCE,
        Outbound(MadeUpInstance(raises=TimeoutError()), sleep=lambda seconds: None),
        placed,
    )

    assert caller.check_credential() is Answer.COULDNT_CHECK


def test_a_credential_that_couldnt_be_read_couldnt_check_and_sends_nothing(
    caller, instance, placed
):
    placed.answer = CredentialAnswer(Read.COULDNT_CHECK, reason="made-up")

    assert caller.check_credential() is Answer.COULDNT_CHECK
    assert instance.sent == []


def test_a_credential_file_that_isnt_there_is_failed_and_sends_nothing(instance, tmp_path):
    caller = Caller(INSTANCE, to_the_instance(instance), PlacedFile(tmp_path / "not-placed"))

    assert caller.check_credential() is Answer.FAILED
    assert instance.sent == []


def test_a_credential_file_thats_there_and_cant_be_read_couldnt_check(instance, tmp_path):
    path = tmp_path / "placed"
    path.write_text("made-up")
    path.chmod(0o444)
    caller = Caller(INSTANCE, to_the_instance(instance), PlacedFile(path))

    assert caller.check_credential() is Answer.COULDNT_CHECK
    assert instance.sent == []


def test_it_reads_the_record_with_the_credential_alone(caller, instance, placed, credential_text):
    instance.replies(400, LOGIN_REFUSED)

    caller.check_credential()

    [(method, url, headers, body)] = instance.sent
    assert (method, url, body) == ("GET", f"{INSTANCE_URL}{wire.RECORD}", None)
    assert headers[wire.CREDENTIAL_HEADER] == credential_text
    assert "Authorization" not in headers
    assert placed.reads == 1


@pytest.mark.parametrize("answer", list(Answer))
def test_the_path_gives_the_answer_alone(answer):
    class Answers:
        def check_credential(self):
            return answer

    application = FastAPI()
    application.include_router(credential_check_route(Answers()))

    response = TestClient(application).get(CREDENTIAL_CHECK_PATH)

    assert response.status_code == 200
    assert response.json() == {ANSWER_FIELD: answer.value}
    assert response.headers["Cache-Control"] == "no-store"


def test_change_managers_application_mounts_the_path():
    response = TestClient(inert_change_manager("a" * 40)).get(CREDENTIAL_CHECK_PATH)

    assert json.loads(response.content) == {ANSWER_FIELD: Answer.COULDNT_CHECK.value}
