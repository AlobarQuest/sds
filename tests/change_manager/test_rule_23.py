"""Rule 23, the caller's part: neither the person's login token nor Change Manager's credential
goes anywhere but its own header. No URL, body, log line, reason, or value the caller gives out
holds either, whatever the reply. The sign-in's part follows, and the application's answer to a
server error is at the end: nothing a request or its exception said reaches the reply or a log.

Both are made when the tests run, so no file holds one.
"""

import dataclasses
import json
import logging
import secrets
import time
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sds.change_manager.application import change_manager_application
from sds.change_manager.caller import Caller, Choice
from sds.change_manager.credential_check import ANSWER_FIELD, credential_check_route
from sds.change_manager.sign_in_parts import CREDENTIAL_CHECK_PATH
from sds.change_manager.sign_in_routes import SESSION_COOKIE, STATE_COOKIE
from sds.identity_and_secrets.values import SecretValue, fingerprint_of
from sds.instance.web import wire
from sds.instance.web.request_ids import HEADER
from sds.intake.answers import Refusal, Taken
from sds.record.secret_samples import SECRET_SAMPLES
from tests.change_manager.conftest import (
    BUILD,
    CALLBACK_PATH,
    CHANGE_MANAGER_BASE,
    INSTANCE,
    WORK,
    AnswersAfterReading,
    Failing,
    MadeUpInstance,
    WrongShape,
    client_of,
    failing_change_manager,
    nonce_of,
    read_work,
    to_the_instance,
)
from tests.change_manager.test_sign_in import state_of
from tests.identity_and_secrets.placed_file.conftest import source_of

