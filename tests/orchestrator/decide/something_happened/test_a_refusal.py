"""A refusal ends the work at the door "something happened" too (HQ decision D-119): the client's
refusal after Decide's call gives Decide's "nothing was needed" line, and the work finishes at
Watch and report with no stage between Decide and Watch and report run, and Watch and report's own
"nothing was needed" line."""

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Answer, Called, Outcome, StageLine
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.watch_and_report.stage import NOTHING_LINE


def test_the_clients_refusal_after_the_call_ends_the_work(happening):
    flow = happening.to_the_call()
    flow.join_watch_and_report()
    assert happening.answer(Answer.REFUSE) == STORED
    called = flow.of(Called)
    steps = [flow.step().kind for _ in range(4)]
    assert steps == [StepKind.RAN, StepKind.MOVED, StepKind.RAN, StepKind.FINISHED]
    [line] = [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]
    computed = fingerprint(happening.stored().version)
    assert line.outcome is Outcome.NOTHING_NEEDED
    assert f"the client refused proposal version 1 ({computed})" in line.line
    assert line.facts == ()
    assert flow.of(Called) == called
    assert flow.visits()[-1] == (Stage.WATCH_AND_REPORT, 1)
    after_decide = (Stage.MAKE, Stage.VERIFY, Stage.RELEASE)
    assert [flow.stages[stage].given for stage in after_decide] == [[]] * len(after_decide)
    lines = {entry.stage: entry for entry in flow.of(StageLine)}
    assert list(lines) == list(Stage)
    assert [(lines[stage].outcome, lines[stage].line) for stage in after_decide] == [
        (Outcome.NOTHING_NEEDED, "nothing was needed, because Decide needed nothing")
    ] * len(after_decide)
    watched = lines[Stage.WATCH_AND_REPORT]
    assert (watched.outcome, watched.line) == (Outcome.NOTHING_NEEDED, NOTHING_LINE)
