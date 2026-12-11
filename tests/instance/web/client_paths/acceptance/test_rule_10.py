"""Rule 10, through the route and the real conveyor: the client's acceptance, sent to `POST
/answers`, moves work they asked for to Release with no machine's acceptance; their not accepting
ends it, with f1's lines (D-132)."""

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Accepted, AcceptedByCheck, NotAccepted, Outcome
from sds.orchestrator.stages import Stage
from sds.watch_and_report.stage import NOTHING_LINE
from tests.instance.web.client_paths.acceptance.conftest import ANSWERS
from tests.orchestrator.not_accepted.conftest import ENDED, REASON, later_lines
from tests.release.acceptance.conftest import waits


def test_rule_10_an_acceptance_through_the_route_moves_the_work_to_release(
    flow, post, acceptance_body
):
    waits(flow)
    assert post(ANSWERS, acceptance_body()).status_code == 200
    flow.step()
    assert flow.visits()[-1] == (Stage.RELEASE, 1)
    assert len(flow.of(Accepted)) == 1
    assert flow.of(AcceptedByCheck) == []


def test_rule_10_not_accepting_through_the_route_ends_the_work(flow, post, acceptance_body):
    waits(flow)
    flow.join_watch_and_report()
    body = acceptance_body(answer="not_accept", reason=REASON)
    assert post(ANSWERS, body).status_code == 200
    run = []
    for _ in range(20):
        run.append(flow.step())
        if run[-1].kind is StepKind.FINISHED:
            break
    assert run[-1].kind is StepKind.FINISHED
    assert (Stage.RELEASE, 1) not in flow.visits()
    assert later_lines(flow) == [
        (Stage.RELEASE, 1, Outcome.NOTHING_NEEDED, ENDED),
        (Stage.WATCH_AND_REPORT, 1, Outcome.NOTHING_NEEDED, NOTHING_LINE),
    ]
    holding = [entry for entry in flow.record.kept if REASON in repr(entry)]
    assert [type(entry) for entry in holding] == [NotAccepted]
    assert not [step for step in run if REASON in repr(step)]
