"""Change Manager's credential is read from where it's placed, once at each call (D-168).

The caller holds the source, never the value. Each read, answer, or acceptance reads the source
once, before anything is sent, and sends that value in its header, so a credential rotated in
place is the one the next call sends. A source that's not there, couldn't check, raises, or gives
what isn't an answer gives couldn't check, naming Change Manager's credential and never its value,
and nothing is sent.
"""

import secrets

import pytest

from sds.change_manager.caller import Acceptance, Caller, Choice
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.placed_file import CredentialAnswer, PlacedFile
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from sds.instance.web import wire
from sds.intake.answers import Taken
from tests.change_manager.conftest import INSTANCE, AnswersAfterReading

FAILED_READS = [
    (CredentialAnswer(Read.NOT_THERE), None, " isn't there"),
    (
        CredentialAnswer(Read.COULDNT_CHECK, reason="made-up file failure"),
        None,
        " couldn't be read",
    ),
    (None, OSError("made-up failure"), " couldn't be read: OSError"),
    ("made-up text, not an answer", None, "'s source gave what isn't an answer"),
]


def sent_credentials(instance):
    return [headers[wire.CREDENTIAL_HEADER] for _method, _url, headers, _body in instance.sent]


@pytest.fixture
def answering():
    return AnswersAfterReading()


def made_up_credential():
    return SecretValue(f"made-up-credential-{secrets.token_hex(16)}")


def test_a_good_credential_is_sent_in_its_header(caller, instance, token, read_body, credential):
    instance.replies(200, read_body)
    assert caller.read(token).taken is Taken.STORED
    assert sent_credentials(instance) == [credential.reveal()]


def test_a_credential_in_a_placed_file_is_sent(instance, token, read_body, credential, tmp_path):
    path = tmp_path / "change-manager-credential"
    path.write_text(credential.reveal())
    path.chmod(0o400)
    caller = Caller(INSTANCE, Outbound(instance, sleep=lambda seconds: None), PlacedFile(path))
    instance.replies(200, read_body)
    assert caller.read(token).taken is Taken.STORED
    assert sent_credentials(instance) == [credential.reveal()]


def test_the_credential_is_read_once_at_each_call_never_when_built(
    answering, placed, token, read_body
):
    caller = Caller(INSTANCE, Outbound(answering, sleep=lambda seconds: None), placed)
    assert placed.reads == 0
    answering.replies(200, read_body)
    read = caller.read(token)
    assert placed.reads == 1
    [version] = read.works[0].versions
    assert caller.answer(token, version, Choice.APPROVE).taken is Taken.STORED
    assert placed.reads == 2
    assert caller.accept(token, read.works[0], 1, Acceptance.ACCEPT).taken is Taken.STORED
    assert placed.reads == 3


def test_a_credential_rotated_in_place_is_sent_at_the_next_call(
    caller, instance, placed, token, read_body, credential
):
    instance.replies(200, read_body)
    caller.read(token)
    rotated = made_up_credential()
    placed.holds(rotated)
    caller.read(token)
    assert sent_credentials(instance) == [credential.reveal(), rotated.reveal()]


@pytest.mark.parametrize(("answer", "raises", "named"), FAILED_READS)
def test_a_failed_read_of_the_credential_couldnt_check_and_sends_nothing(
    answering, placed, token, read_body, credential, answer, raises, named
):
    caller = Caller(INSTANCE, Outbound(answering, sleep=lambda seconds: None), placed)
    answering.replies(200, read_body)
    work = caller.read(token).works[0]
    [version] = work.versions
    answering.sent.clear()
    placed.answer = answer
    placed.raises = raises
    answers = [
        caller.read(token),
        caller.answer(token, version, Choice.APPROVE),
        caller.accept(token, work, 1, Acceptance.ACCEPT),
    ]
    assert answering.sent == []
    for given in answers:
        assert given.taken is Taken.COULDNT_CHECK
        assert given.reason == "Change Manager's credential" + named
        assert credential.reveal() not in repr(given)
        assert "made-up" not in given.reason
