"""Rule 7, the "add an answer" path's part: only the client answers the client's work.

An instance has one client, so a token that passes the login check is that client's. The token
check is the tie: the entry names the person the checker names, and nothing else is compared.
"""

import secrets

from sds.decide.add_an_answer import add_an_answer

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import STORED, Refusal, Taken
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Answered, Requested
from tests.decide.conftest import WHO_ANSWERED


class Says:
    """A checker that gives one answer, whatever the token."""

    def __init__(self, answer):
        self.answer = answer

    def check(self, token):
        return self.answer


def test_rule_7_a_refused_token_adds_no_entry(at_decide, answer, arrival):
    unknown = SecretValue(f"made-up-{secrets.token_hex(16)}")
    found = answer(arrival(token=unknown))
    assert found.refusal is Refusal.LOGIN_REFUSED
    assert at_decide.of(Answered) == []


def test_rule_7_a_token_that_cant_be_checked_adds_no_entry(at_decide, arrival):
    says = Says(TokenAnswer(Checked.COULDNT_CHECK, reason="the keys couldn't be fetched"))
    found = add_an_answer(at_decide.record, says, arrival())
    assert found.taken is Taken.COULDNT_CHECK
    assert at_decide.of(Answered) == []


def test_rule_7_the_entry_names_the_person_the_checker_names(at_decide, answer):
    assert answer() == STORED
    [entry] = at_decide.of(Answered)
    assert entry.by == WHO_ANSWERED


def test_rule_7_the_token_is_the_tie_not_the_requests_actor(at_decide, arrival):
    """The request names one login, the checker another: the client's checked token answers."""
    [request] = at_decide.of(Requested)
    other = Actor(ActorKind.PERSON_AT_THE_CLIENT, "another-login-of-the-client")
    assert other != request.by
    says = Says(TokenAnswer(Checked.WHO_IT_IS, actor=other))
    assert add_an_answer(at_decide.record, says, arrival()) == STORED
    [entry] = at_decide.of(Answered)
    assert entry.by == other
