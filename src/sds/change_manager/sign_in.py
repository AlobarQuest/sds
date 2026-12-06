"""A person's sign-in to Change Manager at the login service its settings name: the start, and the
finish that exchanges the one-use code for the person's signed login token (HQ decision D-106;
rules 23 and 30). Its routes, cookie, and session are Change Manager's application's.

Change Manager signs in as a public client of the login service, with PKCE (RFC 7636, S256), and
holds no client secret: it holds nothing but sessions. Its client ID is its `change_manager`
setting, the audience the instance checks. No refresh token is asked for or kept.

The start begins a pending sign-in (`sds.change_manager.pending_sign_ins`) and gives the browser's
address at the login service: its authorization address, with a query asking for a code for
OpenID, naming Change Manager's client ID and own address as written, the sign-in's `state` and
`nonce`, and the S256 challenge of its verifier. At the count limit it couldn't check.

The finish takes the callback's `state`, the browser's `state`, and the code, or none for a callback
that gives an error. It takes the pending sign-in for the callback's `state` first, whatever comes
next, so each callback is used once. A state that's absent, not UTF-8 text, or blank is refused
before any comparison, and so is a code that's given and isn't one. The two states must be equal,
compared in constant time, a sign-in must be waiting, and a code must be given. Then one POST, sent
once through the outbound guard to the token address alone, exchanges the code with the verifier.

The reply is one of three answers (rule 30): a 200 that's one JSON object holding an `id_token`
string is read on; a 400 that's one JSON object whose `error` is one of RFC 6749's `TokenError`s is
refused, naming it; anything else couldn't check, and so does the guard's refusal or `NoAnswer`, or
an ID token that's blank or padded. The ID token is checked by the sign-in token check against the
sign-in's nonce, and only it is kept: an access or refresh token beside it is dropped.

No answer, reason, error, or `repr` holds the code, the verifier, the state, the nonce, the token,
or any of the reply's body, except where an answer gives one as its value: the start's address and
state, and a signed-in finish's token. A reason is a fixed text, with a status or an error's type
at most. Nothing here logs.
"""

import base64
import hashlib
import hmac
from dataclasses import dataclass, field
from enum import Enum
from typing import Final, NoReturn
from urllib.parse import urlencode

from sds.change_manager.json_object import object_from
from sds.change_manager.pending_sign_ins import Pending, PendingSignIns
from sds.change_manager.sign_in_parts import SignInParts
from sds.identity_and_secrets.login_tokens import Refusal, SignedIn, SignInRefusal
from sds.identity_and_secrets.outbound import NoAnswer, Refused, Reply
from sds.identity_and_secrets.values import SecretValue

TIMEOUT_SECONDS: Final = 10.0
HEADERS: Final = {
    "Accept": "application/json",
    "Content-Type": "application/x-www-form-urlencoded",
    "User-Agent": "sds-change-manager-sign-in/1",
}
TOO_MANY: Final = "too many sign-ins are waiting; start again in a few minutes"


class Started(Enum):
    STARTED = "started"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("a start has two answers; compare it with `is`")


@dataclass(frozen=True)
class StartAnswer:
    """Started gives the browser's address and the sign-in's `state`, which no `repr` shows;
    couldn't check gives its reason."""

    answer: Started
    address: str = field(default="", repr=False)
    state: str = field(default="", repr=False)
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Started):
            raise ValueError("a start is started or couldn't check")
        texts = (self.address, self.state, self.reason)
        if not all(type(text) is str for text in texts):
            raise ValueError("a start's address, state, and reason are text")
        started = self.answer is Started.STARTED
        gives = (self.address, self.state)
        if (started and "" in gives) or (not started and gives != ("", "")):
            raise ValueError("only started gives an address and a state, and always both")
        if (started and self.reason) or (not started and not self.reason.strip()):
            raise ValueError("couldn't check gives a reason; started gives none")

    def __bool__(self) -> NoReturn:
        raise TypeError("a start has two answers; compare its `answer` with `is`")


