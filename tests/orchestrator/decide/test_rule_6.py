"""Rule 6 at Decide: work that reaches Make has a done line at Decide that names what approved it,
and here that's the client. Refused work changes nothing, and each stage says nothing was needed.
So does work whose proposal version expired unanswered."""

from datetime import timedelta

from sds.intake.answers import STORED
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Answer, Expired, Moved, Outcome, StageLine
from sds.orchestrator.kind_of_work import APPROVED_BY, Approval
from sds.orchestrator.stages import Stage
from sds.watch_and_report.stage import NOTHING_LINE


def test_rule_6_the_done_line_at_decide_names_the_client(flow, deciding):
    deciding.to_decide()
    flow.step()
    assert deciding.answer() == STORED
    flow.step()
    [line] = [entry for entry in flow.of(StageLine) if entry.stage is Stage.DECIDE]
    assert line.outcome is Outcome.DONE
    assert APPROVED_BY.read(line.facts) is Approval.THE_CLIENT


def test_rule_6_the_work_reaches_make_only_after_the_done_line(flow, deciding):
    deciding.to_decide()
    flow.step()
    deciding.answer()
    flow.step()
    flow.step()
    kept = flow.record.kept
    line = next(
        n for n, e in enumerate(kept) if isinstance(e, StageLine) and e.stage is Stage.DECIDE
    )
    make = next(n for n, e in enumerate(kept) if isinstance(e, Moved) and e.stage is Stage.MAKE)
    assert line < make
    assert flow.visits()[-1] == (Stage.MAKE, 1)


def test_rule_6_refused_work_has_a_nothing_was_needed_line_at_decide_and_every_later_stage(
    flow, deciding
):
    """Refused work changes nothing, so Decide's line says nothing was needed, and so does each
    later stage's."""
    deciding.to_decide()
    deciding.answer(Answer.REFUSE)
    flow.join_watch_and_report()
    assert flow.run().kind is StepKind.FINISHED
    lines = {entry.stage: entry for entry in flow.of(StageLine)}
    assert list(lines) == list(Stage)
    assert lines[Stage.DECIDE].outcome is Outcome.NOTHING_NEEDED
    assert lines[Stage.DECIDE].line.startswith("the client refused proposal version 1 (")
    later = list(Stage)[list(Stage).index(Stage.DECIDE) + 1 : -1]
    assert [(lines[stage].outcome, lines[stage].line) for stage in later] == [
        (Outcome.NOTHING_NEEDED, "nothing was needed, because Decide needed nothing")
    ] * len(later)
    watched = lines[Stage.WATCH_AND_REPORT]
    assert (watched.outcome, watched.line) == (Outcome.NOTHING_NEEDED, NOTHING_LINE)


def test_rule_6_expired_work_has_a_nothing_was_needed_line_at_decide_and_every_later_stage(
    flow, deciding
):
    """Past Decide's time limit unanswered, the work ends as a refusal ends it (D-119)."""
    deciding.to_decide()
    flow.join_watch_and_report()
    assert flow.step().kind is StepKind.RAN
    flow.now = flow.start + flow.limits.of(Stage.DECIDE) + timedelta(seconds=1)
    assert flow.step().kind is StepKind.EXPIRED
    assert flow.run().kind is StepKind.FINISHED
    assert flow.module.placed == []
    [expired] = flow.of(Expired)
    lines = {entry.stage: entry for entry in flow.of(StageLine)}
    assert list(lines) == list(Stage)
    assert lines[Stage.DECIDE].outcome is Outcome.NOTHING_NEEDED
    assert lines[Stage.DECIDE].line == (
        f"proposal version 1 ({expired.fingerprint}) expired unanswered"
    )
    later = list(Stage)[list(Stage).index(Stage.DECIDE) + 1 : -1]
    assert [(lines[stage].outcome, lines[stage].line) for stage in later] == [
        (Outcome.NOTHING_NEEDED, "nothing was needed, because Decide needed nothing")
    ] * len(later)
    watched = lines[Stage.WATCH_AND_REPORT]
    assert (watched.outcome, watched.line) == (Outcome.NOTHING_NEEDED, NOTHING_LINE)
