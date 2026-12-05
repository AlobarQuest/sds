"""The login check names only the kind of person its path accepts (D-128).

The Warden signs in with a login token too, so a checker can name the Warden. A path that a person
at the client reaches answers couldn't check for one that does, and the Warden's path answers
couldn't check for one that names a person at the client: never a refusal, and never a pass.
"""

import secrets

import pytest

from sds.identity_and_secrets.login_tokens import Checked, TokenAnswer
from sds.identity_and_secrets.values import SecretValue
from sds.intake.answers import IntakeAnswer, Taken
from sds.intake.keeping import who_asked
from sds.orchestrator.actors import PEOPLE, Actor, ActorKind

THE_CLIENT = Actor(ActorKind.PERSON_AT_THE_CLIENT, "a-login-the-test-makes-up")
THE_WARDEN = Actor(ActorKind.WARDEN, "a-warden-the-test-makes-up")
NAMED = {ActorKind.PERSON_AT_THE_CLIENT: THE_CLIENT, ActorKind.WARDEN: THE_WARDEN}


class Names:
    def __init__(self, actor):
        self.actor = actor

    def check(self, token):
        return TokenAnswer(Checked.WHO_IT_IS, actor=self.actor)


@pytest.fixture
def token():
    """Made when the test runs, so no file holds it."""
    return SecretValue(f"made-up-{secrets.token_hex(16)}")


@pytest.mark.parametrize("kind", PEOPLE)
def test_the_person_the_path_expects_is_who_asked(token, kind):
    assert who_asked(Names(NAMED[kind]), token, expects=kind) == NAMED[kind]


@pytest.mark.parametrize(
    ("expects", "named"),
    [(ActorKind.PERSON_AT_THE_CLIENT, THE_WARDEN), (ActorKind.WARDEN, THE_CLIENT)],
)
def test_a_person_the_path_doesnt_accept_is_couldnt_check(token, expects, named):
    answer = who_asked(Names(named), token, expects=expects)
    assert type(answer) is IntakeAnswer
    assert answer.taken is Taken.COULDNT_CHECK
    assert answer.reason == "the login check named someone this path doesn't accept"
    assert named.name not in answer.reason


@pytest.mark.parametrize("kind", [kind for kind in ActorKind if kind not in PEOPLE])
def test_a_path_expects_a_person(token, kind):
    with pytest.raises(ValueError, match="a person"):
        who_asked(Names(THE_CLIENT), token, expects=kind)
