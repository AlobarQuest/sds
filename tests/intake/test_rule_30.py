"""Rule 30 at Intake's two doors: what arrives is checked before the record sees it.

On the "add a request" path the token is checked first, then the request, and the text is stored
as typed.
"""

from dataclasses import replace
from datetime import datetime, timedelta, tzinfo

import pytest

from sds.intake.add_a_request import REQUEST_TEXT_BYTES, add_a_request
from sds.intake.answers import Refusal, Taken
from sds.intake.something_happened import something_happened
from sds.members_and_directives.coverage import Unread
from sds.orchestrator.actors import Actor, ActorKind
from sds.record.member_entries import MemberName
from sds.record.samples import MODULE, NOON


class _Fixed(tzinfo):
    """A zone the record can't keep: it isn't a fixed offset or a named zone."""

    def utcoffset(self, dt):
        return timedelta(hours=1)

    def dst(self, dt):
        return timedelta(0)


def _bypassed(made_of, /, **values):
    """A value made without its own checks, as one that arrives from outside can be."""
    made = object.__new__(made_of)
    for name, value in values.items():
        object.__setattr__(made, name, value)
    return made


class _Broken(tzinfo):
    """A zone that raises when it's asked for its offset."""

    def utcoffset(self, dt):
        raise RuntimeError("no offset")


class _Time(datetime):
    """A time of another type than the one it claims to be."""


WRONG = {
    "a fact's name that isn't text": {"fact": 7},
    "a blank fact's name": {"fact": " \t\n"},
    "an empty fact's name": {"fact": ""},
    "what happened that isn't text": {"happened": b"a backup ran"},
    "a blank account of what happened": {"happened": "  "},
    "a member that isn't a member's name": {"member": "client, member-1"},
    "a member with a blank client": {"member": _bypassed(MemberName, client=" ", name="m")},
    "a member with a name that isn't text": {"member": _bypassed(MemberName, client="c", name=1)},
    "an actor that isn't an actor": {"by": "a module"},
    "an actor of no known kind": {"by": _bypassed(Actor, kind="a module", name="module-1")},
    "an actor with a blank name": {"by": _bypassed(Actor, kind=ActorKind.MODULE, name=" ")},
    "a time that isn't a time": {"at": "2026-01-01T12:00:00+00:00"},
    "a time without a zone": {"at": NOON.replace(tzinfo=None)},
    "a time of another type": {"at": _Time(2026, 1, 1, tzinfo=NOON.tzinfo)},
    "a time whose zone raises": {"at": datetime(2026, 1, 1, tzinfo=_Broken())},
}


@pytest.mark.parametrize("changes", WRONG.values(), ids=WRONG.keys())
def test_rule_30_a_field_of_the_wrong_type_or_blank_is_refused_before_the_record_sees_it(
    spy, portfolio, reported, changes
):
    answer = something_happened(spy, portfolio, reported(**changes))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.NOT_WHOLE
    assert spy.calls == []


def test_rule_30_something_that_isnt_a_reported_fact_is_refused(spy, portfolio, reported):
    for arrived in (None, "a backup ran", vars(reported())):
        answer = something_happened(spy, portfolio, arrived)
        assert answer.taken is Taken.REFUSED
        assert answer.refusal is Refusal.NOT_WHOLE
    assert spy.calls == []


@pytest.mark.parametrize(
    "changes",
    [
        {"fact": "backup\x00"},
        {"fact": "backup \ud800"},
        {"by": Actor(ActorKind.MODULE, "module\x00")},
        {"member": MemberName(client="client\x00", name="member-1")},
    ],
    ids=["a NUL in its name", "half a pair in its name", "a NUL in its actor", "a NUL in a name"],
)
def test_rule_30_what_the_record_cant_keep_is_refused_by_name_at_the_door(
    spy, portfolio, reported, changes
):
    answer = something_happened(spy, portfolio, reported(**changes))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.CANT_BE_KEPT
    assert spy.calls == []


def test_rule_30_a_zone_the_record_cant_keep_is_refused_by_name_at_the_door(
    spy, portfolio, reported
):
    answer = something_happened(spy, portfolio, reported(at=datetime(2026, 1, 1, tzinfo=_Fixed())))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.CANT_BE_KEPT
    assert spy.calls == []


@pytest.mark.parametrize(
    "members",
    [Unread("the members' list timed out"), None, [], "member-1"],
    ids=["unread", "nothing", "a list", "text"],
)
def test_rule_30_members_not_read_whole_give_couldnt_check(spy, reported, members):
    answer = something_happened(spy, members, reported())
    assert answer.taken is Taken.COULDNT_CHECK
    assert answer.reason.strip()
    assert spy.calls == []


def test_rule_30_a_list_of_members_that_holds_something_else_gives_couldnt_check(
    spy, portfolio, reported
):
    portfolio.members = frozenset({*portfolio.members, "member-3"})
    answer = something_happened(spy, portfolio, reported())
    assert answer.taken is Taken.COULDNT_CHECK
    assert spy.calls == []


def test_rule_30_a_fact_about_a_member_not_in_the_list_is_refused(spy, portfolio, reported):
    for name in (
        replace(reported().member, name="member-3"),
        replace(reported().member, client="another client"),
    ):
        answer = something_happened(spy, portfolio, reported(member=name))
        assert answer.taken is Taken.REFUSED
        assert answer.refusal is Refusal.NOT_A_MEMBER
    assert spy.calls == []


