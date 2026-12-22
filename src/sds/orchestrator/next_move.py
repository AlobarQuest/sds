"""What happens next, from where the work stands and the outcome alone.

When Decide says nothing was needed, the work changes nothing (rule 6). No later stage runs before
Watch and report: each gets a "nothing was needed" line, and the work moves to Watch and report,
with no acceptance (D-97).

Every ending moves the work to Watch and report, which runs and gives its own line: the round
branches the work's record names, deleted or left, or that nothing was needed (D-148). Only the
stages between where the work ended and Watch and report get a "nothing was needed" line here.

Work the Warden closed or the client cancelled at Make or later moves to Watch and report too
(`after_the_end`), whatever line the stage where it stood holds, and with none. Each stage strictly
after that one and before Watch and report that holds no line in the round gets a "nothing was
needed" line, whose reason is the close or the cancel. The stage where it stood keeps only its
close or its cancel. A close or a cancel before Make ends the work where it stands, and nothing
moves it.

Work someone asked for waits at Verify for the client's acceptance, whatever approved it (rule 10).
It waits only when `sds.orchestrator.accepting` says the client may answer; any other case there is
refused by name.
Work that something happened to start is accepted by SDS's check at Verify, whatever approved it:
a directive, a house rule, or the client at Decide. The record names that acceptance as a
machine's (rule 31).

In a round rebuilt because the default branch moved, work someone asked for whose Verify line says
the change is the same as the round the client accepted goes to Release, accepted as the same
change: SDS's check is the round's acceptance, a machine's (D-136). A client's answer the record
holds in the round is read first. A different change, or one that couldn't be compared, waits for
the client, as any round does (D-139). Verify's line saying the same in a round that isn't rebuilt,
or for work something happened to start, is a case the model doesn't state.

When Verify's failed line says the proposal is out of date, the work ends with no further round and
no alert: Release gets a "nothing was needed" line, and Watch and report runs (D-124).

When a rebuilt round's Make line and Verify line each say nothing was needed, a rebuild found
nothing left to change, and the work ends, for either door, with no further round, no alert, and no
acceptance: Release gets a "nothing was needed" line that says the change was already on the
default branch and names the round, and Watch and report runs. It never says the change was live:
SDS didn't read what the app runs (D-167). It's judged before any answer or acceptance the round
holds. A rebuilt round with no Make line goes on as any rebuilt round does.

When Release's failed line says the default branch moved after Verify, the work goes round again:
to Make in the next round, with no stage accounted for. The budget isn't asked for that round, since
a rebuild that needs no model doesn't count against rule 37's budget; a model call at Make is still
refused over budget. Any other failed Release is a case the model doesn't state.

When the client doesn't accept the result of a round of work they asked for, the work ends as a
refusal ends it, with no further round and no alert: Release gets a "nothing was needed" line that
says the client didn't accept that round, and Watch and report runs (D-132). Work something
happened to start never reads it, since SDS's check is its acceptance.

When Intake's "nothing was needed" line says SDS doesn't take change requests, the work ends: every
later stage before Watch and report gets a "nothing was needed" line that says why, and Watch and
report runs, with no alert. Propose's and Make's say the same for a request that was past Intake
already, and end it the same way; Decide's needs no fact, since its "nothing was needed" always ends
the work.

When Propose's "nothing was needed" line says the client's version limit stops the dependency
update (D-137), or that the update is held (D-156), the work ends with no further round and no
alert: every later stage before Watch and report, Decide included, gets a "nothing was needed" line
that says why, and Watch and report runs. The work changes nothing, so Decide's line is the one
rule 6 allows. Propose's "nothing was needed" without that fact moves on as before, and a failed
Propose is a case the model doesn't state.

When Make's "nothing was needed" line says the dependency was already at the approved version, since
the install changed nothing and the starting commit's lock file held that version (D-165), the work
ends in any round, as Propose's ending does: Verify and Release each get a "nothing was needed" line
that says why, and Watch and report runs, with no alert about the ending. Make's "nothing was
needed" without that fact goes on to Verify as before.

A case the model doesn't state is refused by name, and so is a door that couldn't be read. Three
records SDS can't judge are refused with the message `sds.orchestrator.accepting` gives them as
couldn't check, at any forward move: a stage that holds a candidate reached without a done line at
Decide, and, at Verify, Verify's "nothing was needed" after Make made a candidate, or an unread
approval while the door is read.
"""

