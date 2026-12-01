"""Rule 11, the login token's part: the record names who acted.

Who it is names a person at the client, by the instance's one login. Refused and couldn't check
name no one, so nothing can be recorded as anyone's from them.
"""

from sds.identity_and_secrets.login_tokens import Checked
from sds.identity_and_secrets.outbound import Reply
from sds.orchestrator.actors import Actor, ActorKind
from tests.identity_and_secrets.conftest import LOGIN


def test_rule_11_who_it_is_names_a_person_at_the_client_by_the_login(checker, login_service):
    answer = checker.check(login_service.token())
    assert answer.actor == Actor(ActorKind.PERSON_AT_THE_CLIENT, LOGIN)


def test_rule_11_a_refusal_names_no_one(checker, login_service):
    answer = checker.check(login_service.token(login_service.claims(aud="another-client")))
    assert answer.answer is Checked.REFUSED
    assert answer.actor is None


def test_rule_11_couldnt_check_names_no_one(checker, login_service, keys_sender):
    keys_sender.reply = Reply(500, b"")
    answer = checker.check(login_service.token())
    assert answer.answer is Checked.COULDNT_CHECK
    assert answer.actor is None
