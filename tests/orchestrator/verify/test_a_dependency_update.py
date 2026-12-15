"""A dependency update at Verify, on the conveyor: after the files read, the stage asks the GitHub
module for the dependency's locked versions, and checks that the base holds the approved old
version and the commit the approved new one (D-123, D-124)."""

import pytest

from sds.make.candidate import Candidate
from sds.members_and_directives.kinds_of_change import TO_A_NEW_MAJOR_VERSION
from sds.modules.github import locked_version_call
from sds.modules.github.answers import Read
from sds.modules.github.files_changed_call import MODULE
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import AcceptedByCheck, Outcome, Stopped
from sds.orchestrator.kind_of_work import WHY_THE_WORK_ENDS, WhyTheWorkEnds
from sds.orchestrator.stages import Stage
from sds.propose.dependency import Dependency
from sds.propose.what_it_may_touch import ItemKind
from sds.verify import checks_untouched, kind_check, member_checks, statement, touched_files
from sds.verify.dependency_move import BASE_HOLDS_OLD, COMMIT_HOLDS_NEW, LOCKED_VERSIONS
from sds.verify.stage import COMMIT_CHECKED, FILES_READ, MEMBER_CHECKS
from tests.orchestrator.verify.conftest import (
    APPROVED_SETTING,
    BASE,
    COMMIT,
    NAME,
    NEW,
    OFF_FILE,
    OLD,
    candidate,
)

CHECKS = (
    touched_files.CHECK,
    BASE_HOLDS_OLD,
    COMMIT_HOLDS_NEW,
    member_checks.CHECK,
    checks_untouched.CHECK,
    statement.CHECK,
    kind_check.CHECK,
)


def answers(updating):
    """Each check's answer, as the last Verify line says it."""
    line = updating.verify_lines()[-1].line
    said = dict(part.split(": ", 1) for part in line.split("; "))
    return {check: said[check].split(" (", 1)[0] for check in said if check != COMMIT_CHECKED}


def test_a_move_exactly_as_approved_passes_and_sdss_check_accepts_it(updating):
    flow = updating.to_the_checks(candidate(statement=((ItemKind.SETTING, APPROVED_SETTING),)))
    assert updating.outcome() is Outcome.DONE
    assert answers(updating) == dict.fromkeys(CHECKS, "passed")
    assert flow.run().kind is StepKind.FINISHED
    [accepted] = flow.of(AcceptedByCheck)
    assert (accepted.stage, accepted.round) == (Stage.RELEASE, 1)


def test_the_locked_versions_are_asked_after_the_files_read(updating):
    updating.to_verify()
    flow = updating.flow
    flow.step()
    assert updating.locked_calls() == []
    flow.step()
    flow.step()
    [called] = updating.locked_calls()
    call = called.call
    assert type(call) is ModuleCall
    assert (call.name, call.module, call.ask) == (
        LOCKED_VERSIONS,
        MODULE,
        locked_version_call.ask(NAME, BASE, COMMIT),
    )
    assert (call.may_act_on, call.may_delete, call.passes) == ((), (), ())
    assert called.stands_in_for is None
    flow.step()
    assert [placed.call.name for placed in flow.module.placed] == [FILES_READ, LOCKED_VERSIONS]
    assert updating.verify_lines() == []


def test_a_version_with_no_dependency_asks_no_locked_version(verifying):
    verifying.to_the_check()
    assert verifying.outcome() is Outcome.DONE
    assert verifying.locked_calls() == []
    placed = [placed.call.name for placed in verifying.flow.module.placed]
    assert placed == [FILES_READ, MEMBER_CHECKS]
    assert BASE_HOLDS_OLD not in verifying.verify_lines()[-1].line


@pytest.mark.parametrize("name", ["Left Pad", "@scope", "../left-pad"])
def test_an_approved_name_that_isnt_npms_form_makes_no_call_and_stays_at_verify(updating, name):
    updating.dependency = Dependency(name=name, old=OLD, new=NEW)
    flow = updating.to_verify()
    for _ in range(4):
        flow.step()
    raised = str(updating.raised())
    assert BASE_HOLDS_OLD in raised
    assert COMMIT_HOLDS_NEW in raised
    assert name not in raised
    assert updating.locked_calls() == []
    assert updating.verify_lines() == []
    assert flow.visits()[-1] == (Stage.VERIFY, 1)


