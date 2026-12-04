"""Rule 30 at Intake's two doors: what arrives is checked before the record sees it.

On the "add a request" path the token is checked first, then the request, then the client's
members, and the text is stored as typed, with the member the portfolio holds.
"""

from dataclasses import replace
from datetime import datetime, timedelta, tzinfo

import pytest

from sds.intake.add_a_request import add_a_request
from sds.intake.answers import Refusal, Taken
from sds.intake.conformance import CHANGES, FACT, FACTS
from sds.intake.keeping import REQUEST_TEXT_BYTES
from sds.intake.kinds_of_fact import KindOfFact
from sds.members_and_directives.coverage import Unread
from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import KindOfChange
from sds.members_and_directives.people import Portfolio
from sds.orchestrator.actors import Actor, ActorKind
from sds.record.member_entries import MemberName
from sds.record.samples import MODULE, NOON
from sds.record.secret_samples import SECRET_SAMPLES
from tests.intake.conftest import happened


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
    answer = happened(spy, portfolio, reported(**changes))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.NOT_WHOLE
    assert spy.calls == []


def test_rule_30_something_that_isnt_a_reported_fact_is_refused(spy, portfolio, reported):
    for arrived in (None, "a backup ran", vars(reported())):
        answer = happened(spy, portfolio, arrived)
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
    answer = happened(spy, portfolio, reported(**changes))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.CANT_BE_KEPT
    assert spy.calls == []


def test_rule_30_a_zone_the_record_cant_keep_is_refused_by_name_at_the_door(
    spy, portfolio, reported
):
    answer = happened(spy, portfolio, reported(at=datetime(2026, 1, 1, tzinfo=_Fixed())))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.CANT_BE_KEPT
    assert spy.calls == []


@pytest.mark.parametrize(
    "members",
    [Unread("the members' list timed out"), None, [], "member-1"],
    ids=["unread", "nothing", "a list", "text"],
)
def test_rule_30_members_not_read_whole_give_couldnt_check(spy, reported, members):
    answer = happened(spy, members, reported())
    assert answer.taken is Taken.COULDNT_CHECK
    assert answer.reason.strip()
    assert spy.calls == []


def test_rule_30_a_list_of_members_that_holds_something_else_gives_couldnt_check(
    spy, portfolio, reported
):
    portfolio.members = frozenset({*portfolio.members, "member-3"})
    answer = happened(spy, portfolio, reported())
    assert answer.taken is Taken.COULDNT_CHECK
    assert spy.calls == []


def test_rule_30_a_fact_about_a_member_not_in_the_list_is_refused(spy, portfolio, reported):
    for name in (
        replace(reported().member, name="member-3"),
        replace(reported().member, client="another client"),
    ):
        answer = happened(spy, portfolio, reported(member=name))
        assert answer.taken is Taken.REFUSED
        assert answer.refusal is Refusal.NOT_A_MEMBER
    assert spy.calls == []


def test_rule_30_a_whole_fact_about_a_listed_member_reaches_the_record(spy, portfolio, reported):
    answer = happened(spy, portfolio, reported())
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
    answer = happened(spy, portfolio, reported(**changes))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.CANT_BE_KEPT
    assert "512 bytes" in answer.reason
    assert spy.calls == []


def test_rule_30_a_key_text_at_the_limit_is_stored(spy, portfolio, reported):
    answer = happened(spy, portfolio, reported(fact="é" * 256))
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
    "a member that isn't text": {"member": MemberName(client="client", name="member-1")},
    "a blank member": {"member": " \t"},
    "an empty member": {"member": ""},
}


@pytest.mark.parametrize("changes", WRONG_REQUEST.values(), ids=WRONG_REQUEST.keys())
def test_rule_30_a_request_field_of_the_wrong_type_or_blank_is_refused(
    portfolio, work_spy, checker, asked, changes
):
    answer = add_a_request(work_spy, checker, portfolio, asked(**changes))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.NOT_A_REQUEST
    assert work_spy.calls == []


def test_rule_30_something_that_isnt_a_request_is_refused_and_no_token_is_checked(
    portfolio, work_spy, checker, asked
):
    asking = Asked(checker)
    for arrived in (None, "Add a page.", vars(asked()), asked(token=asked().token.reveal())):
        answer = add_a_request(work_spy, asking, portfolio, arrived)
        assert answer.taken is Taken.REFUSED
        assert answer.refusal is Refusal.NOT_A_REQUEST
    assert asking.tokens == []
    assert work_spy.calls == []


