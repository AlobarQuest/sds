"""Rule 27 for Verify's tries: round 1's tries never count in round 2, which asks for its own
candidate from its first try, and has all its tries to use."""

from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.files_changed_call import ASKED, ask, reply
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from sds.verify import touched_files
from tests.orchestrator.verify.asking_again.conftest import COULDNT_READ
from tests.orchestrator.verify.conftest import OFF_FILE, ROUND_2_BASE, ROUND_2_COMMIT, candidate

SECOND = candidate(ROUND_2_COMMIT, ROUND_2_BASE)
ROUND_2_COULDNT_READ = reply(
    ROUND_2_BASE, ROUND_2_COMMIT, GitHubAnswer(ASKED, Read.COULDNT_CHECK, reason="made up")
)


def test_rule_27_round_1s_tries_never_count_in_round_2(asking):
    flow = asking.flow
    asking.paths = frozenset({OFF_FILE})
    asking.read_by_try = {1: COULDNT_READ}
    asking.to_the_check()
    flow.step()
    flow.step()
    assert asking.outcome() is Outcome.FAILED
    flow.run_to(Stage.MAKE)
    flow.record.add(asking.made(SECOND, round=2))
    asking.read_by_try, asking.read = {}, ROUND_2_COULDNT_READ
    flow.run_to(Stage.VERIFY)
    for _ in range(4):
        flow.step()
    asking.through_the_tries()
    assert touched_files.CHECK in str(asking.raised())
    asks = [(called.round, called.call.ask) for called in asking.files_calls()]
    assert [each for each in asks if each[0] == 1] != []
    round_2 = [(2, ask(ROUND_2_BASE, ROUND_2_COMMIT))] * TRIES
    assert [each for each in asks if each[0] == 2] == round_2