def test_a_candidate_with_no_commit_makes_no_call_and_stays_at_verify(updating):
    updating.to_verify(Candidate(statement=((ItemKind.SETTING, APPROVED_SETTING),)))
    raised = str(updating.raised())
    assert BASE_HOLDS_OLD in raised
    assert COMMIT_HOLDS_NEW in raised
    assert updating.flow.module.placed == []
    assert updating.verify_lines() == []


FAILURES = {
    "the base doesn't lock it": (Read.NOT_THERE, NEW, BASE_HOLDS_OLD),
    "the base locks another version": ("1.2.4", NEW, BASE_HOLDS_OLD),
    "the commit doesn't lock it": (OLD, Read.NOT_THERE, COMMIT_HOLDS_NEW),
    "the commit locks another version": (OLD, "1.5.0", COMMIT_HOLDS_NEW),
    "the commit left it unchanged": (OLD, OLD, COMMIT_HOLDS_NEW),
    "the commit lowered it": (OLD, "1.2.0", COMMIT_HOLDS_NEW),
}


@pytest.mark.parametrize(("at_base", "at_commit", "failed"), FAILURES.values(), ids=FAILURES)
def test_each_failed_move_gives_a_failed_line(updating, at_base, at_commit, failed):
    updating.at_base, updating.at_commit = at_base, at_commit
    updating.to_the_checks()
    assert updating.outcome() is Outcome.FAILED
    said = answers(updating)
    assert said[failed] == "failed"
    assert [check for check, answer in said.items() if answer != "passed"] == [failed]


@pytest.mark.parametrize("old", ["1.4.0", "1.5.0"], ids=["unchanged", "lowered"])
def test_an_approved_new_version_that_isnt_later_fails_even_when_the_commit_holds_it(updating, old):
    updating.dependency = Dependency(name=NAME, old=old, new=NEW)
    updating.at_base = old
    updating.to_the_checks()
    assert updating.outcome() is Outcome.FAILED
    assert answers(updating)[COMMIT_HOLDS_NEW] == "failed"


@pytest.mark.parametrize(
    ("at_base", "at_commit", "couldnt"),
    [
        (Read.COULDNT_CHECK, NEW, BASE_HOLDS_OLD),
        (OLD, Read.COULDNT_CHECK, COMMIT_HOLDS_NEW),
    ],
)
def test_a_side_that_couldnt_be_read_stays_at_verify_by_name(updating, at_base, at_commit, couldnt):
    updating.at_base, updating.at_commit = at_base, at_commit
    updating.to_the_checks()
    updating.through_the_tries()
    raised = str(updating.raised())
    assert couldnt in raised
    assert updating.verify_lines() == []


def test_a_moved_base_with_a_failed_files_check_is_still_asked_and_still_fails(updating):
    updating.paths = frozenset({OFF_FILE})
    updating.at_base = "1.2.4"
    updating.to_the_checks()
    assert len(updating.locked_calls()) == 1
    assert updating.outcome() is Outcome.FAILED
    said = answers(updating)
    assert (said[touched_files.CHECK], said[BASE_HOLDS_OLD]) == ("failed", "failed")


def test_a_failed_base_with_another_check_couldnt_check_still_fails(updating):
    updating.at_base, updating.at_commit = "1.2.4", Read.COULDNT_CHECK
    updating.to_the_checks()
    assert updating.outcome() is Outcome.FAILED
    said = answers(updating)
    assert (said[BASE_HOLDS_OLD], said[COMMIT_HOLDS_NEW]) == ("failed", "couldn't check")


