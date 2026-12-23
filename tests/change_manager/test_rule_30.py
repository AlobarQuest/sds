"""Rule 30, the caller's part: the read's reply comes from outside Change Manager, so it's checked
against its closed form, and each version's fingerprint against its content, before it's used.
Anything else couldn't check. The sign-in's part is at the end."""

import copy
import dataclasses
import json

import pytest

from sds.change_manager.settings import read_change_managers_settings
from sds.change_manager.sign_in import SignIn, TokenError
from sds.change_manager.sign_in_parts import sign_in_parts
from sds.identity_and_secrets.login_tokens import Refusal, SignedIn, SignInRefusal
from sds.identity_and_secrets.outbound import Outbound
from sds.instance.web import wire
from sds.intake.answers import Taken
from sds.record.samples import VERSION_2
from tests.change_manager.conftest import WORK, nonce_of
from tests.change_manager.test_sign_in import state_of


def read_with(caller, instance, token, body):
    instance.replies(200, body)
    return caller.read(token)


def couldnt(answer):
    return answer.taken is Taken.COULDNT_CHECK and answer.works == () and answer.unread == ()


def changed(body, *path, to):
    """The body with the value at `path` set to `to`, or removed when `to` is `REMOVED`."""
    body = copy.deepcopy(body)
    *above, last = path
    at = body
    for step in above:
        at = at[step]
    if to is REMOVED:
        del at[last]
    else:
        at[last] = to
    return body


REMOVED = object()
VERSION = (wire.WORKS, 0, wire.VERSIONS, 0)

# Every key of the reply's closed form, by where it sits.
KEYS = [
    (wire.WORKS,),
    (wire.UNREAD,),
    (wire.WORKS, 0, wire.WORK),
    (wire.WORKS, 0, wire.MEMBER),
    (wire.WORKS, 0, wire.MEMBER, wire.CLIENT),
    (wire.WORKS, 0, wire.MEMBER, wire.NAME),
    (wire.WORKS, 0, wire.ENTRIES),
    (wire.WORKS, 0, wire.PLACE),
    (wire.WORKS, 0, wire.VERSIONS),
    (*VERSION, wire.NUMBER),
    (*VERSION, wire.CONTENT),
    (*VERSION, wire.FINGERPRINT),
    (*VERSION, wire.MAY_ANSWER),
    (*VERSION, wire.REFUSAL),
]


def test_rule_30_the_reply_as_the_instance_makes_it_is_read(caller, instance, token, read_body):
    answer = read_with(caller, instance, token, read_body)
    assert answer.taken is Taken.STORED
    assert [work.work for work in answer.works] == [WORK]


@pytest.mark.parametrize("path", KEYS)
def test_rule_30_a_missing_key_couldnt_check(caller, instance, token, read_body, path):
    assert couldnt(read_with(caller, instance, token, changed(read_body, *path, to=REMOVED)))


@pytest.mark.parametrize(
    "where", [(), (wire.WORKS, 0), (wire.WORKS, 0, wire.MEMBER), VERSION], ids=str
)
def test_rule_30_an_extra_key_couldnt_check(caller, instance, token, read_body, where):
    body = changed(read_body, *where, "made_up_key", to=1) if where else read_body | {"extra": 1}
    assert couldnt(read_with(caller, instance, token, body))


@pytest.mark.parametrize(
    ("path", "to"),
    [
        ((wire.WORKS,), {}),
        ((wire.UNREAD,), None),
        ((wire.WORKS, 0, wire.WORK), 7),
        ((wire.WORKS, 0, wire.MEMBER), "client-1"),
        ((wire.WORKS, 0, wire.MEMBER, wire.NAME), 7),
        ((wire.WORKS, 0, wire.ENTRIES), {}),
        ((wire.WORKS, 0, wire.ENTRIES), ["a row"]),
        ((wire.WORKS, 0, wire.PLACE), "Decide"),
        ((*VERSION, wire.NUMBER), "1"),
        ((*VERSION, wire.NUMBER), True),
        ((*VERSION, wire.NUMBER), 1.0),
        ((*VERSION, wire.CONTENT), "the content"),
        ((*VERSION, wire.FINGERPRINT), None),
        ((*VERSION, wire.MAY_ANSWER), 1),
        ((*VERSION, wire.REFUSAL), 3),
    ],
)
def test_rule_30_a_key_of_the_wrong_type_couldnt_check(
    caller, instance, token, read_body, path, to
):
    assert couldnt(read_with(caller, instance, token, changed(read_body, *path, to=to)))


