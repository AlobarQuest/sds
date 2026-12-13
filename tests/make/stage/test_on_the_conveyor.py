"""Make's stage on the conveyor: each call placed with its module and answered through its
contract, in order, through Make's done line, with the `Made` by the GitHub module itself and
Verify's step after it; a refused removal adds the `LaunchLeft` entry, by the instance, beside the
done line, and the work goes on to Verify; a stuck answer adds one stuck entry, by the
instance, naming the reply that holds why, which the contract checks accept; and the Warden's retry
of it starts launch two."""

from sds.identity_and_secrets import launch_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.make.errors import CouldntCheckError
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.toolchain import spec_form_call
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import LaunchLeft, Made, Outcome, Retried, StageLine, Stuck, WhyLeft
from sds.orchestrator.stages import Stage
from tests.make.stage.conftest import (
    CANDIDATE,
    CLOSE,
    HEAD_READ,
    INSTALL,
    REMOVE,
    REMOVE_ANSWERS,
    RUN_ANSWERS,
    SPEC_FORM,
    START_CALL,
    WRITE,
    after_retry,
    try_of,
)

CHAIN = [(HEAD_READ, GITHUB), (SPEC_FORM, spec_form_call.MODULE)]
CHAIN += [(START_CALL, SECRET_STORE), (INSTALL, SECRET_STORE)]
AFTER = [(CLOSE, SECRET_STORE), (WRITE, GITHUB)]
DONE = f"Make made the candidate {CANDIDATE.commit}, on the base {CANDIDATE.base}, and the launch "
DONE += "was removed"


def test_each_call_is_placed_in_order_with_its_module(making):
    making.to_make()
    making.asked_and_replied(4)
    assert [(called.name, called.call.module) for called in making.calls()] == CHAIN
    assert [replied.call_name for replied in making.replies()] == [name for name, _ in CHAIN]


def test_a_finished_install_goes_on_to_makes_done_line_with_the_modules_made(making):
    flow = making.to_make()
    making.asked_and_replied(6)
    assert [(called.name, called.call.module) for called in making.calls()] == CHAIN + AFTER
    assert flow.step().kind is StepKind.RAN
    [made] = flow.of(Made)
    assert (made.stage, made.round, made.by, made.candidate) == (
        Stage.MAKE,
        1,
        flow.module_actor,
        CANDIDATE,
    )
    making.asked_and_replied(1)
    assert making.calls()[-1].call.module == SECRET_STORE
    flow.step()
    [line] = [line for line in flow.of(StageLine) if line.stage is Stage.MAKE]
    assert (line.outcome, line.line, line.by) == (Outcome.DONE, DONE, flow.instance)
    while flow.visits()[-1][0] is Stage.MAKE:
        flow.step()
    assert flow.visits()[-1] == (Stage.VERIFY, 1)
    assert flow.step().kind is StepKind.RAN
    assert len(flow.stages[Stage.VERIFY].given) == 1


def test_a_failed_install_adds_one_stuck_entry_naming_its_reply(making):
    flow = making.to_make()
    making.runs = {INSTALL: RUN_ANSWERS["failed"]}
    making.asked_and_replied(4)
    step = flow.step()
    [stuck] = flow.of(Stuck)
    assert (stuck.stage, stuck.round, stuck.call_name, stuck.by) == (
        Stage.MAKE,
        1,
        INSTALL,
        flow.instance,
    )
    assert (step.kind, step.alert) == (StepKind.STUCK, True)
    assert [line for line in flow.of(StageLine) if line.stage is Stage.MAKE] == []


def test_a_head_read_that_couldnt_check_each_try_raises_and_adds_nothing(making):
    making.to_make()
    making.heads = {try_of(HEAD_READ, number): None for number in (1, 2, 3)}
    making.asked_and_replied(3)
    assert [called.name for called in making.calls()] == [try_of(HEAD_READ, n) for n in (1, 2, 3)]
    making.raised(CouldntCheckError)


def test_the_wardens_retry_of_a_stuck_install_starts_launch_two(making):
    flow = making.to_make()
    making.runs = {INSTALL: RUN_ANSWERS["failed"]}
    making.asked_and_replied(4)
    assert flow.step().kind is StepKind.STUCK
    flow.record.add(
        Retried(
            work=flow.work,
            stage=Stage.MAKE,
            round=1,
            by=flow.warden,
            at=flow.now,
            call_name=INSTALL,
        )
    )
    assert flow.step().kind is StepKind.RAN
    called = making.calls()[-1]
    assert called.name == after_retry(START_CALL, 1)
    assert launch_call.start_asked(called.call.ask).number == 2


def test_a_refused_removal_records_the_launch_left_and_the_work_goes_on_to_verify(making):
    flow = making.to_make()
    making.removes = {REMOVE: REMOVE_ANSWERS["refused"]}
    making.asked_and_replied(6)
    assert flow.step().kind is StepKind.RAN
    making.asked_and_replied(1)
    step = flow.step()
    assert (step.kind, step.alert) == (StepKind.RAN, False)
    [left] = flow.of(LaunchLeft)
    assert (left.stage, left.round, left.by, left.why) == (
        Stage.MAKE,
        1,
        flow.instance,
        WhyLeft.REFUSED,
    )
    [line] = [line for line in flow.of(StageLine) if line.stage is Stage.MAKE]
    assert line.line.endswith("the launch was left for the landlord's time limit")
    assert flow.step().kind is StepKind.MOVED
    assert flow.visits()[-1] == (Stage.VERIFY, 1)
    assert flow.step().kind is StepKind.RAN
    assert len(flow.stages[Stage.VERIFY].given) == 1