from collections.abc import Collection
from dataclasses import dataclass

from sds.orchestrator.accepting import (
    CantAccept,
    case_sds_cant_judge,
    rebuilt_change,
    refusal_once_verified,
)
from sds.orchestrator.budget import Budget
from sds.orchestrator.cancelling import CouldntRead
from sds.orchestrator.entries import Cancelled, Outcome
from sds.orchestrator.kind_of_work import (
    DOOR,
    WHY_INTAKE_ENDS_THE_WORK,
    WHY_MAKE_ENDS_THE_WORK,
    WHY_PROPOSE_ENDS_THE_WORK,
    WHY_THE_WORK_ENDS,
    Door,
    KindFact,
    RebuiltChange,
    WhyTheWorkEnds,
)
from sds.orchestrator.place import Place, branch_moved, old_value_back
from sds.orchestrator.stages import LAST, ORDER, Stage, following

# The stages after each one that can end the work and before Watch and report. Each gets a "nothing
# was needed" line when the work ends there; Watch and report runs, and gives its own line (D-148).
AFTER_INTAKE = ORDER[ORDER.index(Stage.INTAKE) + 1 : ORDER.index(LAST)]
AFTER_PROPOSE = ORDER[ORDER.index(Stage.PROPOSE) + 1 : ORDER.index(LAST)]
AFTER_DECIDE = ORDER[ORDER.index(Stage.DECIDE) + 1 : ORDER.index(LAST)]
AFTER_MAKE = ORDER[ORDER.index(Stage.MAKE) + 1 : ORDER.index(LAST)]
AFTER_VERIFY = ORDER[ORDER.index(Stage.VERIFY) + 1 : ORDER.index(LAST)]
# The stages whose "nothing was needed" line ends the work when it says why, by the fact that says
# it, and the stages after each.
_ENDS_WHEN_IT_SAYS_WHY: dict[Stage, tuple[KindFact, tuple[Stage, ...]]] = {
    Stage.INTAKE: (WHY_INTAKE_ENDS_THE_WORK, AFTER_INTAKE),
    Stage.PROPOSE: (WHY_PROPOSE_ENDS_THE_WORK, AFTER_PROPOSE),
    Stage.MAKE: (WHY_MAKE_ENDS_THE_WORK, AFTER_MAKE),
}
# What Release's line says when a rebuilt round had nothing left to change.
ALREADY_ON_DEFAULT_BRANCH = (
    "nothing was left to change in rebuilt round {round}, so the change was already on the default "
    "branch"
)
# Why the stages after a close or a cancel at Make or later needed nothing (D-148).
THE_CLIENT_CANCELLED = "the client cancelled the work"
THE_WARDEN_CLOSED = "the Warden closed the work"


class UnstatedCaseError(Exception):
    """The model doesn't say what happens next. The message names the case."""


@dataclass(frozen=True)
class MoveTo:
    """`accounts_for` are stages that don't run in this round. Each gets a "nothing was needed"
    line before the move. `stage` is never one of them: the stage moved to runs.

    `accepted_by_check` is work something happened to start, going to Release: SDS's check at Verify
    is its acceptance. `accepted_as_the_same_change` is a rebuilt round of work someone asked for,
    going to Release: SDS's same-change check is its acceptance (D-136).

    `because` is the fixed cause the "nothing was needed" lines say, when the stage's outcome isn't
    it. It holds no text from outside SDS.
    """

    stage: Stage
    round: int
    accounts_for: tuple[Stage, ...] = ()
    accepted_by_check: bool = False
    accepted_as_the_same_change: bool = False
    because: str | None = None


