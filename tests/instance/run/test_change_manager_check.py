"""The instance's ask of Change Manager's credential check, for a rotation: a GET of its path at
Change Manager's host, with no credential, whose reply is passed or failed only in its closed
form, and couldn't check otherwise. Nothing here is real."""

import pytest

from sds.change_manager.credential_check import ANSWER_FIELD, FRESH
from sds.change_manager.sign_in_parts import CREDENTIAL_CHECK_PATH
from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import Outbound, Reply
from sds.instance.change_manager_check import credential_taken
from tests.modules.running_commit.conftest import FakeApp, reply_with

HOST = "change-manager.example.test"


def asked(*replies, raises=None):
    fake = FakeApp(raises=raises)
    fake.answer(*replies)
    answer = credential_taken(HOST, Outbound(fake, sleep=lambda seconds: None), timeout=5.0)
    return answer, fake


@pytest.mark.parametrize("answer", [Answer.PASSED, Answer.FAILED])
def test_its_closed_form_gives_its_answer(answer):
    given, fake = asked(reply_with({ANSWER_FIELD: answer.value}))

    assert given is answer
    [sent] = fake.sent
    assert (sent.method, sent.host, sent.path, sent.body) == (
        "GET",
        HOST,
        CREDENTIAL_CHECK_PATH,
        None,
    )
    assert "Authorization" not in sent.headers


@pytest.mark.parametrize(
    "reply",
    [
        reply_with({ANSWER_FIELD: Answer.COULDNT_CHECK.value}),
        reply_with({ANSWER_FIELD: "maybe"}),
        reply_with({ANSWER_FIELD: [Answer.PASSED.value]}),
        reply_with({ANSWER_FIELD: Answer.PASSED.value, "more": 1}),
        reply_with({ANSWER_FIELD: Answer.PASSED.value}, status=500),
        reply_with({ANSWER_FIELD: Answer.PASSED.value}, status=302),
        Reply(200, b"not json"),
    ],
)
def test_any_other_reply_couldnt_check(reply):
    assert asked(reply)[0] is Answer.COULDNT_CHECK


def test_no_reply_couldnt_check():
    assert asked(raises=TimeoutError())[0] is Answer.COULDNT_CHECK


def test_it_asks_for_a_check_begun_after_the_ask():
    _given, fake = asked(reply_with({ANSWER_FIELD: Answer.PASSED.value}))

    [sent] = fake.sent
    assert FRESH.items() <= sent.headers.items()