SECRET_KINDS = [kind for kind, _sample in SECRET_SAMPLES]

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
    read = read_work(caller, token)
    [version] = read.given.versions
    instance.replies(status, body)
    answers = (
        read,
        read_work(caller, token),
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
    [version] = read_work(caller, token).given.versions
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
    [version] = read_work(caller, token).given.versions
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
    caller = Caller(INSTANCE, to_the_instance(instance), source_of(credential))
    answer = read_work(caller, token)
    assert answer.taken is Taken.COULDNT_CHECK
    everything = given_out(answer) + written(capsys, caplog)
    assert token.reveal() not in everything
    assert credential_text not in everything


@pytest.mark.parametrize("which", ["token", "credential"])
@pytest.mark.parametrize("where", [wire.WORK, "entries"])
def test_rule_23_a_read_reply_holding_a_secret_couldnt_check_and_gives_none_out(
    caller, instance, token, credential_text, work_body, capsys, caplog, which, where
):
    secret = token.reveal() if which == "token" else credential_text
    work = work_body[wire.WORK]
    if where == wire.WORK:
        work[wire.WORK] = secret
    else:
        work[wire.ENTRIES] = [{"text": f"it says {secret}"}]
    instance.replies(200, work_body)
    answer = read_work(caller, token)
    assert answer.taken is Taken.COULDNT_CHECK
    assert answer.given is None
    assert secret not in given_out(answer) + written(capsys, caplog)


# The sign-in's part: no answer, reason, error, `repr`, or log line holds the code, the verifier,
# the state, the nonce, the ID token, or any of the login service's reply. The start's answer holds
# the state and nonce only in its address and state, which no `repr` or reason shows. Every marker
# is made when the test runs.


def sign_in_markers():
    return {name: f"made-up-{name}-{secrets.token_hex(16)}" for name in SIGN_IN_MARKERS}


SIGN_IN_MARKERS = ("code", "access", "refresh", "description", "extra")


def shown(*answers):
    """Everything a sign-in gave back, as text, its token's value and expiry left out."""
    return "\n".join(repr(answer) + str(answer) + answer.reason for answer in answers)


def sign_in_replies(markers, token):
    """Every kind of reply the token address can give, each holding markers of its own."""
    return [
        (
            200,
            {
                "id_token": token.reveal(),
                "access_token": markers["access"],
                "refresh_token": markers["refresh"],
                "made_up": markers["extra"],
            },
        ),
        (200, {"id_token": f"{markers['extra']}.not.a.token", "access_token": markers["access"]}),
        (200, {"id_token": f" {markers['extra']}", "refresh_token": markers["refresh"]}),
        (200, {"access_token": markers["access"], "refresh_token": markers["refresh"]}),
        (400, {"error": "invalid_grant", "error_description": markers["description"]}),
        (400, {"error": markers["extra"], "error_description": markers["description"]}),
        (500, markers["description"].encode()),
        (200, f'{{"id_token": "{markers["extra"]}"'.encode()),
    ]


@pytest.mark.parametrize("which", range(8))
def test_rule_23_no_finish_answer_holds_a_sign_ins_values_or_the_reply(
    sign_in, made_up_login_service, login_service, pending, capsys, caplog, which
):
    markers = sign_in_markers()
    started = sign_in.start()
    nonce = parse_qs(urlsplit(started.address).query)["nonce"][0]
    token = login_service.token(login_service.claims(nonce=nonce))
    made_up_login_service.gives(*sign_in_replies(markers, token)[which])
    finished = sign_in.finish(state_of(started), started.sealed, markers["code"])
    [(_method, _url, _headers, body)] = made_up_login_service.posts()
    verifier = parse_qs(body.decode())["code_verifier"][0]
    everything = shown(finished) + repr(sign_in) + repr(pending) + written(capsys, caplog)
    held = [state_of(started), started.sealed, nonce, verifier, token.reveal(), *markers.values()]
    assert [value for value in held if value in everything] == []


@pytest.mark.parametrize(
    "callback",
    [
        lambda state, sealed, code: (state, sealed + "x", code),
        lambda state, sealed, code: (state, None, code),
        lambda state, sealed, code: (state, sealed, None),
        lambda state, sealed, code: (state + "x", sealed, code),
        lambda state, sealed, code: (state, sealed, " "),
    ],
)
def test_rule_23_no_refusal_before_the_exchange_holds_a_state_or_code(
    sign_in, made_up_login_service, capsys, caplog, callback
):
    code = f"made-up-code-{secrets.token_hex(16)}"
    started = sign_in.start()
    nonce = parse_qs(urlsplit(started.address).query)["nonce"][0]
    finished = sign_in.finish(*callback(state_of(started), started.sealed, code))
    assert made_up_login_service.posts() == []
    everything = shown(finished) + written(capsys, caplog)
    held = [state_of(started), started.sealed, nonce, code]
    assert [value for value in held if value in everything] == []


def test_rule_23_the_start_shows_its_state_and_nonce_only_in_its_address(
    sign_in, pending, capsys, caplog
):
    started = sign_in.start()
    query = parse_qs(urlsplit(started.address).query)
    state, nonce = query["state"][0], query["nonce"][0]
    verifier = pending.opened(started.sealed).verifier
    shown = repr(started) + str(started) + repr(sign_in) + repr(pending)
    everything = shown + written(capsys, caplog)
    held = [state, nonce, verifier]
    assert [value for value in (*held, started.sealed) if value in everything] == []
    assert verifier not in started.address
    assert [value for value in held if value in started.sealed] == []


def test_rule_23_the_sign_in_logs_nothing(
    sign_in, made_up_login_service, login_service, capsys, caplog
):
    answer = sign_in.start()
    made_up_login_service.gives_token(
        login_service.token(login_service.claims(nonce=nonce_of(answer)))
    )
    sign_in.finish(state_of(answer), answer.sealed, "made-up-code-1")
    sign_in.finish(state_of(answer) + "x", answer.sealed, "made-up-code-1")
    made_up_login_service.gives(400, {"error": "invalid_grant"})
    other = sign_in.start()
    sign_in.finish(state_of(other), other.sealed, "made-up-code-1")
    captured = capsys.readouterr()
    assert (captured.out, captured.err, caplog.records) == ("", "", [])


# The application's answer to a server error.


@pytest.mark.parametrize("sample", [sample for _kind, sample in SECRET_SAMPLES], ids=SECRET_KINDS)
def test_rule_23_a_server_errors_answer_holds_nothing_the_request_or_exception_said(
    capsys, caplog, sample
):
    caplog.set_level(logging.DEBUG)
    # The test client's own request line names the URL it sent; it's the caller's log, not the
    # application's, so it's left out.
    caplog.set_level(logging.WARNING, logger="httpx")
    client = TestClient(failing_change_manager(f"postgresql://someone:{sample}@db.example.test/x"))
    response = client.get(
        "/boom",
        params={"q": sample},
        headers={"Authorization": f"Bearer {sample}", "Cookie": f"session={sample}"},
    )
    assert response.status_code == 500
    logged = written(capsys, caplog)
    everything = "\n".join([response.text, str(response.headers), logged])
    assert sample not in everything
    assert "someone" not in everything
    assert "Traceback" not in everything
    # The positive control: the line was captured, so the absences above mean something.
    [line] = [line for line in logged.splitlines() if "server error" in line]
    assert f"error_type={Failing.__name__}" in line
    assert f"request_id={response.headers[HEADER]}" in line


# The sign-in's routes: the code, the state, the login service's `error_description`, and the
# token reach no reply, except the state in the start's own address, where it's put by design, and
# no log line. The start's state cookie is judged with the rest: it holds the state only sealed. The
# routes log nothing of their own, so the positive control is the server error's line, captured for
# a `ValueError` from the exchange.


def reply_text(response, leave_out=()):
    """The reply's body and every header but those named in `leave_out`, as text."""
    headers = [
        f"{name}: {value}"
        for name, value in response.headers.multi_items()
        if name.lower() not in leave_out
    ]
    return "\n".join([response.text, *headers])


def test_rule_23_the_sign_in_routes_put_no_code_state_description_or_token_in_a_reply_or_log(
    change_manager,
    parts,
    pending,
    sessions,
    caller,
    wardens,
    made_up_login_service,
    login_service,
    capsys,
    caplog,
):
    caplog.set_level(logging.INFO)
    # The test client's own request line names the URL it sent, query and all; it's the caller's
    # log, not the application's, so it's left out.
    caplog.set_level(logging.WARNING, logger="httpx")
    code = f"made-up-code-{secrets.token_hex(16)}"
    description = f"made-up-description-{secrets.token_hex(16)}"
    replies = []

    def started():
        response = change_manager.get("/sign-in")
        query = parse_qs(urlsplit(response.headers["location"]).query)
        replies.append(reply_text(response, leave_out={"location"}))
        return query["state"][0], query["nonce"][0], response.cookies[STATE_COOKIE]

    def called_back(client, state, cookie, **params):
        client.cookies.clear()
        response = client.get(
            CALLBACK_PATH,
            params={"state": state, "code": code, **params},
            headers={"Cookie": f"{STATE_COOKIE}={cookie}"},
        )
        replies.append(reply_text(response))
        return response

    state, nonce, cookie = started()
    token = login_service.token(login_service.claims(nonce=nonce))
    made_up_login_service.gives_token(token)
    signed_in = called_back(change_manager, state, cookie)
    assert signed_in.status_code == 303
    states = [state]
    state, _nonce, cookie = started()
    states.append(state)
    made_up_login_service.gives(400, {"error": "invalid_grant", "error_description": description})
    assert called_back(change_manager, state, cookie).status_code == 403
    state, _nonce, cookie = started()
    states.append(state)
    given_error = called_back(
        change_manager, state, cookie, error="access_denied", error_description=description
    )
    assert given_error.status_code == 403
    wrong_shape = client_of(
        change_manager_application(
            BUILD,
            sign_in_parts=dataclasses.replace(parts, outbound=WrongShape()),
            pending=pending,
            sessions=sessions,
            caller=caller,
            wardens=wardens,
        )
    )
    state, _nonce, cookie = started()
    states.append(state)
    assert called_back(wrong_shape, state, cookie).status_code == 500
    logged = written(capsys, caplog)
    # The positive control: the server error's line was captured.
    [line] = [line for line in logged.splitlines() if "server error" in line]
    assert "error_type=ValueError" in line
    everything = "\n".join([*replies, logged])
    held = [code, description, token.reveal(), *states]
    assert [value for value in held if value in everything] == []


# The pages and the answer route: the person's token, the session's id, and Change Manager's
# credential reach no page, header, or log line, whatever the instance answers. The posted reason
# reaches no header or log line: only a page's body gives it back to the person who typed it. The
# routes log nothing of their own; the caller's line for an answer is the positive control, so the
# absences mean something.


@pytest.mark.parametrize(
    "answer_reply",
    [
        (200, {wire.TAKEN: Taken.STORED.value}),
        (400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: Refusal.A_SECRET.name}),
        (503, {wire.TAKEN: Taken.COULDNT_CHECK.value}),
        (400, {wire.TAKEN: Taken.REFUSED.value, wire.REFUSAL: Refusal.LOGIN_REFUSED.name}),
    ],
)
def test_rule_23_no_page_or_log_holds_the_token_session_id_or_credential_nor_a_log_the_reason(
    parts,
    wardens,
    pending,
    sessions,
    token,
    credential,
    credential_text,
    read_body,
    capsys,
    caplog,
    answer_reply,
):
    caplog.set_level(logging.INFO)
    # The test client's own request line names the URL it sent; it's the caller's log, not the
    # application's, so it's left out.
    caplog.set_level(logging.WARNING, logger="httpx")
    instance = AnswersAfterReading()
    instance.replies(200, read_body)
    instance.answers(*answer_reply)
    caller = Caller(INSTANCE, to_the_instance(instance), source_of(credential))
    change_manager = client_of(
        change_manager_application(
            BUILD,
            sign_in_parts=parts,
            pending=pending,
            sessions=sessions,
            caller=caller,
            wardens=wardens,
        )
    )
    reason = f"made-up-reason-{secrets.token_hex(16)}"
    fingerprint = read_body[wire.WORKS][0][wire.VERSIONS][0][wire.FINGERPRINT]
    session_id = sessions.begin(token, int(time.time()) + 600)
    cookie = {"Cookie": f"{SESSION_COOKIE}={session_id}"}
    replies = [
        change_manager.get("/", headers=cookie),
        change_manager.get(f"/works/{WORK}", headers=cookie),
        change_manager.post(
            f"/works/{WORK}/versions/1/answer",
            content=urlencode(
                {"fingerprint": fingerprint, "choice": "refuse", "reason": reason}
            ).encode(),
            headers={
                **cookie,
                "Origin": CHANGE_MANAGER_BASE,
                "Content-Type": "application/x-www-form-urlencoded",
            },
        ),
    ]
    logged = written(capsys, caplog)
    # The positive control: the caller's line for the answer was captured.
    assert [line for line in logged.splitlines() if f"path={wire.ANSWERS}" in line] != []
    everything = "\n".join([*(reply_text(reply) for reply in replies), logged])
    held = [token.reveal(), credential_text, session_id]
    assert [value for value in held if value in everything] == []
    assert reason not in logged + "".join(str(reply.headers) for reply in replies)


