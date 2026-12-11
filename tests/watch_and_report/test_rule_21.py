"""Rule 21: work never waits silently, and a retry is always safe. A step run again before a reply
gives the same call; after the reply, it asks nothing new. The module's own couldn't check is asked
again up to `this_round.TRIES` tries, and then couldn't check is raised, never a done line (build
quality 2)."""

from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_deleter import asked_to_delete
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import TRIES, try_name
from sds.watch_and_report.calls import CouldntCheckError
from sds.watch_and_report.read_again import READ
from tests.watch_and_report.conftest import (
    COMMIT,
    DEPLOYS,
    AtWatch,
    branch,
    called,
    delete_reply,
    read_reply,
)


def test_rule_21_a_step_run_again_before_the_reply_gives_the_same_call():
    at = AtWatch()

    assert at.run() == at.run()


def test_rule_21_after_the_reply_in_the_round_nothing_new_is_asked():
    at = AtWatch()
    name = asked_to_delete(branch(1), COMMIT)
    at.reply(name, delete_reply(branch(1), COMMIT, BranchDelete.DELETED))

    returned = at.run()

    assert returned.outcome is Outcome.DONE
    assert returned.call is None


def test_rule_21_the_delete_is_asked_again_up_to_the_tries_then_couldnt_check_is_raised():
    at = AtWatch()
    name = asked_to_delete(branch(1), COMMIT)
    asked = []
    for _ in range(TRIES):
        call = called(at.run())
        asked.append(call.name)
        at.reply(call.name, delete_reply(branch(1), COMMIT, BranchDelete.COULDNT_CHECK))

    assert asked == [try_name(name, number) for number in range(1, TRIES + 1)]
    at.raised(CouldntCheckError)


def test_rule_21_the_read_is_asked_again_up_to_the_tries_then_couldnt_check_is_raised():
    at = AtWatch(deployed=True, part=DEPLOYS)
    deleted = delete_reply(branch(1), COMMIT, BranchDelete.DELETED)
    at.reply(asked_to_delete(branch(1), COMMIT), deleted)
    asked = []
    for _ in range(TRIES):
        call = called(at.run())
        asked.append(call.name)
        at.reply(call.name, read_reply(None))

    assert asked == [try_name(READ, number) for number in range(1, TRIES + 1)]
    at.raised(CouldntCheckError)
