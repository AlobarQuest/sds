"""A version that already holds the client's answer reads as answered: the record refuses a second,
different one under its key, so the client can't usefully answer it again."""

from dataclasses import replace

import pytest

from sds.decide.answering import CantAnswer
from sds.orchestrator.entries import Answer, Answered, Cancelled, Moved, Stopped
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.record.samples import VERSION, VERSION_2
from tests.decide.conftest import WHO_ANSWERED, called, proposed, requested
from tests.record.reading.conftest import asked_for, something_happened


def answered(flow, number=1, version=VERSION, round=1, answer=Answer.APPROVE):
    """The client's answer to version `number` in `round`, built into the record by hand."""
    return Answered(
        work=flow.work,
        stage=Stage.DECIDE,
        round=round,
        by=WHO_ANSWERED,
        at=flow.now,
        number=number,
        fingerprint=fingerprint(version),
        answer=answer,
    )


def refusals(read):
    [work] = read()
    return [version.refusal for version in work.versions]


@pytest.mark.parametrize("answer", [Answer.APPROVE, Answer.REFUSE])
def test_a_version_answered_at_decide_with_no_line_yet_reads_as_answered(read, make_flow, answer):
    flow = asked_for(make_flow("work-a"))
    flow.record.add(answered(flow, answer=answer))
    assert refusals(read) == [CantAnswer.ANSWERED]


def test_an_answer_kept_before_decides_call_reads_as_answered_once_decide_asks(read, make_flow):
    flow = something_happened(make_flow("work-a"))
    flow.record.add(answered(flow))
    flow.record.add(called(flow))
    assert refusals(read) == [CantAnswer.ANSWERED]


def test_an_answer_to_version_1_leaves_version_2_of_the_round_to_be_answered(read, make_flow):
    flow = make_flow("work-a")
    flow.record.add(requested(flow))
    flow.run_to(Stage.PROPOSE)
    flow.record.add(proposed(flow))
    flow.record.add(proposed(flow, number=2, version=VERSION_2))
    flow.run_to(Stage.DECIDE)
    flow.record.add(answered(flow))
    assert refusals(read) == [CantAnswer.ANSWERED, None]


def test_an_answer_in_an_earlier_round_leaves_a_version_of_a_later_round_to_be_answered(
    read, make_flow
):
    """The work is moved to Decide in round 2 by hand, with its version 1 of that round."""
    flow = asked_for(make_flow("work-a"))
    flow.record.add(answered(flow))
    flow.record.add(
        Moved(work=flow.work, stage=Stage.DECIDE, round=2, by=flow.instance, at=flow.now)
    )
    flow.record.add(replace(proposed(flow, version=VERSION_2), round=2))
    assert refusals(read) == [CantAnswer.NOT_AT_DECIDE, None]


def test_stopped_work_with_an_answer_reads_as_stopped(read, make_flow):
    flow = asked_for(make_flow("work-a"))
    flow.record.add(answered(flow))
    flow.record.add(
        Stopped(
            work=flow.work,
            stage=Stage.DECIDE,
            round=1,
            by=flow.instance,
            at=flow.now,
            reason="the Warden's stop",
        )
    )
    assert refusals(read) == [CantAnswer.STOPPED]


def test_cancelled_work_with_an_answer_reads_as_cancelled(read, make_flow):
    flow = asked_for(make_flow("work-a"))
    flow.record.add(answered(flow))
    flow.record.add(
        Cancelled(work=flow.work, stage=Stage.DECIDE, round=1, by=flow.client, at=flow.now)
    )
    assert refusals(read) == [CantAnswer.CANCELLED]


def test_decided_work_with_an_answer_reads_as_decided(read, make_flow):
    flow = asked_for(make_flow("work-a"))
    flow.record.add(answered(flow))
    flow.step()
    assert flow.lines()[-1][0] is Stage.DECIDE
    assert flow.visits()[-1][0] is Stage.DECIDE
    assert refusals(read) == [CantAnswer.DECIDED]
