"""Rule 21 for the hold check at Propose: where whether a hold holds the update couldn't be checked,
the step is refused, nothing is kept, a later step asks again, and Propose's time limit raises the
work. Couldn't check is never a lift (D-156, D-159)."""

from datetime import timedelta

import pytest

from sds.checks.run_check import CouldntCheckError
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Proposed
from sds.orchestrator.held_updates import HoldUnread, HoldUnreadError
from tests.orchestrator.propose.fact.conftest import NAME, FactFlow, MemberReader
from tests.orchestrator.propose.fact.held.conftest import (
    ANOTHER_MEMBER_NAME,
    HELD,
    HoldsReader,
    RaisingHolds,
    an_update,
    hold,
    updating_to,
)

NOT_JOINED = "checking the holds needs the member's held updates"
NOT_CHECKED = "the held updates couldn't be checked"
ANOTHER_MEMBERS = "the held updates read aren't all the member's"


def raising(error):
    return lambda flow: RaisingHolds(error)


def scripted(*updates):
    return lambda flow: HoldsReader(*updates)


def another_member_s(flow):
    hold(flow, member=ANOTHER_MEMBER_NAME)
    return HoldsReader(an_update())


def an_unparseable_held_version(flow):
    hold(flow)
    return HoldsReader(an_update(new="41.27"))


COULDNT_CHECK = {
    "no reader": (lambda flow: None, NOT_JOINED),
    "a hold that can't be read": (
        raising(HoldUnreadError("work-0", 1, HoldUnread.NO_MEMBER)),
        "the held updates couldn't be read: HoldUnreadError; a held work's update can't be "
        f"read: {HoldUnread.NO_MEMBER.value}",
    ),
    "a check that couldn't": (
        raising(CouldntCheckError("no answer")),
        "the held updates couldn't be read: CouldntCheckError",
    ),
    "a read error": (
        raising(ConnectionError("a private detail")),
        "the held updates couldn't be read: ConnectionError",
    ),
    "an unparseable held version": (an_unparseable_held_version, NOT_CHECKED),
    "another member's work": (another_member_s, ANOTHER_MEMBERS),
    "work the record doesn't hold": (scripted(an_update(work="work-9")), ANOTHER_MEMBERS),
    "what isn't a held update": (scripted(("work-0", 1, NAME, HELD)), ANOTHER_MEMBERS),
}


@pytest.mark.parametrize(("reader", "reason"), COULDNT_CHECK.values(), ids=COULDNT_CHECK)
def test_rule_21_a_hold_that_couldn_t_be_checked_is_refused_and_nothing_is_kept(
    fact_flow, reader, reason
):
    updating_to(fact_flow, HELD)
    fact_flow.held_updates = reader(fact_flow)
    kept = list(fact_flow.record.kept)
    for minutes in (5, 30):
        fact_flow.now = fact_flow.start + timedelta(minutes=minutes)
        step = fact_flow.step()
        assert (step.kind, step.alert, step.reason) == (StepKind.REFUSED, True, reason)
    assert fact_flow.record.kept == kept


def test_rule_21_a_hold_that_can_t_be_read_is_asked_again_and_raised_past_the_limit(fact_flow):
    updating_to(fact_flow, HELD)
    reader = RaisingHolds(ConnectionError("a private detail"))
    fact_flow.held_updates = reader
    for minutes in (5, 30, 61):
        fact_flow.now = fact_flow.start + timedelta(minutes=minutes)
        assert fact_flow.step().kind is StepKind.REFUSED
    assert len(reader.read) == 3
    assert fact_flow.orchestrator.past_limit(fact_flow.work, fact_flow.now) is not None
    fact_flow.held_updates = HoldsReader()
    assert fact_flow.step().kind is StepKind.RAN
    assert len(fact_flow.of(Proposed)) == 1


@pytest.mark.parametrize("joined", [True, False], ids=["a reader", "none joined"])
def test_rule_21_a_kind_with_no_dependency_never_reads_the_holds(fact_flow, joined):
    reader = RaisingHolds(ConnectionError("never read"))
    fact_flow.held_updates = reader if joined else None
    assert fact_flow.step().kind is StepKind.RAN
    assert reader.read == []
    assert len(fact_flow.of(Proposed)) == 1


def test_rule_21_the_whole_run_from_each_point_ends_the_same():
    whole_flow = FactFlow()
    hold(whole_flow)
    updating_to(whole_flow, HELD)
    assert whole_flow.run().kind is StepKind.FINISHED
    whole = list(whole_flow.record.kept)
    # Every prefix that holds the earlier work's hold, which the flow added after its own fact.
    held_from = max(n for n, entry in enumerate(whole) if entry.work != whole_flow.work) + 1
    for length in range(held_from, len(whole)):
        again = FactFlow()
        updating_to(again, HELD)
        again.record.kept = whole[:length]
        again.members = MemberReader(*whole_flow.members.kept)
        again.now = again.start + timedelta(minutes=length + 1)
        assert again.run().kind is StepKind.FINISHED
        assert again.record.kept == whole