def test_a_kind_whose_check_fails_fails_though_the_move_is_as_approved(updating):
    updating.to_the_checks(kind=TO_A_NEW_MAJOR_VERSION.name)
    assert updating.outcome() is Outcome.FAILED
    said = answers(updating)
    assert (said[kind_check.CHECK], said[BASE_HOLDS_OLD]) == ("failed", "passed")


def why_it_ends(updating):
    """What Verify's last line says about why the work ends, or None."""
    return WHY_THE_WORK_ENDS.read(updating.verify_lines()[-1].facts)


MOVED = {
    "the base locks another version": ("1.2.4", NEW),
    "the base doesn't lock it": (Read.NOT_THERE, NEW),
    "the commit couldn't be read": ("1.2.4", Read.COULDNT_CHECK),
    "the commit fails too": ("1.2.4", "1.5.0"),
}


@pytest.mark.parametrize(("at_base", "at_commit"), MOVED.values(), ids=MOVED)
def test_a_base_that_moved_gives_a_failed_line_that_says_the_proposal_is_out_of_date(
    updating, at_base, at_commit
):
    updating.at_base, updating.at_commit = at_base, at_commit
    updating.to_the_checks()
    assert updating.outcome() is Outcome.FAILED
    assert why_it_ends(updating) is WhyTheWorkEnds.THE_PROPOSAL_IS_OUT_OF_DATE
    [line] = updating.verify_lines()
    assert line.facts == (WHY_THE_WORK_ENDS.said(WhyTheWorkEnds.THE_PROPOSAL_IS_OUT_OF_DATE),)
    assert WhyTheWorkEnds.THE_PROPOSAL_IS_OUT_OF_DATE.value not in line.line


NOT_MOVED = {
    "the commit fails with the base as approved": (OLD, "1.5.0", None),
    "the base couldn't be read and the commit fails": (Read.COULDNT_CHECK, "1.5.0", None),
    "only the files check fails": (OLD, NEW, frozenset({OFF_FILE})),
}


@pytest.mark.parametrize(("at_base", "at_commit", "paths"), NOT_MOVED.values(), ids=NOT_MOVED)
def test_a_failed_line_whose_base_didnt_fail_says_no_reason(updating, at_base, at_commit, paths):
    updating.at_base, updating.at_commit = at_base, at_commit
    if paths is not None:
        updating.paths = paths
    updating.to_the_checks()
    assert updating.outcome() is Outcome.FAILED
    assert updating.verify_lines()[-1].facts == ()


def test_a_version_with_no_dependency_that_fails_says_no_reason(verifying):
    verifying.paths = frozenset({OFF_FILE})
    verifying.to_the_check()
    assert verifying.outcome() is Outcome.FAILED
    assert verifying.verify_lines()[-1].facts == ()


def test_a_base_that_moved_ends_the_work_in_round_1(updating):
    """D-124: a base that doesn't hold the approved old version means the proposal is out of date.
    The work ends with no further round: Release says nothing was needed, Watch and report runs and
    gives its line, nothing is accepted, nothing stops, and no step raises an alert. Verify's line
    says why."""
    flow = updating.flow
    updating.at_base = "1.2.4"
    updating.to_the_checks()
    assert updating.outcome() is Outcome.FAILED
    steps = [flow.step() for _ in range(3)]
    assert [step.kind for step in steps] == [StepKind.MOVED, StepKind.RAN, StepKind.FINISHED]
    assert not [step for step in steps if step.alert]
    assert why_it_ends(updating) is WhyTheWorkEnds.THE_PROPOSAL_IS_OUT_OF_DATE
    later = [line for line in flow.lines() if line[0] in (Stage.RELEASE, Stage.WATCH_AND_REPORT)]
    assert later == [
        (Stage.RELEASE, 1, Outcome.NOTHING_NEEDED),
        (Stage.WATCH_AND_REPORT, 1, Outcome.DONE),
    ]
    assert flow.visits()[-1] == (Stage.WATCH_AND_REPORT, 1)
    assert (Stage.MAKE, 2) not in flow.visits()
    assert (Stage.RELEASE, 1) not in flow.visits()
    assert flow.of(Stopped) == []
    assert flow.of(AcceptedByCheck) == []
