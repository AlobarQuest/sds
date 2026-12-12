"""Rule 21 at Release: a step run again does no harm. The same given gives the same call, by a
fixed name, and a merge that landed, with the footprint reader taken away once the write's reply
is in, is refused each time it's read, with no second call."""

from sds.orchestrator.conveyor import NO_RELEASE_PARTS, StepKind
from sds.release.stage import PUT, ReleaseStage


def test_rule_21_the_same_given_gives_the_same_call(at_release):
    given = at_release.given()
    first, again = ReleaseStage().run(given), ReleaseStage().run(given)
    assert first == again
    assert first.call is not None
    assert first.call.name == PUT


def test_rule_21_a_kept_reply_is_refused_each_time_with_no_second_call(releasing):
    flow = releasing.to_the_reply()
    flow.release_parts = None
    for _ in range(2):
        step = flow.step()
        assert (step.kind, step.reason) == (StepKind.REFUSED, NO_RELEASE_PARTS)
    assert len(releasing.calls()) == 1
    assert len(releasing.flow.module.placed) == 1
