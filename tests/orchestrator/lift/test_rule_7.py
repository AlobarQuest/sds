"""Rule 7, the Warden's lift: the lift adds one `Lifted` and no approval, answer, or directive. The
round after it has no acceptance until it gets its own: the client's acceptance of the held round
doesn't count for the new round of work they asked for (D-156), and SDS's check's acceptance of the held round
doesn't count for work something happened to start."""

import pytest

from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import (
    AcceptedByCheck,
    Held,
    Lifted,
    Moved,
    Outcome,
    StageLine,
)
from sds.orchestrator.kind_of_work import Door
from sds.orchestrator.stages import Stage
from sds.release.stage import BY_THE_CHECK_MISSING, NotAcceptedError, ReleaseStage
from tests.orchestrator.close.conftest import WHO_CLOSED
from tests.orchestrator.conftest import START
from tests.orchestrator.lift.conftest import moves_to, place_of
from tests.release.conftest import INSTANCE, WORK, AtRelease, given_on
from tests.watch_and_report.conftest import REVERT_COMMIT


def test_rule_7_the_lift_adds_only_a_lifted(flow, lift):
    before = list(flow.record.kept)
    lift()
    after = flow.record.kept
    assert after[: len(before)] == before
    [added] = after[len(before) :]
    assert type(added) is Lifted


def test_rule_7_the_round_after_the_lift_waits_for_the_clients_own_acceptance(flow, lift):
    lift()
    step = flow.run()
    assert step.kind is StepKind.WAITING
    assert flow.visits()[-1] == (Stage.VERIFY, 2)
    assert place_of(flow).accepted is False
    assert moves_to(flow, Stage.RELEASE, 2) == []

    flow.accept(round=2)
    assert flow.step().kind is StepKind.MOVED
    assert len(moves_to(flow, Stage.RELEASE, 2)) == 1


def test_rule_7_the_checks_acceptance_of_the_held_round_doesnt_count_after_the_lift():
    at_release = AtRelease(door=Door.SOMETHING_HAPPENED, round=2, accepted=())
    entries = list(at_release.entries())
    makes_round_two = next(
        number
        for number, entry in enumerate(entries)
        if isinstance(entry, Moved) and (entry.stage, entry.round) == (Stage.MAKE, 2)
    )
    at = {"work": WORK, "at": START}
    held_round = [
        Moved(**at, stage=Stage.RELEASE, round=1, by=INSTANCE),
        AcceptedByCheck(**at, stage=Stage.RELEASE, round=1, by=INSTANCE),
        StageLine(
            **at, stage=Stage.RELEASE, round=1, by=INSTANCE, outcome=Outcome.DONE, line="done"
        ),
        Moved(**at, stage=Stage.WATCH_AND_REPORT, round=1, by=INSTANCE),
        Held(**at, stage=Stage.WATCH_AND_REPORT, round=1, by=INSTANCE, commit=REVERT_COMMIT),
        Lifted(**at, stage=Stage.WATCH_AND_REPORT, round=1, by=WHO_CLOSED),
    ]
    entries[makes_round_two:makes_round_two] = held_round
    with pytest.raises(NotAcceptedError) as raised:
        ReleaseStage().run(given_on(entries))
    assert str(raised.value) == f"{WORK}: Release isn't accepted: {BY_THE_CHECK_MISSING}"
