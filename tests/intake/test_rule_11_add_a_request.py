"""Rule 11 on the "add a request" path: the stored request names who asked, as the checker says."""

from dataclasses import replace

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.intake.add_a_request import add_a_request
from sds.intake.answers import Refusal, Taken
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Requested
from tests.intake.conftest import WHO_ASKED


class Says:
    """A checker that gives one answer, whatever the token."""

    def __init__(self, answer):
        self.answer = answer

    def check(self, token):
        return self.answer


def test_rule_11_the_stored_request_names_the_person_the_checker_names(
    work_record, checker, asked
):
    request = asked()
    assert add_a_request(work_record, checker, request).taken is Taken.STORED
    [entry] = work_record.entries(request.name)
    assert type(entry) is Requested
    assert entry.by == WHO_ASKED


def test_rule_11_who_asked_comes_from_the_checker_alone(work_record, asked):
    someone = Actor(ActorKind.PERSON_AT_THE_CLIENT, "someone-else-at-the-client")
    request = asked()
    answer = add_a_request(work_record, Says(TokenAnswer(Checked.WHO_IT_IS, actor=someone)), request)
    assert answer.taken is Taken.STORED
    [entry] = work_record.entries(request.name)
    assert entry.by == someone


def test_rule_11_a_refused_login_is_refused_and_names_no_one(work_record, checker, login_service, asked):
    expired = login_service.token(login_service.claims(exp=1))
    request = asked(token=expired)
    answer = add_a_request(work_record, checker, request)
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.LOGIN_REFUSED
    assert work_record.entries(request.name) == ()


def test_rule_11_a_login_that_couldnt_be_checked_names_no_one(work_record, checker, unchecked, asked):
    request = asked()
    answer = add_a_request(work_record, checker, request)
    assert answer.taken is Taken.COULDNT_CHECK
    assert work_record.entries(request.name) == ()


def test_rule_11_the_same_request_from_another_person_is_a_conflict(work_record, checker, asked):
    request = asked()
    assert add_a_request(work_record, checker, request).taken is Taken.STORED
    someone = Actor(ActorKind.PERSON_AT_THE_CLIENT, "someone-else-at-the-client")
    other = Says(TokenAnswer(Checked.WHO_IT_IS, actor=someone))
    answer = add_a_request(work_record, other, replace(request))
    assert answer.taken is Taken.REFUSED
    assert answer.refusal is Refusal.ANOTHER_REQUEST
    [entry] = work_record.entries(request.name)
    assert entry.by == WHO_ASKED
