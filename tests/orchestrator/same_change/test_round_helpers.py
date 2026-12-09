"""What the place reads of earlier rounds: a round's candidate, and the latest round the client
accepted."""

from datetime import UTC, datetime

from sds.make.candidate import Candidate
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import (
    Accepted,
    AcceptedAsTheSameChange,
    AcceptedByCheck,
    Made,
    NotAccepted,
    Outcome,
    StageLine,
)
from sds.orchestrator.place import accepted_round, round_candidate
from sds.orchestrator.stages import Stage
from sds.propose.what_it_may_touch import ItemKind

WORK = "work-1"
AT = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
INSTANCE = Actor(ActorKind.INSTANCE, "instance-1")
CLIENT = Actor(ActorKind.PERSON_AT_THE_CLIENT, "the client")
MODULE = Actor(ActorKind.MODULE, "make")


def candidate(text):
    return Candidate(statement=((ItemKind.SETTING, text),))


def made(round, text):
    return Made(
        work=WORK, stage=Stage.MAKE, round=round, by=MODULE, at=AT, candidate=candidate(text)
    )


def verified(round):
    return StageLine(
        work=WORK,
        stage=Stage.VERIFY,
        round=round,
        by=INSTANCE,
        at=AT,
        outcome=Outcome.DONE,
        line="verified",
    )


def accepted(round):
    return Accepted(work=WORK, stage=Stage.RELEASE, round=round, by=CLIENT, at=AT)


def not_accepted(round):
    return NotAccepted(work=WORK, stage=Stage.RELEASE, round=round, by=CLIENT, at=AT)


def by_check(round):
    return AcceptedByCheck(work=WORK, stage=Stage.RELEASE, round=round, by=INSTANCE, at=AT)


def same_change(round, matched_round):
    return AcceptedAsTheSameChange(
        work=WORK,
        stage=Stage.RELEASE,
        round=round,
        by=INSTANCE,
        at=AT,
        matched_round=matched_round,
    )


def test_a_rounds_made_gives_its_candidate():
    entries = (made(1, "one"), made(2, "two"))
    assert round_candidate(entries, 1) == candidate("one")
    assert round_candidate(entries, 2) == candidate("two")


def test_another_rounds_made_is_not_given():
    assert round_candidate((made(1, "one"),), 2) is None


def test_a_round_with_no_made_gives_none():
    assert round_candidate((verified(1),), 1) is None
    assert round_candidate((), 1) is None


def test_no_accepted_round_gives_none():
    assert accepted_round((verified(1), verified(2)), 3) is None


def test_a_client_accepted_round_below_before_is_given():
    assert accepted_round((verified(1), accepted(1)), 2) == 1


def test_of_two_client_accepted_rounds_the_latest_is_given():
    entries = (verified(1), accepted(1), verified(2), accepted(2))
    assert accepted_round(entries, 3) == 2


def test_a_round_at_or_above_before_is_not_given():
    entries = (verified(1), accepted(1), verified(2), accepted(2), verified(3), accepted(3))
    assert accepted_round(entries, 2) == 1
    assert accepted_round(entries, 1) is None


def test_a_round_the_client_did_not_accept_first_is_not_given():
    entries = (verified(1), accepted(1), verified(2), not_accepted(2), accepted(2))
    assert accepted_round(entries, 3) == 1


def test_a_machines_acceptance_is_never_given_and_the_clients_earlier_round_is():
    entries = (
        verified(1),
        accepted(1),
        verified(2),
        same_change(2, matched_round=1),
        verified(3),
        by_check(3),
    )
    assert accepted_round(entries, 4) == 1


def test_a_round_with_only_a_machines_acceptance_gives_none():
    entries = (verified(2), same_change(2, matched_round=1), verified(3), by_check(3))
    assert accepted_round(entries, 4) is None


def test_an_accepted_before_verify_s_line_in_its_round_does_not_count():
    entries = (accepted(1), verified(1), verified(2), accepted(2))
    assert accepted_round(entries, 3) == 2
    assert accepted_round(entries, 2) is None