@dataclass(frozen=True)
class Wait:
    reason: str


@dataclass(frozen=True)
class Stop:
    reason: str
    accounts_for: tuple[Stage, ...] = ()


@dataclass(frozen=True)
class Finish:
    pass


Next = MoveTo | Wait | Stop | Finish


def next_move(place: Place, outcome: Outcome, budget: Budget) -> Next:
    if outcome in (Outcome.DONE, Outcome.NOTHING_NEEDED):
        return _forward(place, outcome)
    if outcome is Outcome.FAILED:
        return _after_a_failure(place, budget)
    raise UnstatedCaseError(f"{place.stage.value} gave back {outcome}, which doesn't end it")


def after_the_end(place: Place, lined: Collection[Stage]) -> MoveTo:
    """Where work closed or cancelled at Make or later moves while it stands before Watch and
    report. `lined` are the stages that hold a line in this round: a stop at Make for the budget
    accounted for Verify before it, and that line stays the only one (rule 37)."""
    ended = place.ended
    if ended is None or place.ends_at_once or place.stage is LAST:
        raise ValueError(
            f"{place.work} isn't closed or cancelled at Make or later, before Watch and report"
        )
    later = ORDER[ORDER.index(ended.stage) + 1 : ORDER.index(LAST)]
    because = THE_CLIENT_CANCELLED if isinstance(ended, Cancelled) else THE_WARDEN_CLOSED
    accounts_for = tuple(stage for stage in later if stage not in lined)
    return MoveTo(LAST, place.round, accounts_for=accounts_for, because=because)


def _forward(place: Place, outcome: Outcome) -> Next:
    case = case_sds_cant_judge(place, outcome)
    if case is not None:
        raise UnstatedCaseError(case)
    stage = place.stage
    ended = _ends_it(place, outcome)
    if ended is not None:
        return ended
    if stage is Stage.DECIDE and outcome is Outcome.NOTHING_NEEDED:
        return MoveTo(LAST, place.round, accounts_for=AFTER_DECIDE)
    if stage is LAST:
        return Finish()
    if stage is not Stage.VERIFY:
        return MoveTo(following(stage), place.round)
    return _after_verify(place, outcome)


def _after_verify(place: Place, outcome: Outcome) -> Next:
    """What follows Verify's done or "nothing was needed" line: an acceptance, the client's not
    accepting, or the wait for the client's answer. A rebuilt round with nothing left to change ends
    first, whatever the record holds of an answer or an acceptance, once its door is read."""
    if _nothing_left_to_change(place, outcome):
        if place.door is None:
            raise UnstatedCaseError(DOOR.unread)
        because = ALREADY_ON_DEFAULT_BRANCH.format(round=place.round)
        return MoveTo(LAST, place.round, accounts_for=AFTER_VERIFY, because=because)
    the_same = _the_same_change(place)
    if _sds_check_accepts(place):
        return MoveTo(Stage.RELEASE, place.round, accepted_by_check=True)
    if place.not_accepted is not None:
        because = f"the client didn't accept round {place.round}"
        return MoveTo(LAST, place.round, accounts_for=AFTER_VERIFY, because=because)
    if place.accepted:
        return MoveTo(Stage.RELEASE, place.round)
    if the_same:
        return MoveTo(Stage.RELEASE, place.round, accepted_as_the_same_change=True)
    why = refusal_once_verified(place, outcome)
    if why is None:
        return Wait("Release waits for the client's acceptance")
    raise UnstatedCaseError(f"Verify has its line, and {_reason(why)}")


