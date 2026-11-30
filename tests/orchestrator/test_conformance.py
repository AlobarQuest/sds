"""The conformance check: a stage that meets the contract, and one broken stage for each point."""

from dataclasses import replace
from typing import Any

import pytest

from sds.checks.result import Answer
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import Call, EntryKey, ModelCall, ModuleCall, PersonCall
from sds.orchestrator.conformance import check_stage
from sds.orchestrator.entries import Called, Outcome
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage


@pytest.fixture
def givens(flow):
    """What Make is given in a flow with a call that was answered: before it, and after it."""
    flow.stages[Stage.PROPOSE].script = lambda given: Returned(
        Outcome.DONE, "a proposal", names=("app", "database")
    )
    flow.stages[Stage.MAKE].calls_then_done(ModuleCall(name="build", ask="?", module="module-1"))
    flow.run_to(Stage.VERIFY)
    return list(flow.stages[Stage.MAKE].given)


class Make:
    stage = Stage.MAKE

    def __init__(self, returned):
        self.returned = returned

    def run(self, given):
        return self.returned


DONE = Returned(Outcome.DONE, "it was made")
ACT = ModuleCall(
    name="act", ask="?", module="module-1", may_act_on=("app", "database"), may_delete=("app",)
)


def calling(call):
    return Returned(Outcome.CALL, "a station is called", call=call)


@pytest.mark.parametrize(
    "returned",
    [
        DONE,
        replace(DONE, facts=(("fingerprint", "abc"), ("note", ""))),
        Returned(Outcome.NOTHING_NEEDED, "nothing was needed"),
        Returned(Outcome.FAILED, "it can't be made"),
        calling(ACT),
        calling(ModelCall(name="write", ask="?")),
        calling(PersonCall(name="ask", ask="?", of=ActorKind.WARDEN)),
    ],
)
def test_a_stage_that_meets_the_contract_is_passed(givens, returned):
    result = check_stage(Make(returned), givens)
    assert (result.answer, result.examined) == (Answer.PASSED, "2 givens")
    assert result.check == "Make meets the contract"


def test_a_stage_that_reads_its_replies_is_passed(flow, givens):
    assert check_stage(flow.stages[Stage.MAKE], givens).answer is Answer.PASSED


def test_a_stage_that_passes_on_a_reply_is_passed(givens):
    call = replace(ACT, passes=(givens[1].replies()[0].key,))
    assert check_stage(Make(calling(call)), givens[1:]).answer is Answer.PASSED


BROKEN: list[tuple[str, Any]] = [
    ("one outcome", None),
    ("one outcome", Outcome.DONE),
    ("one outcome", Stage.VERIFY),
    ("one outcome", (DONE, Stage.VERIFY)),
    ("isn't one of the contract's", replace(DONE, outcome="done")),
    ("isn't one of the contract's", replace(DONE, outcome=Stage.VERIFY)),
    ("no line", replace(DONE, line="")),
    ("no line", Returned(Outcome.NOTHING_NEEDED, " ")),
    ("no line", replace(DONE, line=None)),
    ("can't add to what the work names", replace(DONE, names=("app",))),
    ("names aren't a list", replace(DONE, names="app")),
    ("facts aren't", replace(DONE, facts=(("fingerprint",),))),
    ("facts aren't", replace(DONE, facts={"fingerprint": "abc"})),
    ("facts aren't", replace(DONE, facts=(("", "abc"),))),
    ("facts aren't", replace(DONE, facts=(("fingerprint", 1),))),
    ("facts with a call", replace(calling(ACT), facts=(("fingerprint", "abc"),))),
    ("a call with an outcome that ends", replace(DONE, call=ACT)),
    ("gave back no call", calling(None)),
    ("gave back no call", calling("module-1")),
    ("gave back no call", calling(Call(name="act", ask="?"))),
    ("has no name", calling(replace(ACT, name=""))),
    ("has no name", calling(replace(ACT, ask=" "))),
    ("already made", calling(replace(ACT, name="build"))),
    (
        "isn't in the record",
        calling(replace(ACT, passes=(EntryKey("Replied", "work-1", Stage.MAKE, 1, "other"),))),
    ),
    ("isn't a list of replies", calling(replace(ACT, passes="build"))),
    ("isn't a list of replies", calling(replace(ACT, passes=(["build"],)))),
    ("isn't a person", calling(PersonCall(name="ask", ask="?", of=ActorKind.MODEL))),
    ("isn't a person", calling(replace(PersonCall(name="a", ask="?", of=ActorKind.WARDEN), of=[]))),
    ("names no module", calling(replace(ACT, module=""))),
    ("isn't a list of names", calling(replace(ACT, may_act_on="app"))),
    ("isn't a list of names", calling(replace(ACT, may_delete=["app"]))),
    ("the work doesn't name", calling(replace(ACT, may_act_on=("app", "other")))),
    ("may not act on", calling(replace(ACT, may_act_on=("database",)))),
]


