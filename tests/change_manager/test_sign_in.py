"""A sign-in's start and finish, at a made-up login service: the browser's address, the one-use
code's exchange, and the ID token's check. The reply shapes are rule 30's tests; what no answer
holds is rule 23's."""

import base64
import hashlib
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import jwt
import pytest

from sds.change_manager.pending_sign_ins import OLDEST_SECONDS, PendingSignIns
from sds.change_manager.settings import read_change_managers_settings
from sds.change_manager.sign_in import (
    FinishAnswer,
    FinishRefusal,
    SignIn,
)
from sds.change_manager.sign_in_parts import sign_in_parts
from sds.identity_and_secrets.login_tokens import Refusal, SignedIn, SignInRefusal
from sds.identity_and_secrets.outbound import Outbound
from sds.identity_and_secrets.values import SecretValue
from tests.change_manager.conftest import (
    AUTHORIZATION_ADDRESS,
    CHANGE_MANAGER_ADDRESS_VALUE,
    TOKEN_ADDRESS,
    nonce_of,
    query_of,
)
from tests.identity_and_secrets.conftest import AUDIENCE

CODE = "made-up-code-1"
# Values of the wrong type, for the answers' own checks.
NOT_AN_ANSWER: Any = "started"
TEXT: Any = "made-up-text"
HALF: Any = 1.5


def state_of(answer):
    """The state a start gives the login service, which its callback gives back."""
    return query_of(answer)["state"][0]


def s256(verifier):
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


@pytest.fixture
def started(sign_in, made_up_login_service, login_service):
    """A started sign-in whose login service gives back a good ID token for its nonce."""
    answer = sign_in.start()
    token = login_service.token(login_service.claims(nonce=nonce_of(answer)))
    made_up_login_service.gives_token(token)
    return answer, token


# The start.


def test_the_start_gives_the_login_services_address_with_each_parameter_once(sign_in, pending):
    answer = sign_in.start()
    parts = urlsplit(answer.address)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == AUTHORIZATION_ADDRESS
    pairs = parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True)
    names = [name for name, _value in pairs]
    assert sorted(names) == sorted(set(names))
    given = dict(pairs)
    waiting = pending.opened(answer.sealed)
    assert given == {
        "response_type": "code",
        "client_id": AUDIENCE,
        "redirect_uri": CHANGE_MANAGER_ADDRESS_VALUE,
        "scope": "openid",
        "state": waiting.state,
        "nonce": waiting.nonce,
        "code_challenge": s256(waiting.verifier),
        "code_challenge_method": "S256",
    }


def test_the_start_sends_nothing(sign_in, made_up_login_service):
    sign_in.start()
    assert made_up_login_service.sent == []


def test_each_start_is_its_own_sign_in(sign_in):
    first, second = sign_in.start(), sign_in.start()
    assert state_of(first) != state_of(second)
    assert first.sealed != second.sealed
    assert nonce_of(first) != nonce_of(second)
    assert query_of(first)["code_challenge"] != query_of(second)["code_challenge"]


# The finish.


def test_a_good_callback_is_signed_in_with_the_token_and_its_expiry(sign_in, started):
    answer, token = started
    finished = sign_in.finish(state_of(answer), answer.sealed, CODE)
    assert finished.answer is SignedIn.SIGNED_IN
    assert finished.token == token
    assert type(finished.token) is SecretValue
    assert (
        finished.expires_at
        == jwt.decode(token.reveal(), options={"verify_signature": False})["exp"]
    )


def test_the_exchange_is_one_post_of_the_form_to_the_token_address(
    sign_in, started, made_up_login_service, pending
):
    answer, _token = started
    challenge = query_of(answer)["code_challenge"][0]
    sign_in.finish(state_of(answer), answer.sealed, CODE)
    [(method, url, headers, body)] = made_up_login_service.posts()
    assert (method, url) == ("POST", TOKEN_ADDRESS)
    assert headers["Content-Type"] == "application/x-www-form-urlencoded"
    assert headers["Accept"] == "application/json"
    assert headers["User-Agent"].strip()
    assert "Authorization" not in headers
    assert set(headers) == {"Content-Type", "Accept", "User-Agent"}
    form = parse_qsl(body.decode("ascii"), keep_blank_values=True, strict_parsing=True)
    given = dict(form)
    assert len(form) == len(given)
    verifier = given.pop("code_verifier")
    assert s256(verifier) == challenge
    assert given == {
        "grant_type": "authorization_code",
        "code": CODE,
        "redirect_uri": CHANGE_MANAGER_ADDRESS_VALUE,
        "client_id": AUDIENCE,
    }


