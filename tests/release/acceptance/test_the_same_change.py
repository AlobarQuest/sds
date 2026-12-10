"""Release's gate for work someone asked for, in a rebuilt round: SDS's acceptance of the round as
the same change (D-136) lets it call, as the client's acceptance does. One from another round
doesn't, and SDS's check of other work never stands in for it."""

import pytest

from sds.orchestrator.entries import AcceptedAsTheSameChange, AcceptedByCheck, Moved, Outcome
from sds.orchestrator.stages import Stage
from sds.release.stage import BY_THE_CLIENT_MISSING, NotAcceptedError, ReleaseStage
from tests.orchestrator.conftest import START
from tests.release.conftest import BY_NEITHER, INSTANCE, WORK, AtRelease, given_on


def at_release_with(acceptance):
    """Work someone asked for at Release in round 3, with `acceptance` added before the move to
    Release, and no client's acceptance of the round."""
    entries = list(AtRelease(round=3, accepted=BY_NEITHER).entries())
    move = next(
        number
        for number, entry in enumerate(entries)
        if isinstance(entry, Moved) and entry.stage is Stage.RELEASE
    )
    entries.insert(move, acceptance)
    return given_on(entries)


def same_change(round, matched_round=1):
    return AcceptedAsTheSameChange(
        work=WORK,
        stage=Stage.RELEASE,
        round=round,
        by=INSTANCE,
        at=START,
        matched_round=matched_round,
    )


def test_sds_acceptance_of_the_same_change_lets_release_call():
    assert ReleaseStage().run(at_release_with(same_change(3))).outcome is Outcome.CALL


def test_one_from_an_earlier_round_is_refused():
    with pytest.raises(NotAcceptedError, match=f"{BY_THE_CLIENT_MISSING}$"):
        ReleaseStage().run(at_release_with(same_change(2)))


def test_sds_check_of_other_work_doesnt_stand_in_for_it():
    by_check = AcceptedByCheck(work=WORK, stage=Stage.RELEASE, round=3, by=INSTANCE, at=START)
    with pytest.raises(NotAcceptedError, match=f"{BY_THE_CLIENT_MISSING}$"):
        ReleaseStage().run(at_release_with(by_check))
