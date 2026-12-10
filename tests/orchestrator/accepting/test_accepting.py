"""Whether the client may accept or not accept a round of work, judged from where it stands, in one
home that the path and `next_move` both read (D-132; build quality 1)."""

from dataclasses import replace

import pytest

from sds.orchestrator.accepting import (
    CantAccept,
    refusal_once_verified,
    refusal_to_accept,
)
from sds.orchestrator.budget import Budget
from sds.orchestrator.cancelling import CouldntRead
from sds.orchestrator.entries import (
    Cancelled,
    Closed,
    NotAccepted,
    Outcome,
    StageLine,
    Stopped,
)
from sds.orchestrator.kind_of_work import REBUILT_CHANGE, Approval, Door, RebuiltChange
from sds.orchestrator.next_move import MoveTo, UnstatedCaseError, Wait, next_move
from sds.orchestrator.place import Place
from sds.orchestrator.stages import LAST, Stage
from tests.orchestrator.accepting.conftest import MESSAGES
from tests.orchestrator.conftest import Flow
from tests.release.acceptance.conftest import UNJUDGED as ON_A_RECORD

FLOW = Flow()
BUDGET = Budget(attempts=2, cost=10)
ROUND = 2


def line(flow, stage=Stage.VERIFY, outcome=Outcome.DONE, round=ROUND):
    return StageLine(
        work=flow.work,
        stage=stage,
        round=round,
        by=flow.instance,
        at=flow.start,
        outcome=outcome,
        line="a line",
    )


def waiting(flow, **changed):
    """Work someone asked for, at Verify in round 2 with its done line, and no answer yet."""
    values = {
        "work": flow.work,
        "stage": Stage.VERIFY,
        "round": ROUND,
        "arrived_at": flow.start,
        "line": line(flow),
        "decided": Outcome.DONE,
        "made": Outcome.DONE,
        "door": Door.SOMEONE_ASKED,
        "approved_by": Approval.THE_CLIENT,
    }
    return Place(**(values | changed))


BY = {Stopped: FLOW.instance, Cancelled: FLOW.client, Closed: FLOW.warden}


def ended(flow, kind, **more):
    return kind(work=flow.work, stage=Stage.VERIFY, round=ROUND, by=BY[kind], at=flow.start, **more)


def not_accepted(flow):
    return NotAccepted(
        work=flow.work, stage=Stage.RELEASE, round=ROUND, by=flow.client, at=flow.start
    )


@pytest.mark.parametrize("round", [None, ROUND])
@pytest.mark.parametrize("outcome", [Outcome.DONE, Outcome.NOTHING_NEEDED])
def test_work_someone_asked_for_at_verify_with_its_line_may_be_answered(flow, round, outcome):
    here = waiting(flow, line=line(flow, outcome=outcome), made=None)
    assert refusal_to_accept(here, round) is None


def test_a_door_that_cant_be_read_is_couldnt_read(flow):
    found = refusal_to_accept(waiting(flow, door=None))
    assert isinstance(found, CouldntRead)
    assert "door" in found.reason


def cases(flow):
    """Each case the path refuses, as (place, round, what the helper gives)."""
    return [
        (waiting(flow, door=Door.SOMETHING_HAPPENED), ROUND, CantAccept.NOT_ASKED_FOR),
        (waiting(flow, stopped=ended(flow, Stopped, reason="a stop")), ROUND, CantAccept.STOPPED),
        (waiting(flow, cancelled=ended(flow, Cancelled)), ROUND, CantAccept.CANCELLED),
        (waiting(flow, closed=ended(flow, Closed)), ROUND, CantAccept.CLOSED),
        (
            waiting(flow, stage=LAST, line=line(flow, stage=LAST)),
            ROUND,
            CantAccept.FINISHED,
        ),
        (waiting(flow, stage=Stage.MAKE, line=None), ROUND, CantAccept.NOT_WAITING),
        (waiting(flow, stage=Stage.RELEASE, line=None), ROUND, CantAccept.NOT_WAITING),
        (waiting(flow, line=None), ROUND, CantAccept.NOT_WAITING),
        (waiting(flow, line=line(flow, outcome=Outcome.FAILED)), ROUND, CantAccept.NOT_WAITING),
        (waiting(flow), ROUND - 1, CantAccept.NOT_THIS_ROUND),
        (waiting(flow), ROUND + 1, CantAccept.NOT_THIS_ROUND),
        (waiting(flow, accepted=True), ROUND, CantAccept.ANSWERED),
        (waiting(flow, not_accepted=not_accepted(flow)), ROUND, CantAccept.ANSWERED),
        (
            waiting(flow, line=said(flow, RebuiltChange.THE_SAME), rebuilt_rounds=(ROUND,)),
            ROUND,
            CantAccept.ACCEPTED_AS_THE_SAME_CHANGE,
        ),
        (waiting(flow, rebuilt_rounds=(ROUND,)), ROUND, CantAccept.REBUILT_CHANGE_UNSAID),
    ]