@pytest.mark.parametrize(
    "place",
    [
        {wire.STAGE: "Decide", wire.ROUND: 1},
        {
            wire.STAGE: "Decide",
            wire.ROUND: True,
            wire.FINISHED: False,
            wire.STOPPED: False,
            wire.CANCELLED: False,
            wire.CLOSED: False,
            wire.MERGED_BUT_NOT_DEPLOYED: False,
            wire.SETTING_CHANGED_BUT_NOT_DEPLOYED: False,
            wire.RUNS_WHILE_THE_BRANCH_CATCHES_UP: None,
            wire.MAY_ACCEPT: False,
            wire.REFUSAL: None,
        },
    ],
)
def test_rule_30_a_place_not_of_its_form_couldnt_check(caller, instance, token, read_body, place):
    body = changed(read_body, wire.WORKS, 0, wire.PLACE, to=place)
    assert couldnt(read_with(caller, instance, token, body))


@pytest.mark.parametrize("unread", [{wire.WORK: "w"}, {wire.WORK: "w", wire.WHY: 1}, "w"])
def test_rule_30_an_unread_work_not_of_its_form_couldnt_check(
    caller, instance, token, read_body, unread
):
    body = changed(read_body, wire.UNREAD, to=[unread])
    assert couldnt(read_with(caller, instance, token, body))


def test_rule_30_content_without_its_parts_couldnt_check(caller, instance, token, read_body):
    body = changed(read_body, *VERSION, wire.CONTENT, "restatement", to=REMOVED)
    assert couldnt(read_with(caller, instance, token, body))


def test_rule_30_a_fingerprint_not_of_the_content_couldnt_check_naming_the_work_and_version(
    caller, instance, token, read_body
):
    body = changed(read_body, *VERSION, wire.CONTENT, to=VERSION_2.content())
    answer = read_with(caller, instance, token, body)
    assert couldnt(answer)
    assert WORK in answer.reason
    assert "version 1" in answer.reason


def test_rule_30_a_fingerprint_with_another_prefix_couldnt_check(
    caller, instance, token, read_body
):
    sha256 = read_body[wire.WORKS][0][wire.VERSIONS][0][wire.FINGERPRINT].split(":")[1]
    body = changed(read_body, *VERSION, wire.FINGERPRINT, to=f"SHA256:{sha256}")
    assert couldnt(read_with(caller, instance, token, body))


@pytest.mark.parametrize("where", [(wire.WORKS, 0, wire.ENTRIES), (*VERSION, wire.CONTENT, "kind")])
def test_rule_30_a_reply_nested_too_deep_couldnt_check(caller, instance, token, read_body, where):
    deep = b"[" * 900 + b"]" * 900
    marked = changed(read_body, *where, to="DEEP")
    body = json.dumps(marked).encode().replace(b'"DEEP"', deep)
    if where[-1] == wire.ENTRIES:
        body = body.replace(deep, b'[{"deep": ' + deep + b"}]")
    assert couldnt(read_with(caller, instance, token, body))


# The sign-in's part: the login service's reply to the code's exchange is checked before it's used.
# A 200 that's one JSON object with an ID token is read on, and its token checked; a 400 that's one
# JSON object naming one of RFC 6749's errors is refused, naming it; anything else couldn't check.


def finished_with(sign_in, made_up_login_service, reply):
    answer = sign_in.start()
    if isinstance(reply, Exception):
        made_up_login_service.token_reply = reply
    else:
        made_up_login_service.gives(*reply)
    finished = sign_in.finish(state_of(answer), answer.sealed, "made-up-code-1")
    assert made_up_login_service.asked_only_its_own_addresses()
    return finished


def test_rule_30_a_200_with_one_object_holding_an_id_token_is_read_and_checked(
    sign_in, made_up_login_service, login_service
):
    answer = sign_in.start()
    token = login_service.token(login_service.claims(nonce=nonce_of(answer)))
    made_up_login_service.gives_token(token)
    finished = sign_in.finish(state_of(answer), answer.sealed, "made-up-code-1")
    assert finished.answer is SignedIn.SIGNED_IN
    assert finished.token == token