def _nothing_left_to_change(place: Place, outcome: Outcome) -> bool:
    """A rebuilt round in which Make's line and Verify's line each say nothing was needed. Verify's
    "nothing was needed" after Make's done line is refused before this, by `case_sds_cant_judge`."""
    return (
        place.round in place.rebuilt_rounds
        and outcome is Outcome.NOTHING_NEEDED
        and place.made is Outcome.NOTHING_NEEDED
    )


def _reason(why: CantAccept | CouldntRead) -> str:
    return why.value if isinstance(why, CantAccept) else why.reason


def _sds_check_accepts(place: Place) -> bool:
    """Work someone asked for is accepted by the client. Work something happened to start is
    accepted by SDS's check (rule 10). Only the door decides; what approved the work was read
    before, by `case_sds_cant_judge`."""
    if place.door is None:
        raise UnstatedCaseError(DOOR.unread)
    return place.door is Door.SOMETHING_HAPPENED


def _the_same_change(place: Place) -> bool:
    """Whether Verify's line says the rebuilt round's change is the same as the round the client
    accepted. It says so only in a rebuilt round of work someone asked for; anywhere else, it's
    refused by name, before SDS's check of other work is read. A door that couldn't be read is named
    first."""
    if rebuilt_change(place) is not RebuiltChange.THE_SAME:
        return False
    if place.door is None:
        raise UnstatedCaseError(DOOR.unread)
    said = "Verify's line says the rebuilt change is the same"
    if place.door is not Door.SOMEONE_ASKED:
        raise UnstatedCaseError(f"{said}, for work something happened to start")
    if place.round not in place.rebuilt_rounds:
        raise UnstatedCaseError(f"{said}, in a round that isn't rebuilt")
    return True


def _after_a_failure(place: Place, budget: Budget) -> Next:
    """A failed round is an entry at Make and at Verify. A Verify line that says the proposal is
    out of date ends the work, whatever the budget says (D-124). A Release line that says the
    default branch moved starts a rebuilt round, whatever the budget says. A Release line that says
    a rotation's old value is back starts the next round, under the budget."""
    if place.stage is Stage.MAKE:
        return _next_round(place, budget, (Stage.VERIFY,))
    if place.stage is Stage.VERIFY and _out_of_date(place):
        return MoveTo(LAST, place.round, accounts_for=AFTER_VERIFY)
    if place.stage is Stage.VERIFY:
        return _next_round(place, budget, ())
    if place.stage is Stage.RELEASE and branch_moved(place.line):
        return MoveTo(Stage.MAKE, place.round + 1)
    if place.stage is Stage.RELEASE and old_value_back(place.line):
        return _next_round(place, budget, ())
    raise UnstatedCaseError(f"{place.stage.value} failed")


def _ends_it(place: Place, outcome: Outcome) -> MoveTo | None:
    """The move to Watch and report, when Intake, Propose, or Make needed nothing and its line
    says why: at each, SDS doesn't take change requests; at Propose, the client's version limit
    stops it, or the update is held; at Make, the dependency was already at the approved version.
    None otherwise."""
    ends = _ENDS_WHEN_IT_SAYS_WHY.get(place.stage)
    if ends is None or outcome is not Outcome.NOTHING_NEEDED or place.line is None:
        return None
    fact, after = ends
    why = fact.read(place.line.facts)
    if why is None:
        return None
    return MoveTo(LAST, place.round, accounts_for=after, because=why.value)


def _out_of_date(place: Place) -> bool:
    if place.line is None:
        return False
    return WHY_THE_WORK_ENDS.read(place.line.facts) is WhyTheWorkEnds.THE_PROPOSAL_IS_OUT_OF_DATE


def _next_round(place: Place, budget: Budget, accounts_for: tuple[Stage, ...]) -> Next:
    refused = budget.refuses_a_round(place)
    if refused is not None:
        return Stop(refused, accounts_for)
    return MoveTo(Stage.MAKE, place.round + 1, accounts_for)
