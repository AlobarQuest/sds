"""Rule 23, the caller's part: neither the person's login token nor Change Manager's credential
goes anywhere but its own header. No URL, body, log line, reason, or value the caller gives out
holds either, whatever the reply.

Both are made when the tests run, so no file holds one.
"""

import json

import pytest

from sds.change_manager.caller import Caller, Choice
from sds.identity_and_secrets.outbound import Outbound
from sds.instance.web import wire
from sds.intake.answers import Refusal, Taken
from tests.change_manager.conftest import INSTANCE, MadeUpInstance

REPLIES = [
    (200, {wire.TAKEN: Taken.STORED.value}),
    (400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: Refusal.A_SECRET.name}),
    (400, {"made": "up"}),
    (403, {"error": {}}),
    (503, {wire.TAKEN: Taken.COULDNT_CHECK.value}),
    (500, b"not json"),
]


def given_out(*answers):
    """Everything the caller gave back, as text."""
    return "\n".join(repr(answer) + str(answer) for answer in answers)


def written(capsys, caplog):
    captured = capsys.readouterr()
    return "\n".join([captured.out, captured.err, caplog.text])


@pytest.mark.parametrize(("status", "body"), REPLIES)
def test_rule_23_neither_secret_is_logged_or_given_out_whatever_the_reply(
    caller, instance, token, credential_text, read_body, capsys, caplog, status, body
):
    instance.replies(200, read_body)
    read = caller.read(token)
    [version] = read.works[0].versions
    instance.replies(status, body)
    answers = (
        read,
        caller.read(token),
        caller.answer(token, version, Choice.REFUSE, "a reason"),
    )
    logged = written(capsys, caplog)
    assert "change manager call" in logged
    assert wire.ANSWERS in logged
    assert str(status) in logged
    assert "a reason" not in logged
    everything = given_out(*answers) + logged + repr(caller)
    assert token.reveal() not in everything
    assert credential_text not in everything


def test_rule_23_the_secrets_go_only_in_their_headers(
    caller, instance, token, credential_text, read_body
):
    instance.replies(200, read_body)
    [version] = caller.read(token).works[0].versions
    instance.replies(200, {wire.TAKEN: Taken.STORED.value})
    caller.answer(token, version, Choice.APPROVE, "a reason")
    for _method, url, headers, body in instance.sent:
        others = {
            name: value
            for name, value in headers.items()
            if name not in {"Authorization", wire.CREDENTIAL_HEADER}
        }
        elsewhere = url + json.dumps(others) + (body or b"").decode()
        assert token.reveal() not in elsewhere
        assert credential_text not in elsewhere


@pytest.mark.parametrize("which", ["token", "credential"])
def test_rule_23_a_reason_holding_a_secret_is_never_sent_and_never_repeated(
    caller, instance, token, credential_text, read_body, capsys, caplog, which
):
    instance.replies(200, read_body)
    [version] = caller.read(token).works[0].versions
    instance.sent.clear()
    secret = token.reveal() if which == "token" else credential_text
    answer = caller.answer(token, version, Choice.REFUSE, f"my secret is {secret}")
    assert answer.taken is Taken.COULDNT_CHECK
    assert instance.sent == []
    assert secret not in given_out(answer) + written(capsys, caplog)


@pytest.mark.parametrize(
    "raised", [OSError("{secret}"), RuntimeError("{secret}"), TimeoutError("{secret}")]
)
def test_rule_23_an_error_holding_a_secret_isnt_repeated(
    credential, token, credential_text, capsys, caplog, raised
):
    raised.args = (str(raised).format(secret=f"{token.reveal()} {credential_text}"),)
    instance = MadeUpInstance(raises=raised)
    caller = Caller(INSTANCE, Outbound(instance, sleep=lambda seconds: None), credential)
    answer = caller.read(token)
    assert answer.taken is Taken.COULDNT_CHECK
    everything = given_out(answer) + written(capsys, caplog)
    assert token.reveal() not in everything
    assert credential_text not in everything


@pytest.mark.parametrize("which", ["token", "credential"])
@pytest.mark.parametrize("where", [wire.WORK, "entries"])
def test_rule_23_a_read_reply_holding_a_secret_couldnt_check_and_gives_none_out(
    caller, instance, token, credential_text, read_body, capsys, caplog, which, where
):
    secret = token.reveal() if which == "token" else credential_text
    work = read_body[wire.WORKS][0]
    if where == wire.WORK:
        work[wire.WORK] = secret
    else:
        work[wire.ENTRIES] = [{"text": f"it says {secret}"}]
    instance.replies(200, read_body)
    answer = caller.read(token)
    assert answer.taken is Taken.COULDNT_CHECK
    assert answer.works == ()
    assert secret not in given_out(answer) + written(capsys, caplog)