@pytest.mark.parametrize("error", list(TokenError), ids=lambda error: error.value)
def test_rule_30_a_400_naming_one_of_the_closed_errors_is_refused_naming_it(
    sign_in, made_up_login_service, error
):
    body = {"error": error.value, "error_description": "made-up description text"}
    finished = finished_with(sign_in, made_up_login_service, (400, body))
    assert finished.answer is SignedIn.REFUSED
    assert finished.refusal is error
    assert error.value in finished.reason
    assert "made-up description text" not in repr(finished) + finished.reason


@pytest.mark.parametrize(
    "reply",
    [
        (200, {}),
        (200, {"id_token": None}),
        (200, {"id_token": 7}),
        (200, {"id_token": ["made-up"]}),
        (200, {"id_token": ""}),
        (200, {"id_token": " made-up-padded"}),
        (200, {"id_token": "made-up-padded "}),
        (200, {"access_token": "made-up-access"}),
        (200, ["made-up"]),
        (200, b"not json"),
        (200, b'{"id_token": "a", "id_token": "b"}'),
        (200, b'{"id_token": NaN}'),
        (200, b""),
        (400, {"error": "made_up_error"}),
        (400, {"error": "Invalid_Grant"}),
        (400, {"error": "invalid_grant "}),
        (400, {"error": ["invalid_grant"]}),
        (400, {"error": None}),
        (400, {}),
        (400, ["invalid_grant"]),
        (400, b"invalid_grant"),
        (400, b'{"error": "invalid_grant", "error": "invalid_grant"}'),
        (401, {"error": "invalid_client"}),
        (403, {"error": "invalid_grant"}),
        (500, {"id_token": "made-up"}),
        (503, b""),
        (201, {"id_token": "made-up"}),
    ],
)
def test_rule_30_any_other_reply_couldnt_check(sign_in, made_up_login_service, reply):
    finished = finished_with(sign_in, made_up_login_service, reply)
    assert finished.answer is SignedIn.COULDNT_CHECK
    assert finished.reason.strip()


@pytest.mark.parametrize("raised", [OSError("made-up"), RuntimeError("made-up")])
def test_rule_30_no_answer_couldnt_check(sign_in, made_up_login_service, raised):
    finished = finished_with(sign_in, made_up_login_service, raised)
    assert finished.answer is SignedIn.COULDNT_CHECK
    assert finished.reason == "the login service couldn't be asked: NoAnswer"


def test_rule_30_a_redirect_couldnt_check_and_isnt_followed(sign_in, made_up_login_service):
    finished = finished_with(sign_in, made_up_login_service, (302, b""))
    assert finished.answer is SignedIn.COULDNT_CHECK
    assert len(made_up_login_service.posts()) == 1


def test_rule_30_a_gateway_error_is_never_sent_again(sign_in, made_up_login_service):
    # The code is used once: a POST is never sent a second time.
    finished = finished_with(sign_in, made_up_login_service, (503, b""))
    assert finished.answer is SignedIn.COULDNT_CHECK
    assert len(made_up_login_service.posts()) == 1


def test_rule_30_an_id_token_that_isnt_a_token_is_refused_by_the_check(
    sign_in, made_up_login_service
):
    finished = finished_with(sign_in, made_up_login_service, (200, {"id_token": "not.a.token"}))
    assert finished.answer is SignedIn.REFUSED
    assert finished.refusal is Refusal.NOT_A_TOKEN


def test_rule_30_a_request_the_guard_refuses_couldnt_check(
    settings_file, made_up_login_service, pending
):
    outbound = Outbound(made_up_login_service, sleep=lambda _seconds: None)
    parts = sign_in_parts(read_change_managers_settings(settings_file()), outbound)
    # A host that isn't a lowercase DNS name: the guard refuses it before anything is sent.
    sign_in = SignIn(dataclasses.replace(parts, token_host="LOGIN.example.test"), pending)
    answer = sign_in.start()
    finished = sign_in.finish(state_of(answer), answer.sealed, "made-up-code-1")
    assert finished.answer is SignedIn.COULDNT_CHECK
    assert finished.reason == "the login service couldn't be asked: Refused"
    assert made_up_login_service.sent == []


def test_rule_30_an_id_token_with_no_nonce_is_refused_by_the_check(
    sign_in, made_up_login_service, login_service
):
    made_up_login_service.gives_token(login_service.token(login_service.claims()))
    answer = sign_in.start()
    finished = sign_in.finish(state_of(answer), answer.sealed, "made-up-code-1")
    assert finished.answer is SignedIn.REFUSED
    assert finished.refusal is SignInRefusal.NOT_THIS_SIGN_IN
