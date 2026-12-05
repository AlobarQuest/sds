"""Rule 10 at Release: work someone asked for needs the client's acceptance of this round, after
Verify's line, and work something happened to start needs SDS's check's. The stage reads the door
itself, and one kind of acceptance never stands in for the other."""

import pytest

from sds.orchestrator.entries import Accepted, AcceptedByCheck, Outcome, StageLine
from sds.orchestrator.kind_of_work import Door
from sds.orchestrator.stages import Stage
from sds.release.stage import (
    BY_THE_CHECK_MISSING,
    BY_THE_CLIENT_MISSING,
    DOOR_UNREAD,
    NotAcceptedError,
    ReleaseStage,
)
from tests.orchestrator.conftest import START
from tests.release.conftest import (
    BY_EACH,
    BY_NEITHER,
    BY_THE_CHECK,
    BY_THE_CLIENT,
    INSTANCE,
    WORK,
    AtRelease,
    given_on,
)

ASKED = Door.SOMEONE_ASKED
HAPPENED = Door.SOMETHING_HAPPENED


@pytest.mark.parametrize(
    ("door", "accepted"),
    [(ASKED, BY_THE_CLIENT), (ASKED, BY_EACH), (HAPPENED, BY_THE_CHECK), (HAPPENED, BY_EACH)],
)
def test_rule_10_the_doors_own_acceptance_lets_release_call(door, accepted):
    assert AtRelease(door=door, accepted=accepted).run().outcome is Outcome.CALL


@pytest.mark.parametrize("accepted", [BY_THE_CHECK, BY_NEITHER])
def test_rule_10_asked_for_work_needs_the_clients_acceptance(accepted):
    raised = AtRelease(door=ASKED, accepted=accepted).raised(NotAcceptedError)
    assert str(raised) == f"{WORK}: Release isn't accepted: {BY_THE_CLIENT_MISSING}"


@pytest.mark.parametrize("accepted", [BY_THE_CLIENT, BY_NEITHER])
def test_rule_10_work_something_happened_to_start_needs_the_checks_acceptance(accepted):
    raised = AtRelease(door=HAPPENED, accepted=accepted).raised(NotAcceptedError)
    assert str(raised) == f"{WORK}: Release isn't accepted: {BY_THE_CHECK_MISSING}"


def test_rule_10_the_clients_acceptance_before_verifys_line_doesnt_count():
    at_release = AtRelease(accepted=BY_NEITHER)
    entries = list(at_release.entries())
    verifys = next(
        number
        for number, entry in enumerate(entries)
        if isinstance(entry, StageLine) and entry.stage is Stage.VERIFY
    )
    early = Accepted(work=WORK, stage=Stage.RELEASE, round=1, by=entries[0].by, at=entries[0].at)
    entries.insert(verifys, early)
    with pytest.raises(NotAcceptedError):
        ReleaseStage().run(given_on(entries))


def test_rule_10_an_acceptance_of_an_earlier_round_doesnt_count():
    at_release = AtRelease(round=2, accepted=BY_NEITHER)
    entries = list(at_release.entries())
    verifys = [
        number
        for number, entry in enumerate(entries)
        if isinstance(entry, StageLine) and entry.stage is Stage.VERIFY
    ]
    first = entries[0]
    earlier = Accepted(work=WORK, stage=Stage.RELEASE, round=1, by=first.by, at=first.at)
    entries.insert(verifys[0] + 1, earlier)
    with pytest.raises(NotAcceptedError):
        ReleaseStage().run(given_on(entries))


@pytest.mark.parametrize("door", list(Door))
def test_rule_10_a_door_that_cant_be_read_is_refused_by_name(door):
    raised = AtRelease(door=door, door_said=False).raised(NotAcceptedError)
    assert str(raised) == f"{WORK}: Release isn't accepted: {DOOR_UNREAD}"


def test_rule_10_the_checks_acceptance_of_an_earlier_round_doesnt_count():
    at_release = AtRelease(door=HAPPENED, round=2, accepted=BY_NEITHER)
    entries = list(at_release.entries())
    verifys = [
        number
        for number, entry in enumerate(entries)
        if isinstance(entry, StageLine) and entry.stage is Stage.VERIFY
    ]
    earlier = AcceptedByCheck(work=WORK, stage=Stage.RELEASE, round=1, by=INSTANCE, at=START)
    entries.insert(verifys[0] + 1, earlier)
    with pytest.raises(NotAcceptedError):
        ReleaseStage().run(given_on(entries))
