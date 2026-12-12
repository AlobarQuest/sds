"""The write asked again on the conveyor: each try asks what the first asked, and a second try's
already there, after a merge that landed, is read as today: with the footprint reader taken away
once the write's reply is in, the step is refused."""

from sds.orchestrator.conveyor import NO_RELEASE_PARTS, StepKind
from sds.orchestrator.this_round import TRIES, try_name
from sds.release.stage import PUT
from tests.release.conftest import ANSWERS


def test_a_second_tries_ask_is_the_firsts(releasing):
    releasing.answer_by_try = {1: ANSWERS["couldn't check"]}
    flow = releasing.to_the_reply()
    assert flow.step().kind is StepKind.RAN
    first, second = releasing.calls()
    assert (first.name, second.name) == (PUT, try_name(PUT, 2))
    assert first.call.ask == second.call.ask
    assert (first.call.module, first.call.may_act_on, first.call.may_delete) == (
        second.call.module,
        second.call.may_act_on,
        second.call.may_delete,
    )


def test_a_second_tries_already_there_is_read_as_today(releasing):
    releasing.answer_by_try = {1: ANSWERS["couldn't check"], 2: ANSWERS["already there"]}
    flow = releasing.to_the_reply()
    assert flow.step().kind is StepKind.RAN
    assert flow.step().kind is StepKind.REPLIED
    flow.release_parts = None
    step = flow.step()
    assert (step.kind, step.reason) == (StepKind.REFUSED, NO_RELEASE_PARTS)
    assert [replied.reply.acted_on for replied in releasing.replies()] == [(), ("member-1",)]


def test_a_write_that_couldnt_check_each_try_makes_tries_calls(releasing):
    releasing.answer = ANSWERS["couldn't check"]
    releasing.to_the_reply()
    releasing.through_the_tries()
    assert len(releasing.calls()) == TRIES
    assert len(releasing.flow.module.placed) == TRIES
