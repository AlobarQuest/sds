"""Rule 21, the footprint's Make part: a read that fails refuses the step, so work never moves on
without it, and a later step asks again. Make's time limit raises work that stays refused."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.stages import Stage
from tests.orchestrator.make_part.conftest import EXPECTED, THE_MEMBER, THE_PART, MakingFlow, Reader


def test_rule_21_a_make_part_that_cant_be_read_refuses_and_a_later_step_asks_again():
    answers = iter([OSError("the footprint went away"), None])

    def once_raises(asked):
        error = next(answers)
        if error is not None:
            raise error
        return THE_MEMBER, THE_PART

    reader = Reader(once_raises)
    flow = MakingFlow(reader)
    flow.run_to(Stage.MAKE)
    kept = list(flow.record.kept)
    step = flow.step()
    assert (step.kind, step.reason) == (
        StepKind.REFUSED,
        "the footprint Make part couldn't be read: OSError",
    )
    assert flow.record.kept == kept
    assert flow.given_at(Stage.MAKE) == []
    assert flow.step().kind is StepKind.RAN
    assert reader.asked == [EXPECTED, EXPECTED]
    assert [given.make_part for given in flow.given_at(Stage.MAKE)] == [THE_PART]
