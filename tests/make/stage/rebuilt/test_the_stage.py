"""Make's stage for a dependency update in round 2, rebuilt because the default branch moved.

Round 1's replies don't answer round 2: Make reads the head again, and asks each call in round 2 on
the new head, under the call's own name. The round's write names round 2's branch and message, and
nothing names round 1's branch, which is never moved by force (D-141). A written commit gives the
`Made` on the new head, and then Make's done line. An install that changes nothing ends the work
quietly when the new head's lock file holds exactly the approved version, and is stuck on the lock
read otherwise (D-165). Make for an update calls no model (rule 37).
"""

import pytest

from sds.identity_and_secrets import launch_call, launch_run_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.make.candidate import Candidate
from sds.make.stuck import LOCK_STUCK_LINE
from sds.modules.github import head_call, round_write_call
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.toolchain import spec_form_call
from sds.orchestrator import stage_contract
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Outcome
from sds.orchestrator.kind_of_work import WHY_MAKE_ENDS_THE_WORK, WhyMakeEndsTheWork
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_contract import Returned, contract_problems
from sds.orchestrator.stages import Stage
from tests.make.stage.conftest import (
    CLOSE,
    DEPENDENCY,
    HEAD,
    HEAD_READ,
    INSTALL,
    LAUNCH,
    LOCK,
    LOCK_ANSWERS,
    REMOVE,
    REMOVE_ANSWERS,
    SPEC_FORM,
    START_CALL,
    WORK,
    WORK_NAME,
    WRITE,
    lock_ask,
    lock_reply,
    rebuilt_round_2,
    remove_reply,
    round_asked,
    run_asked,
    start_asked,
    try_of,
)
from tests.make.stage.rebuilt.conftest import (
    NEW_COMMIT,
    NEW_HEAD,
    ROUND_1_BRANCH,
    ROUND_2_BRANCH,
    WRITTEN,
)

# Each of Make's calls in round 2, and its ask, on the new head.
ASKS = [
    (HEAD_READ, GITHUB, head_call.ask_no_commit()),
    (SPEC_FORM, spec_form_call.MODULE, spec_form_call.ask(DEPENDENCY.name, NEW_HEAD)),
    (START_CALL, SECRET_STORE, launch_call.start_ask(start_asked(head=NEW_HEAD, round=2))),
    (INSTALL, SECRET_STORE, launch_run_call.run_ask(run_asked())),
    (CLOSE, SECRET_STORE, launch_run_call.close_ask(LAUNCH)),
    (WRITE, GITHUB, round_write_call.ask(round_asked(base=NEW_HEAD, round=2))),
]
REMOVE_ASK = (REMOVE, SECRET_STORE, launch_call.remove_ask(LAUNCH))
LOCK_ASK = (LOCK, GITHUB, lock_ask(NEW_HEAD))
FACT = (WHY_MAKE_ENDS_THE_WORK.said(WhyMakeEndsTheWork.ALREADY_AT_THE_APPROVED_VERSION),)


# Each step through round 2 that ends on one of Make's calls, in order, from a record with nothing
# asked yet in round 2: through the round's write and the launch's removal, or through the write
# that found nothing to write, the lock read, and the removal.
MADE_STEPS = [
    lambda at: at,
    lambda at: at.to_the_spec_form(),
    lambda at: at.to_the_start(),
    lambda at: at.to_the_install(),
    lambda at: at.to_the_close(),
    lambda at: at.to_the_write(),
    lambda at: at.made(WRITTEN),
]
QUIET_STEPS = [
    lambda at: at.nothing_to_write(),
    lambda at: at.already_there(),
]


def asked(at):
    """The call the stage gives back, as its name, its module, and its ask."""
    call = at.call()
    return (call.name, call.module, call.ask)


def calls(steps):
    """The call the stage gives back after each of `steps`, each from its own record."""
    return [step(rebuilt_round_2(NEW_HEAD)).call() for step in steps]


def test_round_2_is_the_rebuilt_round(rebuilt):
    place = where_it_stands(WORK, rebuilt.entries())
    assert place is not None
    assert (place.stage, place.round, place.rebuilt_rounds) == (Stage.MAKE, 2, (2,))