def test_the_exchange_is_permitted_only_to_the_token_address(
    settings_file, made_up_login_service, pending
):
    seen = []

    class Watched(Outbound):
        def send(self, method, host, path, **kwargs):
            seen.append(kwargs["permit"])
            return super().send(method, host, path, **kwargs)

    parts = sign_in_parts(
        read_change_managers_settings(settings_file()),
        Watched(made_up_login_service, sleep=lambda _seconds: None),
    )
    answer = SignIn(parts, pending).start()
    SignIn(parts, pending).finish(state_of(answer), answer.sealed, CODE)
    post_permit = seen[-1]
    host, path = urlsplit(TOKEN_ADDRESS).netloc, urlsplit(TOKEN_ADDRESS).path
    assert post_permit("POST", host, path) is True
    assert post_permit("GET", host, path) is False
    assert post_permit("POST", "other.example.test", path) is False
    assert post_permit("POST", host, path + "x") is False


def refused_unsent(finished, refusal, made_up_login_service):
    assert finished.answer is SignedIn.REFUSED
    assert finished.refusal is refusal
    assert made_up_login_service.posts() == []


def test_a_state_that_isnt_the_sealed_sign_ins_is_refused(sign_in, started, made_up_login_service):
    answer, _token = started
    for state in (state_of(answer) + "x", state_of(sign_in.start())):
        finished = sign_in.finish(state, answer.sealed, CODE)
        refused_unsent(finished, FinishRefusal.STATES_DIFFER, made_up_login_service)


def test_a_sign_in_this_process_didnt_seal_is_refused(
    sign_in, started, clock, made_up_login_service
):
    answer, _token = started
    waiting = PendingSignIns(clock)
    forged = waiting.begin()
    for state, sealed in ((forged.state, waiting.seal(forged)), (state_of(answer), "made-up")):
        finished = sign_in.finish(state, sealed, CODE)
        refused_unsent(finished, FinishRefusal.NOT_WAITING, made_up_login_service)


def test_a_sign_in_past_its_age_is_refused(sign_in, started, clock, made_up_login_service):
    answer, _token = started
    clock.now += OLDEST_SECONDS + 1
    finished = sign_in.finish(state_of(answer), answer.sealed, CODE)
    refused_unsent(finished, FinishRefusal.NOT_WAITING, made_up_login_service)


def test_a_callback_with_no_code_is_refused(sign_in, started, made_up_login_service):
    # A callback that gives the login service's `error` gives no code.
    answer, _token = started
    finished = sign_in.finish(state_of(answer), answer.sealed, None)
    refused_unsent(finished, FinishRefusal.NO_CODE, made_up_login_service)


@pytest.mark.parametrize(
    ("query", "cookie"),
    [(None, "same"), ("same", None), ("", ""), (" ", " "), (7, 7), (b"same", b"same")],
)
def test_a_state_that_isnt_text_is_refused_before_any_comparison(
    sign_in, started, made_up_login_service, query, cookie
):
    answer, _token = started
    finished = sign_in.finish(
        state_of(answer) if query == "same" else query,
        answer.sealed if cookie == "same" else cookie,
        CODE,
    )
    assert finished.answer is SignedIn.REFUSED
    assert finished.refusal is FinishRefusal.NOT_A_STATE
    assert made_up_login_service.posts() == []


def test_a_state_with_no_utf8_form_is_refused(sign_in, started, made_up_login_service):
    answer, _token = started
    given = [(state_of(answer) + "\ud800", answer.sealed), (state_of(answer), "\ud800")]
    for state, sealed in given:
        finished = sign_in.finish(state, sealed, CODE)
        assert finished.refusal is FinishRefusal.NOT_A_STATE
    assert made_up_login_service.posts() == []