class FinishRefusal(Enum):
    """The finish's own refusals, before the exchange."""

    NOT_A_STATE = "the callback's or the browser's state is missing, or isn't text"
    NOT_A_CODE = "the login service's code isn't text"
    STATES_DIFFER = "the callback's state isn't the browser's"
    NOT_WAITING = "no sign-in is waiting for this state, or it waited too long"
    NO_CODE = "the login service gave no code"


class TokenError(Enum):
    """RFC 6749 section 5.2's closed set: why the login service refused the exchange."""

    INVALID_REQUEST = "invalid_request"
    INVALID_CLIENT = "invalid_client"
    INVALID_GRANT = "invalid_grant"
    UNAUTHORIZED_CLIENT = "unauthorized_client"
    UNSUPPORTED_GRANT_TYPE = "unsupported_grant_type"
    INVALID_SCOPE = "invalid_scope"


type FinishRefusals = Refusal | SignInRefusal | FinishRefusal | TokenError
_REFUSALS: Final = (Refusal, SignInRefusal, FinishRefusal, TokenError)
_TOKEN_ERRORS: Final = {error.value: error for error in TokenError}


def reason_of(refusal: FinishRefusals) -> str:
    """What a refusal says: the check it names, or the login service's error by its name."""
    if isinstance(refusal, TokenError):
        return f"the login service refused the exchange: {refusal.value}"
    return refusal.value


@dataclass(frozen=True)
class FinishAnswer:
    """Signed in gives the ID token, which no `repr` shows, and its expiry; refused names what was
    refused; couldn't check gives its reason."""

    answer: SignedIn
    token: SecretValue | None = field(default=None, repr=False)
    expires_at: int | None = None
    refusal: FinishRefusals | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, SignedIn) or type(self.reason) is not str:
            raise ValueError("a finish is signed in, refused, or couldn't check")
        signed_in = self.answer is SignedIn.SIGNED_IN
        gives_token = type(self.token) is SecretValue and type(self.expires_at) is int
        if signed_in is not gives_token or (
            not signed_in and (self.token, self.expires_at) != (None, None)
        ):
            raise ValueError("only signed in gives a token and its expiry, and always both")
        refused = self.answer is SignedIn.REFUSED
        if refused is not isinstance(self.refusal, _REFUSALS) or (
            not refused and self.refusal is not None
        ):
            raise ValueError("only a refusal names what was refused, and always does")
        if self.refusal is not None:
            if self.reason not in ("", reason_of(self.refusal)):
                raise ValueError("a refusal's reason is what was refused")
            object.__setattr__(self, "reason", reason_of(self.refusal))
        elif (self.answer is SignedIn.COULDNT_CHECK) is not bool(self.reason.strip()) or (
            signed_in and self.reason
        ):
            raise ValueError("couldn't check gives a reason; signed in gives none")

    def __bool__(self) -> NoReturn:
        raise TypeError("a finish has three answers; compare its `answer` with `is`")