def test_rule_30_the_token_is_checked_before_the_request(
    portfolio, work_spy, checker, login_service, asked
):
    expired = login_service.token(login_service.claims(exp=1))
    answer = add_a_request(work_spy, checker, portfolio, asked(text=" ", token=expired))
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
        {"member": "member\x00"},
        {"member": "member \ud800"},
        {"member": "é" * 257},
    ],
    ids=[
        "a NUL in its text",
        "half a pair in its text",
        "a NUL in its name",
        "half a pair in its name",
        "a name too long for the record's index",
        "a text past the cap",
        "a text past the cap in bytes",
        "a NUL in its member",
        "half a pair in its member",
        "a member past the cap for a name",
    ],
)
def test_rule_30_what_the_record_cant_keep_is_refused_by_name_before_the_record_sees_it(
    portfolio, work_spy, checker, asked, changes
):
    answer = add_a_request(work_spy, checker, portfolio, asked(**changes))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.CANT_BE_KEPT
    assert "too big" not in answer.reason
    assert work_spy.calls == []


def test_rule_30_a_text_at_the_cap_is_stored(portfolio, work_record, checker, asked):
    request = asked(text="a" * REQUEST_TEXT_BYTES)
    assert add_a_request(work_record, checker, portfolio, request).taken is Taken.STORED


def test_rule_30_the_text_is_stored_as_typed(portfolio, postgres_work_record, checker, asked):
    typed = '  Add a page:\n\t"é", \U0001f600, \\, and a blank line\n\n'
    request = asked(text=typed, at=datetime(2026, 1, 1, 7, 30, tzinfo=NOON.tzinfo))
    assert add_a_request(postgres_work_record, checker, portfolio, request).taken is Taken.STORED
    [entry] = postgres_work_record.entries(request.name)
    assert entry.text == typed
    assert entry.at == request.at


def test_rule_30_a_record_that_cant_be_read_gives_couldnt_check(portfolio, checker, asked):
    class Unread:
        def entries(self, work):
            raise RuntimeError(f"no answer for {work}")

        def add(self, entry):
            raise AssertionError("nothing is added to a record that couldn't be read")

    request = asked()
    answer = add_a_request(Unread(), checker, portfolio, request)
    assert answer.taken is Taken.COULDNT_CHECK
    assert "couldn't be read" in answer.reason
    assert request.name not in answer.reason


def _every_kind_of_members(portfolio, member):
    """The client's members, read whole with the member and without it, unread, and not members."""
    return (
        portfolio,
        Portfolio(member.client, []),
        Unread("the client's members couldn't be fetched"),
        None,
        _bypassed(Portfolio, client=member.client, members=frozenset({"member-1"})),
    )


def test_rule_30_a_member_that_isnt_the_clients_is_refused_and_adds_nothing(
    work_spy, checker, portfolio, asked
):
    answer = add_a_request(work_spy, checker, portfolio, asked(member="member-3"))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.NOT_A_MEMBER
    assert "member-3" not in answer.reason
    assert work_spy.calls == []


def test_rule_30_members_that_cant_be_read_give_couldnt_check_and_add_nothing(
    work_spy, checker, portfolio, member, asked
):
    for members in _every_kind_of_members(portfolio, member)[2:]:
        answer = add_a_request(work_spy, checker, members, asked())
        assert answer.taken is Taken.COULDNT_CHECK
        assert "members" in answer.reason
    assert work_spy.calls == []


def test_rule_30_a_refused_token_never_reads_the_members(
    work_spy, checker, login_service, portfolio, member, asked
):
    expired = asked(token=login_service.token(login_service.claims(exp=1)))
    for members in _every_kind_of_members(portfolio, member):
        answer = add_a_request(work_spy, checker, members, expired)
        assert answer.refusal is Refusal.LOGIN_REFUSED
    assert work_spy.calls == []


def test_rule_30_a_refused_request_says_nothing_about_the_members(
    work_spy, checker, portfolio, member, asked
):
    (kind, value), *_ = SECRET_SAMPLES
    for changes, refusal in (
        ({"text": " "}, Refusal.NOT_A_REQUEST),
        ({"member": " "}, Refusal.NOT_A_REQUEST),
        ({"member": "é" * 257}, Refusal.CANT_BE_KEPT),
        ({"member": f"member {value}"}, Refusal.A_SECRET),
    ):
        request = asked(**changes)
        answers = {
            add_a_request(work_spy, checker, members, request)
            for members in _every_kind_of_members(portfolio, member)
        }
        assert {answer.refusal for answer in answers} == {refusal}, kind
        assert len(answers) == 1
    assert work_spy.calls == []


def test_rule_30_the_stored_request_names_the_member_the_portfolio_holds(
    work_record, checker, client, portfolio, member, asked
):
    request = asked()
    assert add_a_request(work_record, checker, portfolio, request).taken is Taken.STORED
    [entry] = work_record.entries(request.name)
    assert (entry.client, entry.member) == (client.name, member.name)


