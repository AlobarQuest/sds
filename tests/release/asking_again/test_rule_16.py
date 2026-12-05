"""Rule 16 for the write's tries: a person's word that the write couldn't check is never asked
again. SDS doesn't take a person's word about a merge."""

from sds.orchestrator.actors import Actor, ActorKind
from sds.release.stage import NotByTheModuleError
from tests.release.conftest import ANSWERS, AtRelease, put_reply

PERSON = Actor(ActorKind.WARDEN, "the Warden")


def test_rule_16_a_persons_couldnt_check_is_never_asked_again():
    by_hand = put_reply(ANSWERS["couldn't check"], by=PERSON)
    AtRelease().reply(by_hand, stood_in_for="github").raised(NotByTheModuleError)
