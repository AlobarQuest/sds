"""Rule 6 at Verify: when Make made nothing, Verify isn't skipped. Its line says nothing was needed,
and no check runs. A candidate without Make's done line, or Make's done line without a candidate,
is an error by name, never a line."""

from sds.orchestrator.entries import Outcome
from sds.orchestrator.stages import Stage
from sds.verify.stage import MakesLineError


def test_rule_6_makes_nothing_needed_gives_verifys_nothing_needed_line(verifying):
    verifying.flow.stages[Stage.MAKE].always(Outcome.NOTHING_NEEDED)
    verifying.to_verify(made_candidate=False)
    assert verifying.outcome() is Outcome.NOTHING_NEEDED
    [line] = verifying.verify_lines()
    assert "nothing was checked" in line.line
    assert verifying.files_calls() == []
    assert verifying.kinds_check.seen == []


def test_rule_6_makes_nothing_needed_line_runs_on_to_the_end(verifying):
    verifying.flow.stages[Stage.MAKE].always(Outcome.NOTHING_NEEDED)
    verifying.to_verify(made_candidate=False)
    verifying.flow.run()
    verify_and_later = [
        (stage, outcome)
        for stage, _, outcome in verifying.flow.lines()
        if stage in (Stage.VERIFY, Stage.RELEASE)
    ]
    assert verify_and_later[0] == (Stage.VERIFY, Outcome.NOTHING_NEEDED)


def test_rule_6_makes_done_line_with_no_candidate_raises_by_name(verifying):
    verifying.to_verify(made_candidate=False)
    verifying.raised(MakesLineError)
    assert verifying.files_calls() == []


def test_rule_6_a_candidate_beside_makes_nothing_needed_line_raises_by_name(verifying):
    verifying.flow.stages[Stage.MAKE].always(Outcome.NOTHING_NEEDED)
    verifying.to_verify()
    verifying.raised(MakesLineError)


def test_rule_6_a_base_that_moved_leaves_every_stage_with_a_line(updating):
    """D-124: the work ends at Verify, Release says nothing was needed, and Watch and report runs
    and gives its line."""
    updating.at_base = "1.2.4"
    updating.to_the_checks()
    updating.flow.run()
    lines = {stage: outcome for stage, _, outcome in updating.flow.lines()}
    assert list(lines) == list(Stage)
    assert lines[Stage.VERIFY] is Outcome.FAILED
    assert lines[Stage.RELEASE] is Outcome.NOTHING_NEEDED
    assert lines[Stage.WATCH_AND_REPORT] is Outcome.DONE