def test_rule_30_a_whole_fact_about_a_listed_member_reaches_the_record(spy, portfolio, reported):
    answer = something_happened(spy, portfolio, reported())
    assert answer.taken is Taken.STORED
    assert spy.calls == ["add"]
    assert spy.kept[0].by == MODULE


@pytest.mark.parametrize(
    "changes",
    [
        {"fact": "é" * 257},
        {"member": MemberName(client="c" * 513, name="member-1")},
        {"member": MemberName(client="client", name="m" * 513)},
    ],
    ids=["its name", "its client's name", "its member's name"],
)
def test_rule_30_a_key_text_too_long_for_the_records_index_is_refused_by_name(
    spy, portfolio, reported, changes
):
    answer = something_happened(spy, portfolio, reported(**changes))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.CANT_BE_KEPT
    assert "512 bytes" in answer.reason
    assert spy.calls == []


def test_rule_30_a_key_text_at_the_limit_is_stored(spy, portfolio, reported):
    answer = something_happened(spy, portfolio, reported(fact="é" * 256))
    assert answer.taken is Taken.STORED


class Asked:
    """A checker that keeps each token it's asked about, and answers as `inner` does."""

    def __init__(self, inner):
        self.inner = inner
        self.tokens = []

    def check(self, token):
        self.tokens.append(token)
        return self.inner.check(token)


WRONG_REQUEST = {
    "a name that isn't text": {"name": 7},
    "a blank name": {"name": " \t"},
    "an empty name": {"name": ""},
    "a text that isn't text": {"text": b"Add a page."},
    "a blank text": {"text": " \n "},
    "an empty text": {"text": ""},
    "a time that isn't a time": {"at": "2026-01-01T12:00:00+00:00"},
    "a time without a zone": {"at": NOON.replace(tzinfo=None)},
}


@pytest.mark.parametrize("changes", WRONG_REQUEST.values(), ids=WRONG_REQUEST.keys())
def test_rule_30_a_request_field_of_the_wrong_type_or_blank_is_refused(
    work_spy, checker, asked, changes
):
    answer = add_a_request(work_spy, checker, asked(**changes))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.NOT_A_REQUEST
    assert work_spy.calls == []


def test_rule_30_something_that_isnt_a_request_is_refused_and_no_token_is_checked(
    work_spy, checker, asked
):
    asking = Asked(checker)
    for arrived in (None, "Add a page.", vars(asked()), asked(token=asked().token.reveal())):
        answer = add_a_request(work_spy, asking, arrived)
        assert answer.taken is Taken.REFUSED
        assert answer.refusal is Refusal.NOT_A_REQUEST
    assert asking.tokens == []
    assert work_spy.calls == []


def test_rule_30_the_token_is_checked_before_the_request(work_spy, checker, login_service, asked):
    expired = login_service.token(login_service.claims(exp=1))
    answer = add_a_request(work_spy, checker, asked(text=" ", token=expired))
    assert answer.refusal is Refusal.LOGIN_REFUSED
    assert work_spy.calls == []


@pytest.mark.parametrize(
    "changes",
    [
        {"text": "Add a page.\x00"},
        {"text": "Add a page \ud800"},
        {"name": "request\x00"},
        {"name": "request \ud800"},
        {"name": "é" * 257},
        {"text": "a" * (REQUEST_TEXT_BYTES + 1)},
        {"text": "é" * (REQUEST_TEXT_BYTES // 2 + 1)},
    ],
    ids=[
        "a NUL in its text",
        "half a pair in its text",
        "a NUL in its name",
        "half a pair in its name",
        "a name too long for the record's index",
        "a text past the cap",
        "a text past the cap in bytes",
    ],
)
def test_rule_30_what_the_record_cant_keep_is_refused_by_name_before_the_record_sees_it(
    work_spy, checker, asked, changes
):
    answer = add_a_request(work_spy, checker, asked(**changes))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.CANT_BE_KEPT
    assert "too big" not in answer.reason
    assert work_spy.calls == []


def test_rule_30_a_text_at_the_cap_is_stored(work_record, checker, asked):
    request = asked(text="a" * REQUEST_TEXT_BYTES)
    assert add_a_request(work_record, checker, request).taken is Taken.STORED


def test_rule_30_the_text_is_stored_as_typed(postgres_work_record, checker, asked):
    typed = '  Add a page:\n\t"é", \U0001f600, \\, and a blank line\n\n'
    request = asked(text=typed, at=datetime(2026, 1, 1, 7, 30, tzinfo=NOON.tzinfo))
    assert add_a_request(postgres_work_record, checker, request).taken is Taken.STORED
    [entry] = postgres_work_record.entries(request.name)
    assert entry.text == typed
    assert entry.at == request.at


def test_rule_30_a_record_that_cant_be_read_gives_couldnt_check(checker, asked):
    class Unread:
        def entries(self, work):
            raise RuntimeError(f"no answer for {work}")

        def add(self, entry):
            raise AssertionError("nothing is added to a record that couldn't be read")

    request = asked()
    answer = add_a_request(Unread(), checker, request)
    assert answer.taken is Taken.COULDNT_CHECK
    assert "couldn't be read" in answer.reason
    assert request.name not in answer.reason
