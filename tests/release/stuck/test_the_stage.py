"""GitHub's own refusal of the write gives the work out as stuck (D-127), naming the call whose
reply holds the refusal: the first try's, or a later try's after the module couldn't check."""

from sds.modules.github.write_answers import Why
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import try_name
from sds.release.stage import PUT
from tests.release.conftest import ANSWERS, AtRelease, put_reply

REFUSED = put_reply(ANSWERS[f"refused: {Why.GITHUB.name}"])
COULDNT = put_reply(ANSWERS["couldn't check"])


def test_githubs_own_refusal_gives_stuck_naming_the_writes_call():
    returned = AtRelease().reply(REFUSED).run()
    assert (returned.outcome, returned.stuck_on) == (Outcome.STUCK, PUT)
    assert (returned.call, returned.names, returned.facts) == (None, (), ())


def test_a_later_tries_refusal_names_the_later_call():
    at = AtRelease().reply(COULDNT).reply(REFUSED, name=try_name(PUT, 2))
    assert at.run().stuck_on == try_name(PUT, 2)


def test_the_same_given_gives_the_same_stuck():
    at = AtRelease().reply(REFUSED)
    assert at.run() == at.run()
