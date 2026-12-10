"""Rule 21 after the merge: a footprint read that's refused is asked again on the next step, and a
step run again gives the same done line, with no second write."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import StageLine
from sds.orchestrator.stages import Stage
from tests.orchestrator.release_part.conftest import Reader
from tests.release.after_the_merge.conftest import THE_MEMBER, AfterTheMerge, doesnt_deploy


class Unread(Exception):
    pass


def test_rule_21_a_refused_read_is_asked_again_on_the_next_step():
    releasing = AfterTheMerge()
    flow = releasing.to_the_reply()
    answers = iter([Unread(), (THE_MEMBER, doesnt_deploy())])

    def read(member):
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    flow.release_parts = reader = Reader(read)
    assert flow.step().kind is StepKind.REFUSED
    assert flow.step().kind is StepKind.RAN
    assert len(reader.asked) == 2
    assert [line.stage for line in flow.of(StageLine)].count(Stage.RELEASE) == 1
    assert len(releasing.calls()) == 1