@pytest.mark.parametrize(("point", "returned"), BROKEN)
def test_a_stage_that_breaks_a_point_is_failed_and_the_point_named(givens, point, returned):
    result = check_stage(Make(returned), givens)
    assert result.answer is Answer.FAILED
    assert point in result.reason


@pytest.mark.parametrize(("point", "returned"), BROKEN)
def test_the_conveyor_refuses_what_the_check_fails(flow, givens, point, returned):
    kinds = [(entry.key.kind, entry.stage) for entry in flow.record.kept]
    flow.record.kept = flow.record.kept[: kinds.index(("StageLine", Stage.MAKE))]
    flow.stages[Stage.MAKE] = Make(returned)
    step = flow.step()
    assert step.alert
    assert point in step.reason


def test_a_stage_that_names_something_with_a_call_is_failed(givens):
    class Propose(Make):
        stage = Stage.PROPOSE

    here = [replace(given, stage=Stage.PROPOSE) for given in givens]
    stage = Propose(replace(calling(ACT), names=("app",)))
    result = check_stage(stage, here)
    assert result.answer is Answer.FAILED
    assert "named something with a call" in result.reason


def test_a_stage_that_gives_back_something_else_the_second_time_is_failed(givens):
    class Changes(Make):
        runs = 0

        def run(self, given):
            self.runs += 1
            return replace(DONE, line=f"run {self.runs}")

    result = check_stage(Changes(DONE), givens)
    assert result.answer is Answer.FAILED
    assert "something else for the same given" in result.reason


@pytest.mark.parametrize("name", [None, "Make", "Merge"])
def test_a_stage_that_does_not_say_which_stage_it_is_is_failed(givens, name):
    stage = Make(DONE)
    stage.stage = name
    result = check_stage(stage, givens)
    assert result.answer is Answer.FAILED
    assert "which stage" in result.reason


def test_a_stage_that_raises_could_not_be_checked(givens):
    class Raises(Make):
        def run(self, given):
            raise OSError("why")

    result = check_stage(Raises(DONE), givens)
    assert result.answer is Answer.COULDNT_CHECK
    assert "OSError: why" in result.reason


def test_a_stage_with_nothing_to_be_given_could_not_be_checked():
    assert check_stage(Make(DONE), []).answer is Answer.COULDNT_CHECK


def test_a_given_for_another_stage_could_not_check_it(givens):
    others = [*givens, Given("work-1", Stage.VERIFY, 1, ())]
    result = check_stage(Make(DONE), others)
    assert result.answer is Answer.COULDNT_CHECK
    assert "Verify" in result.reason


def test_a_call_in_the_record_is_known_by_its_round(givens):
    assert any(isinstance(entry, Called) for entry in givens[1].entries)
    again = replace(givens[1], round=2)
    assert check_stage(Make(calling(replace(ACT, name="build"))), [again]).answer is Answer.PASSED