def test_rule_23_a_read_reply_holding_the_credential_read_for_that_call_couldnt_check(
    caller, instance, placed, token, read_body
):
    rotated = SecretValue(f"made-up-rotated-{secrets.token_hex(16)}")
    placed.holds(rotated)
    read_body[wire.WORKS][0][wire.ENTRIES] = [{"text": f"it says {rotated.reveal()}"}]
    instance.replies(200, read_body)
    answer = read_work(caller, token)
    assert answer.taken is Taken.COULDNT_CHECK
    assert answer.given is None
    assert rotated.reveal() not in given_out(answer)


def test_rule_23_no_attribute_of_the_caller_holds_the_credential(
    caller, instance, placed, token, read_body, credential_text
):
    instance.replies(200, read_body)
    assert read_work(caller, token).taken is Taken.STORED
    held = {name: value for name, value in vars(caller).items()}
    assert held["_credential"] is placed
    for name, value in held.items():
        if name == "_outbound":
            continue
        assert credential_text not in repr(value), name
        assert not isinstance(value, SecretValue), name


@pytest.mark.parametrize(
    ("status", "body"), [*REPLIES, (400, "{credential}"), (403, "{credential}")]
)
def test_rule_23_the_credential_checks_answer_holds_no_secret(
    caller, instance, credential_text, capsys, caplog, status, body
):
    if body == "{credential}":
        body = {"echo": credential_text}
    instance.replies(status, body)
    application = FastAPI()
    application.include_router(credential_check_route(caller))

    response = TestClient(application).get(CREDENTIAL_CHECK_PATH)

    assert response.json().keys() == {ANSWER_FIELD}
    logged = written(capsys, caplog)
    assert "change manager credential check" in logged
    everything = response.text + str(dict(response.headers)) + logged
    assert credential_text not in everything
    assert fingerprint_of(credential_text).sha256 not in everything
