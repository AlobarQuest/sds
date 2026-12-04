"""Rule 11 at Intake's two doors.

At the "something happened" door, the entry it stores names who reported the fact. On the "add a
request" path, the stored request names who asked, as the login token checker says.
"""

from dataclasses import replace

import pytest

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.intake.add_a_request import add_a_request
from sds.intake.answers import Refusal, Taken
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Requested
from sds.record.member_entries import Reported
from tests.intake.conftest import WHO_ASKED, happened


@pytest.mark.parametrize("kind", ActorKind)
def test_rule_11_the_stored_entry_names_the_actor_who_reported_it(
    in_memory, portfolio, reported, kind
):
    by = Actor(kind, f"{kind.name.lower()}-1")
    answer = happened(in_memory, portfolio, reported(by=by))
    assert answer.taken is Taken.STORED
    [entry] = in_memory.entries(reported().member)
    assert type(entry) is Reported
    assert (entry.by.kind, entry.by.name) == (kind, by.name)


def test_rule_11_a_fact_that_names_no_actor_is_refused(in_memory, portfolio, reported):
    for by in (None, "a module", ActorKind.MODULE):
        answer = happened(in_memory, portfolio, reported(by=by))
        assert answer.taken is Taken.REFUSED
        assert answer.refusal is Refusal.NOT_WHOLE
    assert in_memory.entries(reported().member) == ()


def test_rule_11_the_same_fact_from_another_actor_is_a_conflict(in_memory, portfolio, reported):
    """Who reported it is part of the fact, so a second reporter can't take it over."""
    assert happened(in_memory, portfolio, reported()).taken is Taken.STORED
    other = Actor(ActorKind.INSTANCE, "instance-1")
    answer = happened(in_memory, portfolio, reported(by=other))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.A_CONFLICT
    [entry] = in_memory.entries(reported().member)
    assert entry.by == reported().by


class Says:
    """A checker that gives one answer, whatever the token."""

    def __init__(self, answer):
        self.answer = answer

    def check(self, token):
        return self.answer


def test_rule_11_the_stored_request_names_the_person_the_checker_names(
    portfolio, work_record, checker, asked
):
    request = asked()
    assert add_a_request(work_record, checker, portfolio, request).taken is Taken.STORED
    [entry] = work_record.entries(request.name)
    assert type(entry) is Requested
    assert entry.by == WHO_ASKED


def test_rule_11_who_asked_comes_from_the_checker_alone(portfolio, work_record, asked):
    someone = Actor(ActorKind.PERSON_AT_THE_CLIENT, "someone-else-at-the-client")
    request = asked()
    answer = add_a_request(
        work_record, Says(TokenAnswer(Checked.WHO_IT_IS, actor=someone)), portfolio, request
    )
    assert answer.taken is Taken.STORED
    [entry] = work_record.entries(request.name)
    assert entry.by == someone


def test_rule_11_a_refused_login_is_refused_and_names_no_one(
    portfolio, work_record, checker, login_service, asked
):
    expired = login_service.token(login_service.claims(exp=1))
    request = asked(token=expired)
    answer = add_a_request(work_record, checker, portfolio, request)
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.LOGIN_REFUSED
    assert work_record.entries(request.name) == ()


def test_rule_11_a_login_that_couldnt_be_checked_names_no_one(
    portfolio, work_record, checker, unchecked, asked
):
    request = asked()
    answer = add_a_request(work_record, checker, portfolio, request)
    assert answer.taken is Taken.COULDNT_CHECK
    assert work_record.entries(request.name) == ()


def test_rule_11_the_same_request_from_another_person_is_a_conflict(
    portfolio, work_record, checker, asked
):
    request = asked()
    assert add_a_request(work_record, checker, portfolio, request).taken is Taken.STORED
    someone = Actor(ActorKind.PERSON_AT_THE_CLIENT, "someone-else-at-the-client")
    other = Says(TokenAnswer(Checked.WHO_IT_IS, actor=someone))
    answer = add_a_request(work_record, other, portfolio, replace(request))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.ANOTHER_REQUEST
    [entry] = work_record.entries(request.name)
    assert entry.by == WHO_ASKED


def test_rule_11_the_works_first_entry_is_by_the_module_that_reported_the_fact(
    in_memory, work_record, portfolio, of_a_kind
):
    by = Actor(ActorKind.MODULE, "module-7")
    fact = of_a_kind(by=by)
    answer = happened(in_memory, portfolio, fact, work_record)
    [first] = work_record.entries(answer.work)
    [reported] = in_memory.entries(fact.member)
    assert first.by == reported.by == by
