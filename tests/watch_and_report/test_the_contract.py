"""The stage contract at Watch and report: a module may delete this work's round branches, and no
other branch."""

from dataclasses import replace

from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stage_contract import Returned, contract_problems
from sds.orchestrator.stages import Stage
from tests.watch_and_report.conftest import (
    COMMIT,
    DEPLOYS,
    OTHER_WORK,
    AtWatch,
    branch,
    called,
    station,
)

ACTS_ON_OTHERS = "its module may act on something the work doesn't name"


def test_the_contract_accepts_the_delete_of_this_works_round_branch():
    at = AtWatch()

    assert contract_problems(at.given(), at.run()) == ()


def test_the_contract_refuses_the_delete_of_any_other_branch():
    at = AtWatch()
    call = ModuleCall(
        name="delete another branch",
        ask="made-up",
        module="github",
        may_act_on=(branch(1, OTHER_WORK),),
        may_delete=(branch(1, OTHER_WORK),),
    )

    problems = contract_problems(at.given(), Returned(Outcome.CALL, "-", call=call))

    assert ACTS_ON_OTHERS in problems


def test_only_watch_and_report_names_the_round_branches():
    given = AtWatch().given()

    assert branch(1) in given.named()
    assert branch(1) not in replace(given, stage=Stage.RELEASE).named()


def test_the_contract_accepts_each_call_and_the_done_line():
    at = AtWatch(deployed=True, part=DEPLOYS)
    script = station(reads=[COMMIT])
    while (returned := at.run()).outcome is Outcome.CALL:
        assert contract_problems(at.given(), returned) == ()
        call = called(returned)
        at.reply(call.name, script(call))

    assert returned.outcome is Outcome.DONE
    assert contract_problems(at.given(), returned) == ()


def test_the_contract_accepts_the_nothing_was_needed_line():
    at = AtWatch(made=[None], released=None)

    assert contract_problems(at.given(), at.run()) == ()
