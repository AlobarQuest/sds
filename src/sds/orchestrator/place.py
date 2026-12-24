"""Where a piece of work stands, read from its record and from nothing else."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sds.make.candidate import Candidate
from sds.members_and_directives.kinds_of_change import BACKUP, RESTART
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import ModelCall, PersonCall
from sds.orchestrator.entries import (
    FROM_MAKE,
    FROM_RELEASE,
    Accepted,
    Answered,
    Called,
    CameToTheWarden,
    Cancelled,
    Closed,
    DraftTried,
    Entry,
    Expired,
    Happened,
    Held,
    LaunchLeft,
    Lifted,
    Made,
    ModelSendStarted,
    ModelSent,
    Moved,
    NotAccepted,
    Outcome,
    Proposed,
    Replied,
    Requested,
    Retried,
    SecretToRotate,
    StageLine,
    Stopped,
    Stuck,
)
from sds.orchestrator.kind_of_work import (
    APPROVED_BY,
    DOOR,
    WHY_RELEASE_FAILED,
    Approval,
    Door,
    WhyReleaseFailed,
)
from sds.orchestrator.stages import LAST, Stage

# What approved work the client may cancel: the client, or one of their directives (D-109).
THE_CLIENTS = frozenset({Approval.THE_CLIENT, Approval.A_DIRECTIVE})


@dataclass(frozen=True, kw_only=True)
class Place:
    """`made` is Make's outcome in this round. `unanswered` is a call with no reply, and for a call
    that asks the client at Decide, with no answer from the client in its round either. `replied` is
    the latest reply at the stage and round where the work stands: the Warden's retry of work
    waiting at Make, at Verify, or at Release names its call (D-144, D-145, D-165), and so does the
    retry of work waiting at Watch and report on a failed health read, which is that read's reply
    (D-157 A).

    `door` and `approved_by` are what Intake's and Decide's lines say, or None when they couldn't be
    read. `accepted` is a person at the client's acceptance, for this round, and `not_accepted` is
    their not accepting it (D-132). Each counts only once Verify has its line in the round, and the
    first of the two that counts stands, so at most one of them is set.

    `release_started` is whether Release has started (`_release_started`): for work never held,
    whether it has arrived at Release or a later stage; for held work, whether it has in a round
    after its last held round, so held work hasn't, from the hold until the retry's Release starts
    (D-156). `cancelled` is the client's cancel, when it came before Release started, read from the
    entries before it, before the Warden's close, and before Decide's line named an approval that
    isn't the client's or can't be read, whether or not a stop came before it.
    `closed` is the Warden's close, when it came before a cancel that counts, whether or not a stop
    came before it, at any stage (D-150). A cancel added after any of them, or a close added after a
    cancel that counts, lost the race to it, and has no effect, so at most one of the two is set.

    `stopped` is the first stop after the cancel or the close that counts, or the first stop when
    neither does: each lifts every stop before it, and a stop after it still shows. A stop after the
    end shows until the Warden's retry lifts it (D-153): a `Retried`
    that names the stop, at its stage, round, and name, and comes after it (`lifting_retries`).
    Then Watch and report runs again, or the work goes on there from an earlier stage, which doesn't
    run again; and a later stop at the place is a new one. `stops_here` counts every stop there,
    lifted or not.

    `closed_again` is the Warden's second close (D-153): the first second close in the record that
    names what `stop_a_second_close_names` gives where the work, read from the entries before it,
    stood, at the close's own stage and round. A second close that names
    another stop has no effect. It ends the work where it
    stands, so no stop shows after it, and a retry after it lifts nothing and restarts nothing.
    `closed` stays the first close, and `cancelled` the cancel, for their readers;
    `closed_by_the_warden` says whether either close is set.

    `came_to_the_warden` is the entry that says the request came to the Warden, and `proposed` is
    the proposal version, each when it's where the work stands: at Propose, in this round.

    `stuck` is the last entry that says the work is stuck, at the stage and round where the work
    stands, that no `Retried` there names: at a stage in `entries.STUCK_AT`, Make (D-165), Release
    (D-127), or Watch and report (D-158). Once the Warden retries, the work isn't stuck, until a
    later `Stuck` in the round. Any other `Retried` after a stop has no effect, unless the client's
    cancel came between them, and none keeps the Warden's close from counting.

    `held` is the entry that says the change is held, rolled back or with nothing rolled back, at
    the stage and round where the work stands: at Watch and report, in this round (rule 36, D-154).
    `lifted` is the Warden's lift of the hold, at the same stage and round (D-156). The `Held` entry
    stays, and `held` with it; the work goes round again at Make once the conveyor reads the lift,
    and then neither is set, since both are of the round before.

    `limit_counts_from` is when the time limit counts from at this stage and round: the later of
    `arrived_at` and the `at` of the Warden's last retry here that counts (D-135, D-146, D-165). A
    retry counts when a `Stuck`, a `Replied`, or, at Propose, a `DraftTried` here of its name comes
    before it in the record (a reply at Watch and report is the failed health read's, D-157 A), and
    it comes before `closed`, and before any stop or after a cancel and before any stop since; a
    retry that lifts a stop here counts too, when it
    comes before `closed_again` (D-153). A retry that doesn't count restarts nothing, and SDS's own
    tries never do. `where_it_stands` always sets it; None is for a place built some other way.

    `launches_left` are the work's `LaunchLeft` entries, one for each round whose launch Make left
    for the landlord's time limit, in round order, wherever the work stands now (D-165): the one
    home of whether a launch was left, which the alarm reads.

    `model_calls` and `cost` are what models have used at Make, over the whole work.

    `rebuilt_rounds` are the rounds that started because Release's line in the round before failed
    saying the default branch moved (`branch_moved`). A fact that's missing or can't be read counts
    as no rebuild, and so does a branch move in the last round, until the next round starts.
    """

    work: str
    stage: Stage
    round: int
    arrived_at: datetime
    limit_counts_from: datetime | None = None
    line: StageLine | None = None
    unanswered: Called | None = None
    replied: Replied | None = None
    came_to_the_warden: CameToTheWarden | None = None
    proposed: Proposed | None = None
    stopped: Stopped | None = None
    stops_here: int = 0
    stuck: Stuck | None = None
    held: Held | None = None
    lifted: Lifted | None = None
    cancelled: Cancelled | None = None
    closed: Closed | None = None
    closed_again: Closed | None = None
    release_started: bool = False
    decided: Outcome | None = None
    made: Outcome | None = None
    door: Door | None = None
    approved_by: Approval | None = None
    accepted: bool = False
    not_accepted: NotAccepted | None = None
    model_calls: int = 0
    cost: int = 0
    rebuilt_rounds: tuple[int, ...] = ()
    launches_left: tuple[LaunchLeft, ...] = ()

    @property
    def ended(self) -> Cancelled | Closed | None:
        """The cancel or the close that counts, if either does."""
        return self.cancelled if self.cancelled is not None else self.closed

    @property
    def closed_by_the_warden(self) -> bool:
        """Whether the Warden closed the work, by a first close or a second close (D-153)."""
        return self.closed is not None or self.closed_again is not None

    @property
    def ends_at_once(self) -> bool:
        """Whether a cancel or a close ends the work where it stands, with no later line: one
        before Make, or the Warden's second close (D-153). Work closed or cancelled at Make or later
        goes on to Watch and report (D-148)."""
        if self.closed_again is not None:
            return True
        return self.ended is not None and self.ended.stage not in FROM_MAKE

    @property
    def held_unlifted(self) -> Held | None:
        """The hold here, while the Warden hasn't lifted it (D-156): held work waits for the Warden,
        and the Warden may close it."""
        return self.held if self.lifted is None else None

    @property
    def rolling_back(self) -> bool:
        """Whether the app is back on the commit before the merge, and the default branch follows it
        or already has (D-154): the change is held here, rolled back, and the Warden neither lifted
        the hold nor closed the work. The client's cancel doesn't stop it, since the branch still
        holds the failed release."""
        held = self.held_unlifted
        return held is not None and held.commit is not None and not self.closed_by_the_warden

    @property
    def finished(self) -> bool:
        if self.stage is not LAST or self.line is None:
            return False
        return self.line.outcome in (Outcome.DONE, Outcome.NOTHING_NEEDED)

    @property
    def at_its_end(self) -> bool:
        """Whether nothing is left for SDS to do with the work itself: it ended at once, or it's
        finished and no stop shows. Only an entry added to it changes that, though a station may
        still give the reply to a call of work that ended at once (`conveyor.Step`)."""
        return self.ends_at_once or (self.finished and self.stopped is None)


def where_it_stands(work: str, entries: Sequence[Entry]) -> Place | None:
    """None when the work hasn't entered the flow."""
    if any(entry.work != work for entry in entries):
        raise ValueError(f"the record gave entries about work that isn't {work}")
    arrivals = [entry for entry in entries if isinstance(entry, Moved)]
    if not arrivals:
        return None
    arrival = arrivals[-1]
    stage, round = arrival.stage, arrival.round
    ended = _ended(entries)
    closed = ended if isinstance(ended, Closed) else None
    again = _closed_again(entries, ended)
    lifts = _lifting_retries(_before(entries, again), ended)
    answer = clients_answer(entries, round)
    return Place(
        work=work,
        stage=stage,
        round=round,
        arrived_at=arrival.at,
        limit_counts_from=_limit_counts_from(entries, arrival, ended, lifts),
        line=_line(entries, stage, round),
        unanswered=_unanswered(entries, stage, round),
        replied=_last(entries, Replied, stage, round),
        came_to_the_warden=_here(entries, CameToTheWarden, stage, round),
        proposed=proposed_here(entries, stage, round),
        stopped=None if again is not None else _stop_that_shows(entries, ended, lifts),
        stops_here=sum(
            isinstance(entry, Stopped) and (entry.stage, entry.round) == (stage, round)
            for entry in entries
        ),
        stuck=_stuck(entries, ended, stage, round),
        held=_here(entries, Held, stage, round),
        lifted=_here(entries, Lifted, stage, round),
        cancelled=ended if isinstance(ended, Cancelled) else None,
        closed=closed,
        closed_again=again,
        release_started=_release_started(entries),
        decided=_outcome(entries, Stage.DECIDE, 1),
        made=_outcome(entries, Stage.MAKE, round),
        door=_door(entries),
        approved_by=_approved_by(entries),
        accepted=isinstance(answer, Accepted),
        not_accepted=answer if isinstance(answer, NotAccepted) else None,
        model_calls=_model_calls(entries),
        cost=_cost(entries),
        rebuilt_rounds=_rebuilt_rounds(entries),
        launches_left=_launches_left(entries),
    )


def stop_on_ended_work(place: Place) -> Stopped | None:
    """The stop that shows on work closed or cancelled, at Make or later, at the stage and round
    where the work stands: the Warden's retry lifts it, and the Warden's second close ends the work
    there (D-153). A stop shows on ended work only when it came after the end (`Place.stopped`)."""
    stopped = place.stopped
    if stopped is None or place.ended is None or place.stage not in FROM_MAKE:
        return None
    return stopped if (stopped.stage, stopped.round) == (place.stage, place.round) else None


def stop_the_warden_may_act_on(place: Place) -> Stopped | None:
    """`stop_on_ended_work`, at Watch and report alone. The last release can't read a retry or a
    second close that names a stop at an earlier stage, so the Warden's acts add neither until it
    does (rule 29)."""
    return stop_on_ended_work(place) if place.stage is Stage.WATCH_AND_REPORT else None


def stop_a_second_close_names(place: Place) -> int | None:
    """The number a second close that counts here names, or None when none counts (D-153): the stop
    on ended work (`stop_on_ended_work`); or, at Watch and report, where ended work may wait past
    its time limit with no stop, the next stop's, which no stop there has. So one that comes after a
    retry lifted the stop it names has no effect, and one that a stop of its number came in before
    ends that stop."""
    stop = stop_on_ended_work(place)
    if stop is not None:
        return stop.number
    waits = place.stage is Stage.WATCH_AND_REPORT and place.ended is not None
    if not waits or place.stopped is not None or place.finished:
        return None
    return place.stops_here + 1


def first_entry(work: str, entries: Sequence[Entry]) -> Requested | Happened | None:
    """The work's first entry: the one `Requested` or `Happened` among `entries` whose work is
    `work`, through either door.

    None when there's no such entry, when there's more than one, or when its member is empty. None
    rather than an error: the record's own checks refuse those cases, and a work with no first
    entry of its own names no member.
    """
    firsts = [
        entry
        for entry in entries
        if isinstance(entry, (Requested, Happened)) and entry.work == work
    ]
    if len(firsts) != 1:
        return None
    first = firsts[0]
    if type(first.member) is not str or not first.member.strip():
        return None
    return first


def branch_moved(line: StageLine | None) -> bool:
    """Whether the line is Release's, failed, and says the default branch moved."""
    if line is None or line.stage is not WHY_RELEASE_FAILED.stage:
        return False
    if line.outcome not in WHY_RELEASE_FAILED.only_when:
        return False
    return WHY_RELEASE_FAILED.read(line.facts) is WhyReleaseFailed.THE_DEFAULT_BRANCH_MOVED


def old_value_back(line: StageLine | None) -> bool:
    """Whether the line is Release's, failed, and says a rotation's old value is back."""
    if line is None or line.stage is not WHY_RELEASE_FAILED.stage:
        return False
    if line.outcome not in WHY_RELEASE_FAILED.only_when:
        return False
    return WHY_RELEASE_FAILED.read(line.facts) is WhyReleaseFailed.THE_OLD_VALUE_IS_BACK


def restart_of(work: str, entries: Sequence[Entry]) -> Happened | None:
    """The work's first entry, when it's a fact's work whose kind of change is a restart of a
    member's app (house rule 4)."""
    first = first_entry(work, entries)
    return first if isinstance(first, Happened) and first.kind == RESTART.name else None


def backup_of(work: str, entries: Sequence[Entry]) -> Happened | None:
    """The work's first entry, when it's a fact's work whose kind of change is a backup of a
    member's databases (house rule 5)."""
    first = first_entry(work, entries)
    return first if isinstance(first, Happened) and first.kind == BACKUP.name else None


def rotation_of(work: str, entries: Sequence[Entry]) -> SecretToRotate | None:
    """The work's `SecretToRotate`, when one, and only one, of `entries` is its own: a rotation's
    work, which names no member, so `first_entry` gives none for it."""
    found = [entry for entry in entries if type(entry) is SecretToRotate and entry.work == work]
    return found[0] if len(found) == 1 else None


def _rebuilt_rounds(entries: Sequence[Entry]) -> tuple[int, ...]:
    rounds = {entry.round for entry in entries if isinstance(entry, Moved)}
    return tuple(
        sorted(
            round + 1
            for round in rounds
            if round + 1 in rounds and branch_moved(_line(entries, Stage.RELEASE, round))
        )
    )


def _launches_left(entries: Sequence[Entry]) -> tuple[LaunchLeft, ...]:
    """The record holds one a round, so round order is one each."""
    left = (entry for entry in entries if isinstance(entry, LaunchLeft))
    return tuple(sorted(left, key=lambda entry: entry.round))


def _release_started(entries: Sequence[Entry]) -> bool:
    """Whether the work has moved into Release, or a later stage, in a round after its last held
    round; for work never held, in any round (D-156). Rounds count from 1."""
    last_hold = max((entry.round for entry in entries if isinstance(entry, Held)), default=0)
    return any(
        isinstance(entry, Moved) and entry.stage in FROM_RELEASE and entry.round > last_hold
        for entry in entries
    )


def _ended(entries: Sequence[Entry]) -> Cancelled | Closed | None:
    """The first cancel or close in the record that counts.

    Each counts whether or not a stop came before it: the Warden may close stopped work at any stage
    (D-150), and the client may cancel it. The second close is never the first (D-153). A cancel
    counts if nothing that ends the client's say came before it: the
    start of Release (`_release_started`, read from the entries before the cancel), or Decide's line
    naming an approval that isn't the client's, or whose approval can't be read (rule 8). A cancel
    that doesn't count has no effect. A later one counts only when Release hadn't started in the
    entries before it, which for held work is from the hold until the retry's Release starts
    (D-156); nothing else that came before it goes away.
    """
    for number, entry in enumerate(entries):
        if isinstance(entry, Closed) and not entry.second:
            return entry
        if isinstance(entry, Cancelled) and _cancel_counts(entries[:number]):
            return entry
    return None


def _stop_that_shows(
    entries: Sequence[Entry], ended: Cancelled | Closed | None, lifts: Sequence[Retried]
) -> Stopped | None:
    """The first stop after the cancel or the close that counts, or the first stop when neither
    does, that no retry lifts."""
    after = 0 if ended is None else _position(entries, ended) + 1
    lifted = {_what_it_names(retry) for retry in lifts}
    return next(
        (
            entry
            for entry in entries[after:]
            if isinstance(entry, Stopped) and (entry.stage, entry.round, entry.name) not in lifted
        ),
        None,
    )


def lifting_retries(entries: Sequence[Entry]) -> tuple[Retried, ...]:
    """The Warden's retries that lift a stop (D-153), in the order they were added: only those
    before the second close."""
    ended = _ended(entries)
    return _lifting_retries(_before(entries, _closed_again(entries, ended)), ended)


def _closed_again(entries: Sequence[Entry], ended: Cancelled | Closed | None) -> Closed | None:
    """The first second close that names what `stop_a_second_close_names` gives where the work, read
    from the entries before it, stood, at that place (D-153)."""
    if ended is None:
        return None
    for number, entry in enumerate(entries):
        if not (isinstance(entry, Closed) and entry.second):
            continue
        before = where_it_stands(ended.work, entries[:number])
        if before is not None and (entry.stage, entry.round, entry.ends_stop) == (
            before.stage,
            before.round,
            stop_a_second_close_names(before),
        ):
            return entry
    return None


def _before(entries: Sequence[Entry], entry: Entry | None) -> Sequence[Entry]:
    """The entries before `entry`, or all of them when it's None."""
    return entries if entry is None else entries[: _position(entries, entry)]


def _lifting_retries(
    entries: Sequence[Entry], ended: Cancelled | Closed | None
) -> tuple[Retried, ...]:
    """Each `Retried` that names a stop, at its stage, round, and name, that comes after `ended`
    and before the retry. A stop's name is new at its place, so a retry names one stop."""
    if ended is None:
        return ()
    stops: set[tuple[Stage, int, str]] = set()
    lifts = []
    for entry in entries[_position(entries, ended) + 1 :]:
        if isinstance(entry, Stopped):
            stops.add((entry.stage, entry.round, entry.name))
        elif isinstance(entry, Retried) and entry.names_a_stop and _what_it_names(entry) in stops:
            lifts.append(entry)
    return tuple(lifts)


def _what_it_names(retried: Retried) -> tuple[Stage, int, str]:
    return retried.stage, retried.round, retried.name


def _first_stop(entries: Sequence[Entry]) -> int | None:
    """Where the first stop is among the entries, whatever its stage and round. None when
    there's no stop."""
    return next(
        (number for number, entry in enumerate(entries) if isinstance(entry, Stopped)), None
    )


def _while_not_stopped(
    entries: Sequence[Entry], ended: Cancelled | Closed | None
) -> Sequence[Entry]:
    """The entries before any stop, and, when a cancel lifted one, those after the cancel and before
    any stop since: held work the client cancelled still rolls back (`Place.rolling_back`), so the
    Warden still retries it. After a
    close, only a retry that lifts a stop counts."""
    first = _first_stop(entries)
    if first is None or not isinstance(ended, Cancelled) or _position(entries, ended) < first:
        return entries[:first]
    after = entries[_position(entries, ended) :]
    return (*entries[:first], *after[: _first_stop(after)])


def _cancel_counts(before: Sequence[Entry]) -> bool:
    return not _release_started(before) and not _approved_by_another(before)


def _approved_by_another(entries: Sequence[Entry]) -> bool:
    """Whether Decide's line says the work was approved, and not by the client or a directive."""
    line = _line(entries, APPROVED_BY.stage, 1)
    if line is None or line.outcome not in APPROVED_BY.only_when:
        return False
    return _approved_by(entries) not in THE_CLIENTS


def _line(entries: Sequence[Entry], stage: Stage, round: int) -> StageLine | None:
    for entry in entries:
        if isinstance(entry, StageLine) and (entry.stage, entry.round) == (stage, round):
            return entry
    return None


def proposed_here(entries: Sequence[Entry], stage: Stage, round: int) -> Proposed | None:
    """The proposal version at this stage and round. Only Propose holds one."""
    return _here(entries, Proposed, stage, round)


def retried_here(entries: Sequence[Entry], stage: Stage, round: int) -> tuple[Retried, ...]:
    """The Warden's retries at this stage and round, in the order they were added."""
    return tuple(
        entry
        for entry in entries
        if isinstance(entry, Retried) and (entry.stage, entry.round) == (stage, round)
    )


def _stuck(
    entries: Sequence[Entry], ended: Cancelled | Closed | None, stage: Stage, round: int
) -> Stuck | None:
    """The last `Stuck` here, at any stage in `STUCK_AT`, whose call name no `Retried` here that
    came while the work wasn't stopped names."""
    counted = _while_not_stopped(entries, ended)
    retried = {entry.call_name for entry in retried_here(counted, stage, round)}
    return next(
        (
            entry
            for entry in reversed(entries)
            if isinstance(entry, Stuck)
            and (entry.stage, entry.round) == (stage, round)
            and entry.call_name not in retried
        ),
        None,
    )


def _limit_counts_from(
    entries: Sequence[Entry],
    arrival: Moved,
    ended: Cancelled | Closed | None,
    lifts: Sequence[Retried],
) -> datetime:
    """The later of the arrival and the last retry here that counts. Positions in the record, not
    times, say what comes before what: a retry counts while the work isn't stopped and before the
    close, or when it lifts a stop, which comes after the end (D-153)."""
    counted = _while_not_stopped(entries, ended)
    if isinstance(ended, Closed):
        counted = counted[: _position(entries, ended)]
    # At Watch and report a retry of a stuck entry (D-158) and one that lifts a stop (D-153) can
    # both be here, so the last of them is found by its position in the record.
    retries = [
        *(
            retry
            for retry in retried_here(counted, arrival.stage, arrival.round)
            if _answers_what_it_names(counted, retry)
        ),
        *(retry for retry in lifts if (retry.stage, retry.round) == (arrival.stage, arrival.round)),
    ]
    if not retries:
        return arrival.at
    last = max(retries, key=lambda retry: _position(entries, retry))
    return max(arrival.at, last.at)


def _answers_what_it_names(entries: Sequence[Entry], retried: Retried) -> bool:
    """Whether a `Stuck`, at Make, Release, or Watch and report (D-135, D-158, D-165), a `Replied`
    there or at Verify (D-146; at Watch and report, the failed health read's, D-157 A), or a
    `DraftTried` at Propose, of the retry's name, at its stage and round, comes before it."""
    return any(
        isinstance(entry, (Stuck, Replied, DraftTried))
        and (entry.stage, entry.round, entry.name) == (retried.stage, retried.round, retried.name)
        for entry in entries[: _position(entries, retried)]
    )


def _position(entries: Sequence[Entry], entry: Entry) -> int:
    """Where this very entry is among the entries, found by identity, since two entries may be
    equal."""
    return next(number for number, kept in enumerate(entries) if kept is entry)


def _here[E: Entry](entries: Sequence[Entry], kind: type[E], stage: Stage, round: int) -> E | None:
    for entry in entries:
        if isinstance(entry, kind) and (entry.stage, entry.round) == (stage, round):
            return entry
    return None


def _last[E: Entry](entries: Sequence[Entry], kind: type[E], stage: Stage, round: int) -> E | None:
    return _here(tuple(reversed(entries)), kind, stage, round)


def _outcome(entries: Sequence[Entry], stage: Stage, round: int) -> Outcome | None:
    line = _line(entries, stage, round)
    return line.outcome if line else None


def _door(entries: Sequence[Entry]) -> Door | None:
    line = _line(entries, DOOR.stage, 1)
    door = DOOR.read(line.facts) if line else None
    return door if isinstance(door, Door) else None


def _approved_by(entries: Sequence[Entry]) -> Approval | None:
    line = _line(entries, APPROVED_BY.stage, 1)
    if line is None or line.outcome not in APPROVED_BY.only_when:
        return None
    approval = APPROVED_BY.read(line.facts)
    return approval if isinstance(approval, Approval) else None


def _unanswered(entries: Sequence[Entry], stage: Stage, round: int) -> Called | None:
    """The first of `unanswered`."""
    return next(iter(unanswered(entries, stage, round)), None)


def unanswered(entries: Sequence[Entry], stage: Stage, round: int) -> tuple[Called, ...]:
    """Each call here with no reply of its name. A call to a person at the client at Decide is
    answered by the client's answer in its round too, whatever the call's name, and ended by the
    version's expiry there (rule 21)."""
    here = [entry for entry in entries if (entry.stage, entry.round) == (stage, round)]
    answered = {entry.name for entry in here if isinstance(entry, Replied)}
    client_answered = any(isinstance(entry, (Answered, Expired)) for entry in here)
    return tuple(
        entry
        for entry in here
        if isinstance(entry, Called)
        and entry.name not in answered
        and not (client_answered and asks_the_client_at_decide(entry))
    )


def asks_the_client_at_decide(called: Called) -> bool:
    call = called.call
    return (
        called.stage is Stage.DECIDE
        and isinstance(call, PersonCall)
        and call.of is ActorKind.PERSON_AT_THE_CLIENT
    )


def clients_answer(entries: Sequence[Entry], round: int) -> Accepted | NotAccepted | None:
    """The client's answer for its own round: the first acceptance or not accepting that comes
    once Verify has its line. A later answer of either kind in the round has no effect."""
    verified = False
    for entry in entries:
        if entry.round != round:
            continue
        if isinstance(entry, StageLine) and entry.stage is Stage.VERIFY:
            verified = True
        if isinstance(entry, (Accepted, NotAccepted)) and verified:
            return entry
    return None


def round_candidate(entries: Sequence[Entry], round: int) -> Candidate | None:
    """That round's candidate, from its `Made`, or None when the round has none. The record holds
    one `Made` a round. It doesn't judge Make's line; `this_round.candidate` does."""
    return next(
        (entry.candidate for entry in entries if isinstance(entry, Made) and entry.round == round),
        None,
    )


def accepted_round(entries: Sequence[Entry], before: int) -> int | None:
    """The latest round below `before` that the client accepted, as `clients_answer` reads it, or
    None. Only the client's `Accepted` counts, never a machine's acceptance, so a chain of rebuilt
    rounds always names a client's acceptance (D-136)."""
    return next(
        (
            round
            for round in range(before - 1, 0, -1)
            if isinstance(clients_answer(entries, round), Accepted)
        ),
        None,
    )


def _model_calls(entries: Sequence[Entry]) -> int:
    return sum(
        isinstance(entry, Called)
        and entry.stage is Stage.MAKE
        and isinstance(entry.call, ModelCall)
        for entry in entries
    )


def _cost(entries: Sequence[Entry]) -> int:
    """Each model call at Make costs what its sends in the record count (`sends_cost`), or its
    reply's cost when that's more, as from a station that keeps no sends (rule 37)."""
    names = {
        (entry.round, entry.name)
        for entry in entries
        if isinstance(entry, Called)
        and entry.stage is Stage.MAKE
        and isinstance(entry.call, ModelCall)
    }
    sent = sends_cost(entries)
    replied: Counter[tuple[int, str]] = Counter()
    for entry in entries:
        if isinstance(entry, Replied) and entry.stage is Stage.MAKE:
            replied[(entry.round, entry.name)] += entry.reply.cost
    return sum(max(sent[name], replied[name]) for name in names)


def sends_cost(entries: Sequence[Entry]) -> Counter[tuple[int, str]]:
    """What each model call's sends count, by round and call name: each settled send's cost, and
    the most each send may cost that started and was never settled, as when the instance stopped
    before it heard back (rule 37)."""
    settled = {
        (entry.round, entry.call_name, entry.number)
        for entry in entries
        if isinstance(entry, ModelSent)
    }
    counted: Counter[tuple[int, str]] = Counter()
    for entry in entries:
        if isinstance(entry, ModelSent):
            counted[(entry.round, entry.call_name)] += entry.cost
        elif (
            isinstance(entry, ModelSendStarted)
            and (entry.round, entry.call_name, entry.number) not in settled
        ):
            counted[(entry.round, entry.call_name)] += entry.most_cost
    return counted