class SignIn:
    """Starts and finishes sign-ins with the login service `parts` name, keeping them in
    `pending`."""

    def __init__(self, parts: SignInParts, pending: PendingSignIns) -> None:
        self._parts = parts
        self._pending = pending

    def __repr__(self) -> str:
        return f"SignIn(token_host={self._parts.token_host!r})"

    def start(self) -> StartAnswer:
        """A new sign-in: the browser's address at the login service, and its `state`."""
        begun = self._pending.begin()
        if begun is None:
            return StartAnswer(Started.COULDNT_CHECK, reason=TOO_MANY)
        query = urlencode(
            {
                "response_type": "code",
                "client_id": self._parts.change_manager,
                "redirect_uri": self._parts.change_manager_address,
                "scope": "openid",
                "state": begun.state,
                "nonce": begun.nonce,
                "code_challenge": _s256(begun.verifier),
                "code_challenge_method": "S256",
            }
        )
        address = f"{self._parts.authorization_address}?{query}"
        return StartAnswer(Started.STARTED, address=address, state=begun.state)

    def finish(self, query_state: object, cookie_state: object, code: object) -> FinishAnswer:
        """The sign-in the callback finishes: signed in with the person's ID token, refused, or
        couldn't check. `code` is None for a callback that gives an error."""
        waiting = self._pending.take(query_state)
        given = _utf8(query_state), _utf8(cookie_state)
        if given[0] is None or given[1] is None:
            return _refused(FinishRefusal.NOT_A_STATE)
        if code is not None and _utf8(code) is None:
            return _refused(FinishRefusal.NOT_A_CODE)
        if not hmac.compare_digest(given[0], given[1]):
            return _refused(FinishRefusal.STATES_DIFFER)
        if waiting is None:
            return _refused(FinishRefusal.NOT_WAITING)
        # A code that's given is text by now, so anything else is none.
        if not isinstance(code, str):
            return _refused(FinishRefusal.NO_CODE)
        return self._exchanged(code, waiting)

    def _exchanged(self, code: str, waiting: Pending) -> FinishAnswer:
        """The answer for the ID token the login service gives for `code`, sent once."""
        form = urlencode(
            {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": self._parts.change_manager_address,
                "client_id": self._parts.change_manager,
                "code_verifier": waiting.verifier,
            }
        ).encode("ascii")
        try:
            reply = self._parts.outbound.send(
                "POST",
                self._parts.token_host,
                self._parts.token_path,
                query=(),
                headers=HEADERS,
                permit=self._permit,
                credential=None,
                body=form,
                timeout=TIMEOUT_SECONDS,
            )
        except (Refused, NoAnswer) as error:
            # Not swallowed: the exchange wasn't sent or got no reply, which couldn't check, named
            # by the error's type alone, since its text can hold what was sent. A `ValueError` is
            # a request of the wrong shape, a mistake in this code, and is raised as it is.
            return _couldnt_check(f"the login service couldn't be asked: {type(error).__name__}")
        token = _id_token_from(reply)
        if not isinstance(token, SecretValue):
            return token
        checked = self._parts.checker.check(token, nonce=waiting.nonce)
        if checked.answer is SignedIn.SIGNED_IN:
            return FinishAnswer(SignedIn.SIGNED_IN, token=token, expires_at=checked.expires_at)
        # Only a refused check names a refusal.
        if checked.refusal is not None:
            return _refused(checked.refusal)
        return _couldnt_check(checked.reason)

    def _permit(self, method: str, host: str, path: str) -> bool:
        return (method, host, path) == ("POST", self._parts.token_host, self._parts.token_path)


def _id_token_from(reply: Reply) -> SecretValue | FinishAnswer:
    """The reply's ID token, or the answer a reply that gives none gives."""
    given = object_from(reply.body)
    if reply.status == 200:
        id_token = given.get("id_token") if given is not None else None
        if type(id_token) is not str:
            return _couldnt_check("the login service's reply holds no ID token")
        try:
            return SecretValue(id_token)
        except ValueError:
            # Not swallowed: an ID token that's blank or padded couldn't check.
            return _couldnt_check("the login service's ID token is blank, or has space around it")
    if reply.status == 400 and given is not None:
        error = given.get("error")
        known = _TOKEN_ERRORS.get(error) if type(error) is str else None
        if known is not None:
            return _refused(known)
    return _couldnt_check(f"the login service's reply isn't one of its answers: {reply.status}")


def _utf8(given: object) -> bytes | None:
    """`given` as UTF-8, when it's text that isn't blank and has a UTF-8 form; otherwise None."""
    if type(given) is not str or not given.strip():
        return None
    try:
        return given.encode()
    except UnicodeEncodeError:
        # Not swallowed: None is the answer for text with no UTF-8 form; each caller refuses it.
        return None


def _s256(verifier: str) -> str:
    """RFC 7636's S256 challenge of `verifier`: base64url of its SHA-256, with no padding."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _refused(refusal: FinishRefusals) -> FinishAnswer:
    return FinishAnswer(SignedIn.REFUSED, refusal=refusal)


def _couldnt_check(reason: str) -> FinishAnswer:
    return FinishAnswer(SignedIn.COULDNT_CHECK, reason=reason)