def test_round_1s_head_reply_doesnt_answer_round_2(rebuilt):
    assert HEAD_READ in [entry.call_name for entry in rebuilt.given().replies()]
    assert asked(rebuilt) == ASKS[0]


def test_each_call_in_round_2_is_asked_by_its_own_name_on_the_new_head():
    made = [(call.name, call.module, call.ask) for call in calls(MADE_STEPS)]
    assert made == [*ASKS, REMOVE_ASK]


def test_each_call_in_the_quiet_end_is_asked_by_its_own_name_on_the_new_head():
    quiet = [(call.name, call.module, call.ask) for call in calls(QUIET_STEPS)]
    assert quiet == [LOCK_ASK, REMOVE_ASK]


def test_no_ask_in_round_2_names_round_1s_base_or_branch():
    asks = [call.ask for call in calls(MADE_STEPS + QUIET_STEPS)]
    assert all(HEAD not in ask and ROUND_1_BRANCH not in ask for ask in asks)


def test_the_rounds_write_names_round_2_and_its_message(rebuilt):
    write = round_write_call.asked(rebuilt.to_the_write().call().ask)
    assert (write.work, write.round, write.base, write.message) == (
        WORK_NAME,
        2,
        NEW_HEAD,
        "SDS's update for work-1, round 2",
    )


def test_a_write_reply_naming_round_1s_branch_isnt_read_in_round_2():
    data = rebuilt_round_2(NEW_HEAD).write_reply(WRITTEN)
    assert ROUND_2_BRANCH in data
    on_round_2 = rebuilt_round_2(NEW_HEAD).to_the_write().reply(WRITE, data)
    assert on_round_2.run().outcome is Outcome.MADE
    swapped = data.replace(ROUND_2_BRANCH, ROUND_1_BRANCH)
    on_round_1 = rebuilt_round_2(NEW_HEAD).to_the_write().reply(WRITE, swapped)
    assert on_round_1.call().name == try_of(WRITE, 2)


def test_a_written_commit_gives_made_on_the_new_head(rebuilt):
    at = rebuilt.to_the_write().reply(WRITE, rebuilt.write_reply(WRITTEN))
    returned = at.run()
    candidate = Candidate(commit=NEW_COMMIT, base=NEW_HEAD)
    assert returned.outcome is Outcome.MADE
    assert returned.made == stage_contract.Making(reply=WRITE, candidate=candidate)
    assert contract_problems(at.given(), returned) == ()


def test_once_the_launch_is_removed_make_is_done_on_the_new_head(rebuilt):
    at = rebuilt.made(WRITTEN).reply(REMOVE, remove_reply())
    returned = at.run()
    line = f"Make made the candidate {NEW_COMMIT}, on the base {NEW_HEAD}, and the launch was "
    assert (returned.outcome, returned.line) == (Outcome.DONE, line + "removed")
    assert contract_problems(at.given(), returned) == ()


@pytest.mark.parametrize("answer", ["removed", "already gone"])
def test_the_approved_version_at_the_new_head_ends_the_work_quietly(rebuilt, answer):
    at = rebuilt.already_there().reply(REMOVE, remove_reply(REMOVE_ANSWERS[answer]))
    returned = at.run()
    said = (
        "the install changed nothing, since the dependency was already at the approved version at "
        f"the base {NEW_HEAD}, and the launch was {answer}"
    )
    assert returned == Returned(Outcome.NOTHING_NEEDED, said, facts=FACT)
    assert contract_problems(at.given(), returned) == ()


def test_another_version_at_the_new_head_is_stuck_on_the_lock_read(rebuilt):
    at = rebuilt.nothing_to_write().lock(lock_reply(LOCK_ANSWERS["another version"], NEW_HEAD))
    returned = at.run()
    assert returned == Returned(Outcome.STUCK, LOCK_STUCK_LINE, stuck_on=LOCK)
    assert contract_problems(at.given(), returned) == ()


def test_round_2_places_no_model_call():
    placed = calls(MADE_STEPS + QUIET_STEPS)
    assert [type(call) for call in placed] == [ModuleCall] * len(placed)