def _to(text):
    """The made-up kind's values, `to` being `text`."""
    return {"values": (("from", "1.9"), ("to", text))}


WRONG_OF_A_KIND = {
    "a kind that isn't declared": ({"kind": "another made-up fact"}, Refusal.NOT_A_KIND),
    "a value missing": ({"values": (("from", "1.9"),)}, Refusal.NOT_ITS_VALUES),
    "a value more": (
        {"values": (("from", "1.9"), ("to", "2.0"), ("more", "a value"))},
        Refusal.NOT_ITS_VALUES,
    ),
    "a value twice": (
        {"values": (("from", "1.9"), ("to", "2.0"), ("to", "a value"))},
        Refusal.NOT_ITS_VALUES,
    ),
    "a value under another name": (
        {"values": (("from", "1.9"), ("into", "a value"))},
        Refusal.NOT_ITS_VALUES,
    ),
    "a blank value": (_to(" \n"), Refusal.NOT_WHOLE),
    "a value that isn't text": (_to(2.0), Refusal.NOT_WHOLE),
    "a value over its cap": (
        _to("é" * 257),
        Refusal.CANT_BE_KEPT,
    ),
    "a NUL in a value": (
        _to("a value\x00"),
        Refusal.CANT_BE_KEPT,
    ),
    "half a pair in a value": (
        _to("a value \ud800"),
        Refusal.CANT_BE_KEPT,
    ),
    "values that aren't pairs": ({"values": ("from", "to")}, Refusal.NOT_WHOLE),
    "values in a list": ({"values": [("from", "1.9"), ("to", "a value")]}, Refusal.NOT_WHOLE),
    "a kind that isn't text": ({"kind": 7}, Refusal.NOT_WHOLE),
    "a blank kind": ({"kind": " "}, Refusal.NOT_WHOLE),
    "values with no kind": ({"kind": None}, Refusal.NOT_WHOLE),
}


@pytest.mark.parametrize(
    ("changes", "refusal"), WRONG_OF_A_KIND.values(), ids=WRONG_OF_A_KIND.keys()
)
def test_rule_30_a_fact_of_a_kind_that_isnt_its_kinds_is_refused_by_name_and_stores_nothing(
    spy, work_spy, portfolio, of_a_kind, changes, refusal
):
    answer = happened(spy, portfolio, of_a_kind(**changes), work_spy)
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is refusal
    assert "a value" not in answer.reason
    assert "another made-up" not in answer.reason
    assert (spy.calls, work_spy.calls) == ([], [])


def test_rule_30_a_value_at_its_cap_is_stored(in_memory, work_record, portfolio, of_a_kind):
    fact = of_a_kind(values=(("from", "1.9"), ("to", "é" * 256)))
    assert happened(in_memory, portfolio, fact, work_record).taken is Taken.STORED


def _gives(given):
    return lambda values: given


def _raises(values):
    raise ValueError(f"no version: {values['to']}")


CANT_TELL = {
    "a rule that raises": _raises,
    "an undeclared kind of change": _gives(KindOfChange("an undeclared change")),
    "a kind of change's name": _gives("made-up change"),
    "something else that's false": _gives(False),
    "an empty text": _gives(""),
}


@pytest.mark.parametrize("rule", CANT_TELL.values(), ids=CANT_TELL.keys())
def test_rule_30_a_rule_that_cant_tell_gives_couldnt_check_and_stores_nothing(
    spy, work_spy, portfolio, of_a_kind, rule
):
    kind = KindOfFact(FACT.name, FACT.values, rule)
    facts = Declared("kind of fact", [kind])
    answer = happened(spy, portfolio, of_a_kind(), work_spy, facts=facts)
    assert answer.taken is Taken.COULDNT_CHECK
    assert answer.reason.startswith("its kind of fact's rule can't tell: ")
    assert "2.0" not in answer.reason
    assert "an undeclared change" not in answer.reason
    assert (spy.calls, work_spy.calls) == ([], [])


@pytest.mark.parametrize(
    ("facts", "changes"),
    [(None, CHANGES), (FACTS, None), ([FACT], CHANGES), (FACTS, {"made-up change"})],
    ids=["no kinds of fact", "no kinds of change", "a list", "a set"],
)
def test_rule_30_kinds_that_arent_declared_lists_give_couldnt_check(
    spy, work_spy, portfolio, of_a_kind, facts, changes
):
    answer = happened(spy, portfolio, of_a_kind(), work_spy, facts=facts, changes=changes)
    assert answer.taken is Taken.COULDNT_CHECK
    assert (spy.calls, work_spy.calls) == ([], [])


def test_rule_30_a_fact_with_no_kind_needs_no_declared_kinds(spy, portfolio, reported):
    answer = happened(spy, portfolio, reported(), facts=None, changes=None)
    assert answer.taken is Taken.STORED