def said(flow, rebuilt_change):
    """Verify's done line in round 2, saying the rebuilt change is `rebuilt_change`."""
    return replace(line(flow), facts=(REBUILT_CHANGE.said(rebuilt_change),))


@pytest.mark.parametrize(("here", "round", "why"), cases(FLOW))
def test_each_case_is_named(here, round, why):
    assert refusal_to_accept(here, round) is why


def test_the_cases_are_judged_in_their_order(flow):
    """Finished or stopped work that something happened to start is SDS's to accept, so it's never
    named finished; and a stop comes before the round."""
    happened = waiting(flow, door=Door.SOMETHING_HAPPENED)
    finished = replace(happened, stage=LAST, line=line(flow, stage=LAST))
    assert refusal_to_accept(finished) is CantAccept.NOT_ASKED_FOR
    stopped = replace(happened, stopped=ended(flow, Stopped, reason="a stop"))
    assert refusal_to_accept(stopped) is CantAccept.NOT_ASKED_FOR
    asked_stopped = replace(stopped, door=Door.SOMEONE_ASKED, round=ROUND)
    assert refusal_to_accept(asked_stopped, ROUND + 1) is CantAccept.STOPPED
    unread = replace(stopped, door=None)
    assert isinstance(refusal_to_accept(unread), CouldntRead)


def test_with_no_round_the_round_the_work_stands_in_is_judged(flow):
    """f3's read has no posted round: it never gives `NOT_THIS_ROUND`."""
    assert refusal_to_accept(waiting(flow)) is None
    assert refusal_to_accept(waiting(flow, round=7, line=line(flow, round=7))) is None
    assert refusal_to_accept(waiting(flow, accepted=True)) is CantAccept.ANSWERED


def test_verifys_outcome_given_apart_from_the_line_is_judged_as_the_lines(flow):
    """`next_move` holds Verify's outcome, and the place it gets may have no line."""
    here = waiting(flow, line=None, made=None)
    assert refusal_once_verified(here, Outcome.DONE) is None
    assert refusal_once_verified(here, Outcome.NOTHING_NEEDED) is None
    made = replace(here, made=Outcome.DONE)
    assert isinstance(refusal_once_verified(made, Outcome.NOTHING_NEEDED), CouldntRead)
    assert refusal_once_verified(here, Outcome.FAILED) is CantAccept.NOT_WAITING
    assert refusal_once_verified(here, None) is CantAccept.NOT_WAITING


# The path and `next_move` agree.


# The cases `next_move` refuses before the client's acceptance, each by its name in `MESSAGES`, at
# Verify with its line.
UNJUDGED = {
    "no done line at Decide": {"decided": Outcome.FAILED},
    "a candidate and nothing checked": {"line": line(FLOW, outcome=Outcome.NOTHING_NEEDED)},
    "approval unread": {"approved_by": None},
}


def test_each_level_sets_up_the_same_cases_as_the_messages_name():
    """A case added at one level and not the other, or not named in `MESSAGES`, fails here."""
    assert UNJUDGED.keys() == MESSAGES.keys()
    assert ON_A_RECORD.keys() == MESSAGES.keys()


def agreement_places(flow):
    """Places at Verify with its line, each judged by `next_move` and by the helper."""
    return [
        ("waits", waiting(flow)),
        (
            "nothing needed",
            waiting(flow, made=None, line=line(flow, outcome=Outcome.NOTHING_NEEDED)),
        ),
        ("accepted", waiting(flow, accepted=True)),
        ("not accepted", waiting(flow, not_accepted=not_accepted(flow))),
        ("happened", waiting(flow, door=Door.SOMETHING_HAPPENED)),
        ("stopped", waiting(flow, stopped=ended(flow, Stopped, reason="a stop"))),
        ("cancelled", waiting(flow, cancelled=ended(flow, Cancelled))),
        ("closed", waiting(flow, closed=ended(flow, Closed))),
        ("door unread", waiting(flow, door=None)),
        *((name, waiting(flow, **changed)) for name, changed in UNJUDGED.items()),
    ]


