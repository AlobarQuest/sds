"""Make's stage after an install that finished with exit code 0: the launch's network is closed,
the round's commit is written from the launch at the head Make read, and the stage gives back
`MADE`, resting on the write's reply. On the next run, with the round's candidate in the record,
the launch is removed and Make gives its done line. A removal refused, or couldn't check in every
try, gives the done line too, saying the launch was left for the landlord's time limit, and says
why in fixed words for the record's entry (D-165). An install that changed nothing is
`tests/make/stage/nothing_changed`'s."""

from dataclasses import replace

import pytest

from sds.identity_and_secrets import launch_call, launch_run_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.members_and_directives.footprint import Migrations
from sds.modules.github import round_write_call
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.orchestrator import stage_contract
from sds.orchestrator.entries import Outcome, WhyLeft
from sds.orchestrator.stage_contract import contract_problems
from sds.propose.what_it_may_touch import ItemKind
from tests.make.stage.conftest import (
    CANDIDATE,
    CLOSE,
    COMMIT,
    HEAD,
    LAUNCH,
    MARKED_PATH,
    MEMBER,
    MESSAGE,
    PART,
    REMOVE,
    REMOVE_ANSWERS,
    WRITE,
    WRITE_ANSWERS,
    remove_reply,
    round_asked,
    try_of,
    write_reply,
)

REMOVED = f"Make made the candidate {COMMIT}, on the base {HEAD}, and the launch was removed"
ALREADY_GONE = (
    f"Make made the candidate {COMMIT}, on the base {HEAD}, and the launch was already gone"
)
LEFT = (
    f"Make made the candidate {COMMIT}, on the base {HEAD}, and the launch was left for the "
    "landlord's time limit"
)


def test_after_a_finished_install_it_closes_the_launchs_network(at_make):
    call = at_make.to_the_close().call()
    asked = launch_run_call.close_ask(LAUNCH)
    assert (call.name, call.module, call.ask) == (CLOSE, SECRET_STORE, asked)
    assert (call.may_act_on, call.may_delete) == ((MEMBER,), ())


def test_after_the_close_it_writes_the_rounds_commit_from_the_launch_at_the_head(at_make):
    call = at_make.to_the_write().call()
    asked = round_write_call.ask(round_asked())
    assert (call.name, call.module, call.ask) == (WRITE, GITHUB, asked)
    assert (call.may_act_on, call.may_delete) == ((MEMBER,), ())


def test_the_commits_message_is_fixed_words_with_the_work_and_the_round(at_make):
    asked = round_write_call.asked(at_make.to_the_write().call().ask)
    assert (asked.message, asked.base) == (MESSAGE, HEAD)


@pytest.mark.parametrize("answer", ["written", "already there"])
def test_a_written_round_gives_back_made_resting_on_the_writes_reply(at_make, answer):
    at = at_make.to_the_write().reply(WRITE, write_reply(WRITE_ANSWERS[answer]))
    returned = at.run()
    assert returned.outcome is Outcome.MADE
    assert returned.made == stage_contract.Making(reply=WRITE, candidate=CANDIDATE)
    assert (returned.call, returned.stuck_on) == (None, None)
    assert contract_problems(at.given(), returned) == ()


def test_made_rests_on_the_try_whose_reply_holds_the_commit(at_make):
    at = at_make.to_the_write().reply(WRITE, write_reply(WRITE_ANSWERS["couldn't check"]))
    at.reply(try_of(WRITE, 2), write_reply())
    assert at.run().made == stage_contract.Making(reply=try_of(WRITE, 2), candidate=CANDIDATE)


def test_with_the_rounds_candidate_recorded_it_removes_the_launch(at_make):
    call = at_make.made().call()
    asked = launch_call.remove_ask(LAUNCH)
    assert (call.name, call.module, call.ask) == (REMOVE, SECRET_STORE, asked)
    assert (call.may_act_on, call.may_delete) == ((MEMBER, LAUNCH), (LAUNCH,))


@pytest.mark.parametrize(("answer", "line"), [("removed", REMOVED), ("already gone", ALREADY_GONE)])
def test_once_the_launch_is_removed_make_is_done(at_make, answer, line):
    at = at_make.made().reply(REMOVE, remove_reply(REMOVE_ANSWERS[answer]))
    returned = at.run()
    assert (returned.outcome, returned.line) == (Outcome.DONE, line)
    assert contract_problems(at.given(), returned) == ()


def test_a_refused_remove_gives_the_done_line_and_says_the_launch_was_left(at_make):
    at = at_make.made().reply(REMOVE, remove_reply(REMOVE_ANSWERS["refused"]))
    returned = at.run()
    assert (returned.outcome, returned.line, returned.left) == (
        Outcome.DONE,
        LEFT,
        WhyLeft.REFUSED,
    )
    assert contract_problems(at.given(), returned) == ()


def test_a_remove_that_couldnt_check_each_try_gives_the_done_line_and_says_the_launch_was_left(
    at_make,
):
    at = at_make.made()
    for number in (1, 2, 3):
        assert at.call().name == try_of(REMOVE, number)
        at.reply(try_of(REMOVE, number), remove_reply(REMOVE_ANSWERS["couldn't check"]))
    returned = at.run()
    assert (returned.outcome, returned.line, returned.left) == (
        Outcome.DONE,
        LEFT,
        WhyLeft.COULDNT_CHECK,
    )
    assert contract_problems(at.given(), returned) == ()


@pytest.mark.parametrize("answer", ["removed", "already gone"])
def test_a_removed_or_gone_launch_says_nothing_was_left(at_make, answer):
    at = at_make.made().reply(REMOVE, remove_reply(REMOVE_ANSWERS[answer]))
    assert at.run().left is None


def test_a_remove_after_a_couldnt_check_try_is_read(at_make):
    at = at_make.made().reply(REMOVE, remove_reply(REMOVE_ANSWERS["couldn't check"]))
    at.reply(try_of(REMOVE, 2), remove_reply())
    assert at.run() == stage_contract.Returned(Outcome.DONE, REMOVED)


def test_a_written_round_that_changes_a_migration_states_its_databases(at_make):
    folder = MARKED_PATH.rsplit("/", 1)[0]
    at_make.part = replace(PART, migrations=Migrations("migrate", folder, ("db-resource-1",)))
    at = at_make.to_the_write().reply(WRITE, write_reply(WRITE_ANSWERS["written"]))
    returned = at.run()
    assert returned.made is not None
    assert returned.made.candidate.statement == ((ItemKind.DATABASE, "db-resource-1"),)
