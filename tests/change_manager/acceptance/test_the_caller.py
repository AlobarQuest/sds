"""The caller's acceptance: one `POST` to the instance's answers path, with both secrets in their
headers and exactly an acceptance's fields, sent once; each `ValueError` raised before anything is
sent; and each reply shape given as an answer's is. The keys of each body the caller sends are the
wire's, read from what the made-up instance received (e1b's departure, settled)."""

import json

import pytest

from sds.change_manager.caller import Acceptance, Choice
from sds.instance.web import wire
from sds.intake.answers import Refusal, Taken
from tests.change_manager.conftest import INSTANCE_URL, WORK, read_work

STORED = {wire.TAKEN: Taken.STORED.value}


@pytest.fixture
def work(caller, instance, token, read_body):
    instance.replies(200, read_body)
    read = read_work(caller, token).given
    instance.sent.clear()
    instance.replies(200, STORED)
    return read


def sent_body(instance):
    [(_method, _url, _headers, body)] = instance.sent
    return json.loads(body)


def test_the_acceptance_goes_to_the_answers_path_with_both_secrets(
    caller, instance, token, credential_text, work
):
    caller.accept(token, work, 1, Acceptance.ACCEPT)
    [(method, url, headers, _body)] = instance.sent
    assert (method, url) == ("POST", f"{INSTANCE_URL}{wire.ANSWERS}")
    assert headers["Authorization"] == f"Bearer {token.reveal()}"
    assert headers[wire.CREDENTIAL_HEADER] == credential_text
    assert headers["Content-Type"] == "application/json"


def test_the_acceptances_body_holds_exactly_the_wires_acceptance_fields(
    caller, instance, token, work
):
    caller.accept(token, work, 1, Acceptance.ACCEPT)
    assert set(sent_body(instance)) == wire.ACCEPTANCE_FIELDS


def test_the_answers_body_holds_exactly_the_wires_answer_fields(caller, instance, token, work):
    caller.answer(token, work.versions[0], Choice.APPROVE)
    assert set(sent_body(instance)) == wire.ANSWER_FIELDS


@pytest.mark.parametrize(
    ("acceptance", "reason"),
    [
        (Acceptance.ACCEPT, None),
        (Acceptance.NOT_ACCEPT, None),
        (Acceptance.NOT_ACCEPT, "Not what we asked for, é."),
    ],
)
def test_the_body_names_the_work_the_round_the_answer_and_the_reason(
    caller, instance, token, work, acceptance, reason
):
    assert caller.accept(token, work, 3, acceptance, reason).taken is Taken.STORED
    assert sent_body(instance) == {
        wire.WORK: WORK,
        wire.ROUND: 3,
        wire.ANSWER: acceptance.value,
        wire.REASON: reason,
    }


def test_the_acceptances_are_the_wires():
    assert {one.value for one in Acceptance} == {wire.ACCEPT, wire.NOT_ACCEPT}


NOT_SENT = {
    "a work that isn't the read's": (lambda work: {"work": work.work}, "work"),
    "a round that's true": (lambda work: {"round": True}, "round"),
    "a round as text": (lambda work: {"round": "1"}, "round"),
    "round 0": (lambda work: {"round": 0}, "round"),
    "a round below 0": (lambda work: {"round": -1}, "round"),
    "an acceptance that isn't one": (lambda work: {"acceptance": wire.ACCEPT}, "acceptance"),
    "a reason that isn't text": (
        lambda work: {"acceptance": Acceptance.NOT_ACCEPT, "reason": 7},
        "reason",
    ),
    "a reason with accept": (lambda work: {"reason": "it's right"}, "reason"),
}


@pytest.mark.parametrize(("change", "match"), NOT_SENT.values(), ids=NOT_SENT.keys())
def test_a_call_not_of_its_types_raises_before_anything_is_sent(
    caller, instance, token, work, change, match
):
    given = {"work": work, "round": 1, "acceptance": Acceptance.ACCEPT, "reason": None}
    given |= change(work)
    with pytest.raises(ValueError, match=match):
        caller.accept(token, **given)
    assert instance.sent == []


def test_a_token_that_isnt_a_secrets_value_raises_before_anything_is_sent(
    caller, instance, token, work
):
    with pytest.raises(ValueError, match="token"):
        caller.accept(token.reveal(), work, 1, Acceptance.ACCEPT)
    assert instance.sent == []


# Each reply, as an answer's.


@pytest.mark.parametrize("refusal", list(Refusal), ids=lambda one: one.name)
def test_a_400_naming_a_refusal_is_refused_naming_it(caller, instance, token, work, refusal):
    instance.replies(400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: refusal.name})
    given = caller.accept(token, work, 1, Acceptance.ACCEPT)
    assert (given.taken, given.refusal) == (Taken.REFUSED, refusal)


REPLIES = {
    "the instance couldn't check": (503, {wire.TAKEN: Taken.COULDNT_CHECK.value}),
    "the credential refused": (403, {"error": {}}),
    "a 400 naming no refusal": (400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: "MADE_UP"}),
    "a 200 that isn't stored": (200, {wire.TAKEN: Taken.REFUSED.value}),
    "a body that isn't JSON": (200, b"not json"),
    "another status": (500, STORED),
}


@pytest.mark.parametrize(("status", "body"), REPLIES.values(), ids=REPLIES.keys())
def test_any_other_reply_couldnt_check(caller, instance, token, work, status, body):
    instance.replies(status, body)
    assert caller.accept(token, work, 1, Acceptance.ACCEPT).taken is Taken.COULDNT_CHECK


def test_an_acceptance_with_no_reply_is_sent_once_and_couldnt_check(caller, instance, token, work):
    instance.raises = OSError("no route")
    given = caller.accept(token, work, 1, Acceptance.ACCEPT)
    assert given.taken is Taken.COULDNT_CHECK
    assert len(instance.sent) == 1


@pytest.mark.parametrize("status", [502, 503, 504])
def test_an_acceptance_that_meets_a_gateway_error_is_sent_once(
    caller, instance, token, work, status
):
    instance.replies(status, {})
    assert caller.accept(token, work, 1, Acceptance.ACCEPT).taken is Taken.COULDNT_CHECK
    assert len(instance.sent) == 1


def test_the_acceptance_is_logged_as_an_answer_is(caller, instance, token, work, capsys, caplog):
    caller.accept(token, work, 1, Acceptance.NOT_ACCEPT, "made-up-reason-<marker>")
    captured = capsys.readouterr()
    logged = "\n".join([captured.out, captured.err, caplog.text])
    assert "change manager call" in logged
    assert wire.ANSWERS in logged
    assert "made-up-reason" not in logged
    assert token.reveal() not in logged