@pytest.mark.parametrize(
    "here", [pytest.param(here, id=name) for name, here in agreement_places(FLOW)]
)
def test_next_move_waits_exactly_when_the_client_may_answer(here):
    may_answer = refusal_to_accept(here) is None
    try:
        then = next_move(here, here.line.outcome, BUDGET)
    except UnstatedCaseError:
        then = None
    assert isinstance(then, Wait) is may_answer


def test_next_move_refuses_by_name_a_wait_the_client_cant_answer(flow):
    """Work that's stopped has no wait: the conveyor never reaches it, and `next_move` says so."""
    here = waiting(flow, stopped=ended(flow, Stopped, reason="a stop"))
    with pytest.raises(UnstatedCaseError, match=CantAccept.STOPPED.value):
        next_move(here, Outcome.DONE, BUDGET)


@pytest.mark.parametrize("round", [None, ROUND])
@pytest.mark.parametrize("changed", UNJUDGED.values(), ids=UNJUDGED.keys())
def test_each_case_next_move_refuses_is_couldnt_read_with_its_message(changed, round):
    """`next_move` refuses each by name, and the helper, which is the wait's one home, gives
    couldn't check with the same message: SDS can't judge such a record (build quality 2)."""
    here = waiting(FLOW, **changed)
    assert here.line is not None
    with pytest.raises(UnstatedCaseError) as refused:
        next_move(here, here.line.outcome, BUDGET)
    found = refusal_to_accept(here, round)
    assert isinstance(found, CouldntRead)
    assert found.reason == str(refused.value)


# Where the helper judges the three cases among the others.

ENDS_FIRST = {
    CantAccept.STOPPED: ({"stopped": ended(FLOW, Stopped, reason="a stop")}, ROUND),
    CantAccept.CANCELLED: ({"cancelled": ended(FLOW, Cancelled)}, ROUND),
    CantAccept.CLOSED: ({"closed": ended(FLOW, Closed)}, ROUND),
    CantAccept.FINISHED: ({"stage": LAST, "line": line(FLOW, stage=LAST)}, ROUND),
    CantAccept.NOT_WAITING: ({"stage": Stage.MAKE, "line": None}, ROUND),
    CantAccept.NOT_THIS_ROUND: ({}, ROUND + 1),
}


@pytest.mark.parametrize("case", UNJUDGED.values(), ids=UNJUDGED.keys())
@pytest.mark.parametrize("why", ENDS_FIRST, ids=lambda why: why.name)
def test_a_case_is_judged_after_the_work_ends_and_after_where_and_when_it_waits(case, why):
    changed, round = ENDS_FIRST[why]
    here = replace(waiting(FLOW, **case), **changed)
    assert refusal_to_accept(here, round) is why


@pytest.mark.parametrize("case", UNJUDGED.values(), ids=UNJUDGED.keys())
@pytest.mark.parametrize(
    "answer",
    [{"accepted": True}, {"not_accepted": not_accepted(FLOW)}],
    ids=["accepted", "not accepted"],
)
def test_a_case_is_judged_before_an_answer_the_round_holds(case, answer):
    found = refusal_to_accept(waiting(FLOW, **case, **answer))
    assert isinstance(found, CouldntRead)


def test_with_the_door_and_the_approval_unread_the_door_is_named_in_both(flow):
    here = waiting(flow, door=None, approved_by=None)
    door = "Intake's door couldn't be read"
    with pytest.raises(UnstatedCaseError, match=door):
        next_move(here, Outcome.DONE, BUDGET)
    found = refusal_to_accept(here)
    assert isinstance(found, CouldntRead)
    assert found.reason == door


@pytest.mark.parametrize(
    ("case", "message"),
    [
        (UNJUDGED[name], MESSAGES[name])
        for name in ("no done line at Decide", "a candidate and nothing checked")
    ],
    ids=["no done line at Decide", "a candidate and nothing checked"],
)
def test_next_move_names_a_case_before_an_unread_door(case, message):
    """As it did before the helper judged the cases: only the approval waits for the door."""
    here = waiting(FLOW, door=None, **case)
    assert here.line is not None
    with pytest.raises(UnstatedCaseError, match=message):
        next_move(here, here.line.outcome, BUDGET)


@pytest.mark.parametrize("outcome", [Outcome.DONE, Outcome.NOTHING_NEEDED])
@pytest.mark.parametrize(
    "case",
    [UNJUDGED["approval unread"], {"made": Outcome.DONE}],
    ids=["approval unread", "Make made a candidate"],
)
def test_the_second_and_third_cases_are_refused_only_at_verify(case, outcome):
    here = waiting(FLOW, stage=Stage.MAKE, line=None, **case)
    assert next_move(here, outcome, BUDGET) == MoveTo(Stage.VERIFY, ROUND)
