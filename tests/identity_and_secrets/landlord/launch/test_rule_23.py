"""Rule 23, the launch asks' part: the landlord credential goes only where it's used.

The credential goes only into the Authorization header, never the URL or the body. It never shows
in an answer, a reason, a reply's text, or a `repr`, including when the landlord echoes it back. The
launch call never puts a couldn't check's reason in its reply, and no reply's text reaches the
reason its read gives.
"""

import pytest

from sds.identity_and_secrets.landlord_launch import (
    ENDED_STATUS,
    REMOVE_STATUS,
    START_STATUS,
    Remove,
    RemoveAnswer,
    Start,
    StartAnswer,
)
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    CredentialAnswer,
)
from sds.identity_and_secrets.launch_call import (
    COULDNT_REMOVE,
    COULDNT_START,
    read_remove_reply,
    read_start_reply,
    remove_reply,
    start_reply,
)
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from tests.identity_and_secrets.landlord.conftest import CREDENTIAL, NOW, reply
from tests.identity_and_secrets.landlord.launch.conftest import (
    ASKED,
    LAUNCH,
    malformed_remove,
    malformed_start,
    started_body,
)

START_ECHOES = [
    (START_STATUS, started_body(launch=CREDENTIAL)),
    (START_STATUS, started_body(work=CREDENTIAL)),
    (START_STATUS, started_body(expires_at=CREDENTIAL)),
    (START_STATUS, started_body(detail=CREDENTIAL)),
    (START_STATUS, started_body(**{CREDENTIAL: CREDENTIAL})),
    (START_STATUS, CREDENTIAL.encode()),
    (ENDED_STATUS, {"work": CREDENTIAL}),
    (REFUSED_STATUS, {REFUSED_KEY: CREDENTIAL}),
    (401, {"error": f"unknown credential {CREDENTIAL}"}),
    (500, f"Traceback: {CREDENTIAL}".encode()),
]
REMOVE_ECHOES = [
    (REMOVE_STATUS, {"launch": CREDENTIAL}),
    (REMOVE_STATUS, {"launch": LAUNCH, "detail": CREDENTIAL}),
    (ENDED_STATUS, {"launch": CREDENTIAL}),
    (REFUSED_STATUS, {REFUSED_KEY: CREDENTIAL}),
    (500, f"Traceback: {CREDENTIAL}".encode()),
]


def _shows_none(*texts: str) -> None:
    for text in texts:
        assert CREDENTIAL not in text


def _only_in_its_header(sent) -> None:
    assert sent.headers["Authorization"] == f"Bearer {CREDENTIAL}"
    others = [value for name, value in sent.headers.items() if name != "Authorization"]
    assert all(CREDENTIAL not in text for text in (sent.url, *others))
    assert CREDENTIAL.encode() not in (sent.body or b"")


def test_rule_23_the_credential_goes_only_in_the_authorization_header(start, remove, landlord):
    start()
    remove()
    for sent in landlord.sent:
        _only_in_its_header(sent)


def test_rule_23_answers_and_the_callers_repr_show_no_credential(caller, start, remove):
    for answer in (start(), start(), remove(), remove()):
        _shows_none(repr(answer), str(answer))
    _shows_none(repr(caller), str(caller))


@pytest.mark.parametrize(("status", "body"), START_ECHOES)
def test_rule_23_a_start_reply_that_echoes_the_credential_shows_none_of_it(
    start, landlord, status, body
):
    landlord.answer(reply(status, body))
    answer = start()
    assert answer.answer is Start.COULDNT_CHECK
    _shows_none(repr(answer), answer.reason)


@pytest.mark.parametrize(("status", "body"), REMOVE_ECHOES)
def test_rule_23_a_remove_reply_that_echoes_the_credential_shows_none_of_it(
    remove, landlord, status, body
):
    landlord.answer(reply(status, body))
    answer = remove()
    assert answer.answer is Remove.COULDNT_CHECK
    _shows_none(repr(answer), answer.reason)


def test_rule_23_a_credential_source_whose_reason_holds_it_shows_none_of_it(
    start, remove, placed, landlord
):
    placed.answer = CredentialAnswer(Read.COULDNT_CHECK, reason=f"bad file: {CREDENTIAL}")
    for answer in (start(), remove()):
        assert answer.answer in (Start.COULDNT_CHECK, Remove.COULDNT_CHECK)
        _shows_none(repr(answer), answer.reason)
    assert landlord.sent == []


def test_rule_23_a_credential_source_that_raises_with_it_shows_none_of_it(start, remove, placed):
    placed.raises = OSError(f"could not open {CREDENTIAL}")
    _shows_none(start().reason, remove().reason)


def test_rule_23_a_sender_that_raises_with_it_shows_none_of_it(start, remove, landlord):
    landlord.raises = ConnectionError(f"reset while sending Bearer {CREDENTIAL}")
    for answer in (start(), remove()):
        _shows_none(repr(answer), answer.reason)


@pytest.mark.parametrize("mark", ["", '"', "\\"])
def test_rule_23_a_work_holding_the_credential_is_never_sent(start, landlord, placed, mark):
    credential = CREDENTIAL
    placed.answer = CredentialAnswer(Read.THE_VALUE, SecretValue(credential))
    landlord.credential = credential
    answer = start(work=f"work {credential}{mark}tail")
    assert answer.answer is Start.COULDNT_CHECK
    assert "holds the landlord credential" in answer.reason
    assert credential not in answer.reason
    _shows_none(repr(answer), answer.reason)
    assert landlord.sent == []


def test_rule_23_the_calls_replies_never_hold_a_couldnt_check_reason():
    said = f"the landlord said {CREDENTIAL}"
    text = start_reply(ASKED, StartAnswer(Start.COULDNT_CHECK, reason=said))
    _shows_none(text)
    assert read_start_reply(text, ASKED, NOW).reason == COULDNT_START
    text = remove_reply(LAUNCH, RemoveAnswer(Remove.COULDNT_CHECK, reason=said))
    _shows_none(text)
    assert read_remove_reply(text, LAUNCH).reason == COULDNT_REMOVE


START_ECHOED = malformed_start(CREDENTIAL)
REMOVE_ECHOED = malformed_remove(CREDENTIAL)


@pytest.mark.parametrize("text", START_ECHOED.values(), ids=START_ECHOED.keys())
def test_rule_23_no_start_reply_text_reaches_the_reason_its_read_gives(text):
    answer = read_start_reply(text, ASKED, NOW)
    assert answer.answer is Start.COULDNT_CHECK
    _shows_none(repr(answer), answer.reason)


@pytest.mark.parametrize("text", REMOVE_ECHOED.values(), ids=REMOVE_ECHOED.keys())
def test_rule_23_no_remove_reply_text_reaches_the_reason_its_read_gives(text):
    answer = read_remove_reply(text, LAUNCH)
    assert answer.answer is Remove.COULDNT_CHECK
    _shows_none(repr(answer), answer.reason)


def test_rule_23_a_work_holding_a_credential_of_its_shape_is_never_sent(start, landlord, placed):
    credential = "sds" + "l_" + "A" * 43
    placed.answer = CredentialAnswer(Read.THE_VALUE, SecretValue(credential))
    landlord.credential = credential
    work = f"work-{credential}-tail"
    answer = start(work=work)
    assert answer.answer is Start.COULDNT_CHECK
    for text in (repr(answer), answer.reason):
        assert work not in text
        assert credential not in text
    assert landlord.sent == []