@pytest.mark.parametrize("code", ["", " ", 7, b"code", ["code"], "a\ud800"])
def test_a_code_that_isnt_text_is_refused(sign_in, started, made_up_login_service, code):
    answer, _token = started
    finished = sign_in.finish(state_of(answer), answer.sealed, code)
    refused_unsent(finished, FinishRefusal.NOT_A_CODE, made_up_login_service)


def test_a_token_without_this_sign_ins_nonce_is_refused_through_the_check(
    sign_in, made_up_login_service, login_service
):
    answer = sign_in.start()
    other = sign_in.start()
    made_up_login_service.gives_token(
        login_service.token(login_service.claims(nonce=nonce_of(other)))
    )
    finished = sign_in.finish(state_of(answer), answer.sealed, CODE)
    assert finished.answer is SignedIn.REFUSED
    assert finished.refusal is SignInRefusal.NOT_THIS_SIGN_IN


def test_a_token_the_check_refuses_gives_its_refusal(sign_in, made_up_login_service, login_service):
    answer = sign_in.start()
    claims = login_service.claims(nonce=nonce_of(answer), aud="made-up-other-audience")
    made_up_login_service.gives_token(login_service.token(claims))
    finished = sign_in.finish(state_of(answer), answer.sealed, CODE)
    assert finished.refusal is Refusal.NOT_FOR_THIS_AUDIENCE
    assert finished.reason == Refusal.NOT_FOR_THIS_AUDIENCE.value


def test_an_access_or_refresh_token_in_the_reply_is_dropped(
    sign_in, made_up_login_service, login_service
):
    answer = sign_in.start()
    token = login_service.token(login_service.claims(nonce=nonce_of(answer)))
    access, refresh = "made-up-access-marker", "made-up-refresh-marker"
    made_up_login_service.gives_token(token, access_token=access, refresh_token=refresh)
    finished = sign_in.finish(state_of(answer), answer.sealed, CODE)
    assert finished.answer is SignedIn.SIGNED_IN
    shown = repr(finished) + str(finished) + finished.reason + finished.token.reveal()
    shown += repr(vars(finished))
    assert access not in shown
    assert refresh not in shown


@pytest.mark.parametrize(
    "made",
    [
        lambda token: FinishAnswer(SignedIn.SIGNED_IN, token=token),
        lambda token: FinishAnswer(SignedIn.SIGNED_IN, expires_at=1),
        lambda token: FinishAnswer(SignedIn.SIGNED_IN, token=TEXT, expires_at=1),
        lambda token: FinishAnswer(SignedIn.SIGNED_IN, token=token, expires_at=HALF),
        lambda token: FinishAnswer(SignedIn.SIGNED_IN, token=token, expires_at=True),
        lambda token: FinishAnswer(SignedIn.SIGNED_IN, token=token, expires_at=1, reason="r"),
        lambda token: FinishAnswer(SignedIn.SIGNED_IN, token=token, expires_at=1, reason=" "),
        lambda token: FinishAnswer(SignedIn.REFUSED),
        lambda token: FinishAnswer(SignedIn.REFUSED, refusal=TEXT),
        lambda token: FinishAnswer(SignedIn.REFUSED, refusal=FinishRefusal.NO_CODE, reason="r"),
        lambda token: FinishAnswer(
            SignedIn.REFUSED, refusal=FinishRefusal.NO_CODE, token=token, expires_at=1
        ),
        lambda token: FinishAnswer(SignedIn.COULDNT_CHECK),
        lambda token: FinishAnswer(SignedIn.COULDNT_CHECK, reason=" "),
        lambda token: FinishAnswer(
            SignedIn.COULDNT_CHECK, reason="r", refusal=FinishRefusal.NO_CODE
        ),
        lambda token: FinishAnswer(NOT_AN_ANSWER, token=token, expires_at=1),
    ],
)
def test_a_finish_answer_holds_only_what_its_answer_gives(made):
    with pytest.raises(ValueError):
        made(SecretValue("made-up-token-value"))


def test_a_finish_answer_isnt_true_or_false():
    with pytest.raises(TypeError):
        bool(FinishAnswer(SignedIn.COULDNT_CHECK, reason="a reason"))
