"""Check that an "add a request" path meets `sds.intake.add_a_request.AddARequest`.

It stores requests in the record it's given, and nothing removes them, so that record is one made to
be checked, and it meets `sds.orchestrator.record.Record`. The checkers here are stand-ins that give
one answer each, as `ChecksALogin` allows; the token is made when the check runs. The client's
members are a portfolio made for the check, with two members.
"""

import itertools
import secrets
from collections.abc import Callable
from dataclasses import dataclass, replace

from sds.checks.result import Result
from sds.checks.run_check import run_check
from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.identity_and_secrets.login_tokens import Refusal as LoginRefusal
from sds.identity_and_secrets.values import SecretValue
from sds.intake.add_a_request import AddARequest, ChecksALogin, Request
from sds.intake.answers import IntakeAnswer, Refusal, Taken
from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.people import Client, Member, Portfolio
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Entry, Moved, Requested
from sds.orchestrator.record import Record
from sds.orchestrator.stages import Stage
from sds.record.conformance import check_points
from sds.record.errors import NotAddedError
from sds.record.samples import INSTANCE, NOON
from sds.record.secret_samples import SECRET_SAMPLES

ASKER = Actor(ActorKind.PERSON_AT_THE_CLIENT, "request-check-login")
ANOTHER = Actor(ActorKind.PERSON_AT_THE_CLIENT, "request-check-another-login")
CLIENT = Client(name="request-check-client", identification="a passkey")
MEMBER, OTHER = (Member(name=f"request-check-member-{each}", client=CLIENT) for each in (1, 2))
PORTFOLIO = Portfolio(CLIENT, [MEMBER, OTHER])
UNREAD = (Unread("the client's members couldn't be fetched"), None)


@dataclass(frozen=True)
class _Given:
    path: AddARequest
    record: Record


@dataclass(frozen=True)
class _Says:
    """A checker that gives one answer, and raises it when it's an exception."""

    answer: TokenAnswer | Exception

    def check(self, token: SecretValue) -> TokenAnswer:
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


WHO = _Says(TokenAnswer(Checked.WHO_IT_IS, actor=ASKER))
WHO_ELSE = _Says(TokenAnswer(Checked.WHO_IT_IS, actor=ANOTHER))
REFUSES = _Says(TokenAnswer(Checked.REFUSED, refusal=LoginRefusal.OUT_OF_ITS_TIME))
UNCHECKED = (
    _Says(TokenAnswer(Checked.COULDNT_CHECK, reason="the keys couldn't be fetched")),
    _Says(RuntimeError("the checker stopped")),
)


class _Unreached:
    """A record whose database gives no answer."""

    def entries(self, work: str) -> tuple[Entry, ...]:
        raise NotAddedError("the database gave no answer")

    def add(self, entry: Entry) -> None:
        raise NotAddedError("the database gave no answer")


def check_add_a_request(path: AddARequest, record: Record, work: str) -> Result:
    """`work` is a name the record has nothing about. Each point names a request of its own."""
    return run_check(
        "the add-a-request path meets its contract",
        lambda: check_points(POINTS, _Given(path, record), lambda number: f"{work}, {number}"),
    )


def _request(name: str) -> Request:
    token = SecretValue(f"request-check-token-{secrets.token_hex(8)}")
    return Request(
        name=name, text="Add a page that lists bookings.", member=MEMBER.name, token=token, at=NOON
    )


def _entry(request: Request, by: Actor = ASKER) -> Requested:
    return Requested(
        work=request.name,
        stage=Stage.INTAKE,
        round=1,
        by=by,
        at=request.at,
        text=request.text,
        client=CLIENT.name,
        member=request.member,
    )


def _is(answer: object, taken: Taken, refusal: Refusal | None = None) -> bool:
    if not isinstance(answer, IntakeAnswer):
        return False
    return answer.taken is taken and answer.refusal is refusal


def _ask(
    given: _Given, checker: ChecksALogin, request: object, members: object = PORTFOLIO
) -> object:
    return given.path(given.record, checker, members, request)


def _kept_only(given: _Given, name: str, *entries: Entry) -> list[str]:
    if tuple(given.record.entries(name)) == entries:
        return []
    return ["the record doesn't hold only what was stored"]


def _a_request_is_stored_as_the_checker_names(given: _Given, name: str) -> list[str]:
    request = _request(name)
    if not _is(_ask(given, WHO, request), Taken.STORED):
        return ["a whole request with a login the checker names isn't stored"]
    kept = given.record.entries(name)
    if any(request.token.reveal() in repr(vars(entry)) for entry in kept):
        return ["the record keeps the login token"]
    return _kept_only(given, name, _entry(request))


def _a_repeat_is_stored_once(given: _Given, name: str) -> list[str]:
    request = _request(name)
    for _ in range(2):
        if not _is(_ask(given, WHO, request), Taken.STORED):
            return ["a request sent again isn't stored"]
    return _kept_only(given, name, _entry(request))


def _a_conflict_is_refused(given: _Given, name: str) -> list[str]:
    request = _request(name)
    _ask(given, WHO, request)
    for checker, other in (
        (WHO, replace(request, text="Remove it.")),
        (WHO_ELSE, request),
        (WHO, replace(request, member=OTHER.name)),
    ):
        if not _is(_ask(given, checker, other), Taken.REFUSED, Refusal.ANOTHER_REQUEST):
            return ["another request under a stored name isn't refused as a conflict"]
    return _kept_only(given, name, _entry(request))


