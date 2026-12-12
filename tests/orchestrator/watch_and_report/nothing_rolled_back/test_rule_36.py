"""Rule 36, D-154 addition 3, and D-156 change 4 on the conveyor: work whose release changed a
setting, and whose health read after the release failed, is held with nothing rolled back. No
revert, head read, or deploy is asked; the step that reads the failed health read adds a `Held`
with no commit, and later steps add nothing. It has nothing to retry: the Warden's retry is refused,
and so is the lift until the work is closed or cancelled. After the Warden's close or the client's
cancel, the lift is taken, it lifts the hold, and the work ends at Watch and report, never going
round again at Make. The member's held update stays held until the lift (D-156). An app already
failing before the merge is alerted, never held (D-154 addition 1)."""

import pytest

from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.intake.answers import STORED, Refusal
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Held, Lifted, Moved
from sds.orchestrator.held_updates import held_updates_of
from sds.orchestrator.lift_the_hold import CantLift
from sds.orchestrator.retrying import CantRetry
from sds.orchestrator.stages import Stage
from tests.orchestrator.held_updates.conftest import DEPENDENCY, proposed
from tests.orchestrator.watch_and_report.nothing_rolled_back.conftest import (
    A_STATEMENT,
    cancel,
    held_as_is,
    lift,
    place_of,
)
from tests.orchestrator.watch_and_report.stuck.conftest import close, wardens_retry
from tests.orchestrator.watch_and_report.unknown_before.conftest import failing, past
from tests.watch_and_report.conftest import COULDNT, FAILED, PASSED

BEFORE = [PASSED, COULDNT]
BEFORE_IDS = ["not failing before", "unknown before"]
NOTHING_TO_RETRY = f"{Refusal.CANT_LIFT.value}: {CantLift.NOTHING_TO_RETRY.value}"
NOT_RETRIED = f"{Refusal.CANT_RETRY.value}: {CantRetry.NOT_STUCK_OR_WAITING.value}"


@pytest.mark.parametrize("before", BEFORE, ids=BEFORE_IDS)
def test_rule_36_the_work_is_held_with_no_commit_and_no_revert_asked(before):
    watching = held_as_is(before)
    flow = watching.flow

    [hold] = flow.of(Held)

    assert (hold.stage, hold.round, hold.commit) == (Stage.WATCH_AND_REPORT, 1, None)
    assert watching.reverts_asked() == []
    assert watching.asked_of(SECRET_STORE) == []
    assert len(watching.healths_asked()) == 1
    assert watching.lines() == []
    assert place_of(watching).held_unlifted == hold


def test_rule_36_an_app_already_failing_before_the_merge_is_alerted_and_never_held():
    watching = failing(FAILED, A_STATEMENT)

    assert watching.flow.of(Held) == []
    assert place_of(watching).held is None
    assert watching.reverts_asked() == []


def test_rule_36_later_steps_stay_held_and_add_nothing():
    watching = held_as_is()
    flow = watching.flow
    [hold] = flow.of(Held)
    kept = list(flow.record.kept)

    steps = [flow.step() for _ in range(3)]

    assert all((step.kind, step.reason) == (StepKind.CHANGE_HELD, hold.said) for step in steps)
    assert flow.record.kept == kept


@pytest.mark.parametrize("later", [False, True], ids=["inside the limit", "past the limit"])
def test_rule_36_the_wardens_retry_is_refused(later):
    watching = held_as_is()
    if later:
        watching.flow.now = past(watching)

    assert wardens_retry(watching).reason == NOT_RETRIED


def test_rule_36_the_lift_is_refused_while_the_work_isnt_closed_or_cancelled():
    watching = held_as_is()
    flow = watching.flow
    kept = list(flow.record.kept)

    assert lift(watching).reason == NOTHING_TO_RETRY

    assert flow.record.kept == kept
    assert flow.step().kind is StepKind.CHANGE_HELD


@pytest.mark.parametrize("end", ["the Warden's close", "the client's cancel"])
def test_rule_36_after_a_close_or_a_cancel_the_lift_ends_the_work_at_watch_and_report(end):
    watching = held_as_is()
    flow = watching.flow
    ended = close(watching) if end == "the Warden's close" else cancel(watching)
    assert ended == STORED
    assert flow.step().kind is StepKind.CHANGE_HELD

    assert lift(watching) == STORED

    [lifted] = flow.of(Lifted)
    assert (lifted.stage, lifted.round) == (Stage.WATCH_AND_REPORT, 1)
    assert watching.run().kind is StepKind.FINISHED
    assert all(moved.round == 1 for moved in flow.of(Moved))
    assert len(watching.lines()) == 1
    assert watching.reverts_asked() == []
    assert len(watching.healths_asked()) == 1


def test_rule_36_the_update_stays_held_until_the_lift_and_not_after():
    watching = held_as_is()
    flow = watching.flow

    def updates():
        entries = (*flow.record.entries(flow.work), proposed(flow.work))
        return [update.dependency for update in held_updates_of(flow.work, entries)]

    assert updates() == [DEPENDENCY.name]
    assert close(watching) == STORED
    assert updates() == [DEPENDENCY.name]
    assert lift(watching) == STORED
    assert updates() == []