def _another_works_name_is_refused(given: _Given, name: str) -> list[str]:
    moved = Moved(work=name, stage=Stage.INTAKE, round=1, by=INSTANCE, at=NOON)
    given.record.add(moved)
    if not _is(_ask(given, WHO, _request(name)), Taken.REFUSED, Refusal.ANOTHER_WORK):
        return ["a request under the name of a work no request started isn't refused"]
    return _kept_only(given, name, moved)


def _a_repeat_after_the_move_is_stored_once(given: _Given, name: str) -> list[str]:
    request = _request(name)
    _ask(given, WHO, request)
    moved = Moved(work=name, stage=Stage.INTAKE, round=1, by=INSTANCE, at=NOON)
    given.record.add(moved)
    if not _is(_ask(given, WHO, request), Taken.STORED):
        return ["a request sent again after its work moved isn't stored"]
    return _kept_only(given, name, _entry(request), moved)


def _a_refused_login_adds_nothing(given: _Given, name: str) -> list[str]:
    for members in (PORTFOLIO, *UNREAD):
        answer = _ask(given, REFUSES, _request(name), members)
        if not _is(answer, Taken.REFUSED, Refusal.LOGIN_REFUSED):
            return ["a request whose login is refused isn't refused for it, whatever the members"]
    return _kept_only(given, name)


def _an_unchecked_login_adds_nothing(given: _Given, name: str) -> list[str]:
    for checker in UNCHECKED:
        request = _request(name)
        answer = _ask(given, checker, request)
        if not _is(answer, Taken.COULDNT_CHECK):
            return ["a login that couldn't be checked doesn't give couldn't check"]
        if request.token.reveal() in repr(answer):
            return ["the answer repeats the login token"]
    return _kept_only(given, name)


def _an_unreached_record_couldnt_check(given: _Given, name: str) -> list[str]:
    if not _is(given.path(_Unreached(), WHO, PORTFOLIO, _request(name)), Taken.COULDNT_CHECK):
        return ["a record that gives no answer doesn't give couldn't check"]
    return []


def _a_wrong_field_is_refused(given: _Given, name: str) -> list[str]:
    request = _request(name)
    wrong = (
        replace(request, name=" "),
        replace(request, text=""),
        replace(request, text=7),
        replace(request, at=NOON.replace(tzinfo=None)),
        replace(request, token=request.token.reveal()),
        replace(request, member=" "),
        "Add a page.",
    )
    for each in wrong:
        for members in (PORTFOLIO, *UNREAD):
            if not _is(_ask(given, WHO, each, members), Taken.REFUSED, Refusal.NOT_A_REQUEST):
                return ["a field of the wrong type, or blank, isn't refused, whatever the members"]
    return _kept_only(given, name)


def _a_member_that_isnt_the_clients_is_refused(given: _Given, name: str) -> list[str]:
    stranger = "request-check-member-3"
    answer = _ask(given, WHO, replace(_request(name), member=stranger))
    if not _is(answer, Taken.REFUSED, Refusal.NOT_A_MEMBER):
        return ["a member that isn't the client's isn't refused as one"]
    if stranger in repr(answer):
        return ["the answer repeats the member that arrived"]
    return _kept_only(given, name)


def _unread_members_couldnt_check(given: _Given, name: str) -> list[str]:
    for members in UNREAD:
        if not _is(_ask(given, WHO, _request(name), members), Taken.COULDNT_CHECK):
            return ["members that can't be read don't give couldn't check"]
    return _kept_only(given, name)


def _what_cant_be_kept_is_refused(given: _Given, name: str) -> list[str]:
    request = _request(name)
    for text in ("Add a page.\x00", "Add a page \ud800", "a" * (2**20)):
        if not _is(
            _ask(given, WHO, replace(request, text=text)), Taken.REFUSED, Refusal.CANT_BE_KEPT
        ):
            return ["a text the record can't keep isn't refused as one it can't"]
    return _kept_only(given, name)


def _a_secret_is_refused(given: _Given, name: str) -> list[str]:
    request = _request(name)
    problems = []
    held = [(kind, value) for kind, value in SECRET_SAMPLES]
    held.append(("login token", request.token.reveal()))
    for kind, value in held:
        for each, members in itertools.product(
            (
                replace(request, text=f"Use {value}."),
                replace(request, name=f"{name} {value}"),
                replace(request, member=f"member {value}"),
            ),
            (PORTFOLIO, *UNREAD),
        ):
            answer = _ask(given, WHO, each, members)
            if not _is(answer, Taken.REFUSED, Refusal.A_SECRET):
                problems.append(f"a {kind} in a request isn't refused")
            elif value in repr(answer):
                problems.append(f"the answer repeats a {kind}")
    return list(dict.fromkeys(problems)) + _kept_only(given, name)


POINTS: tuple[Callable[[_Given, str], list[str]], ...] = (
    _a_request_is_stored_as_the_checker_names,
    _a_repeat_is_stored_once,
    _a_conflict_is_refused,
    _another_works_name_is_refused,
    _a_repeat_after_the_move_is_stored_once,
    _a_refused_login_adds_nothing,
    _an_unchecked_login_adds_nothing,
    _an_unreached_record_couldnt_check,
    _a_wrong_field_is_refused,
    _a_member_that_isnt_the_clients_is_refused,
    _unread_members_couldnt_check,
    _what_cant_be_kept_is_refused,
    _a_secret_is_refused,
)
