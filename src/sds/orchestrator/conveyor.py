"""Move one piece of work along, one act at a time.

A step reads the record, asks the Warden's stop, and does at most one act: a move, one run of a
stage, or one call to a station. Running a step again is safe at every point. Under the Warden's
stop, a step acts on nothing, and only keeps the reply to an ask a station sent before the stop and
holds now (`KeepsReplies`), so the record says what happened. Work cancelled or closed while such an
ask is under way keeps its reply too, and waits for it before it goes on. Work the client cancelled
or the Warden closed before Make, stopped work, and finished work are answered without an act. So is
work that came to the Warden at Propose, once the Warden's stop is clear: it stays at Propose, with
no line, until the Warden acts. So is stuck work, once the Warden's stop is clear: it stays at
Release, and Release doesn't run, until the Warden acts (D-127); or it stays at Watch and report,
and that stage doesn't run, when the rollback after a failed health check is stuck (D-158, D-162,
`sds.watch_and_report.revert`), until the Warden's retry or close, or, for held work the client
cancelled, the retry or the lift of the hold. Closed, it takes the path of other ended work at Watch
and report (D-152, below), and the work ends. Held work whose app was rolled back still runs the
stage, even after the client's cancel, since the default branch has to follow the app
(`Place.rolling_back`): the stage writes the revert, waits for its checks, and moves the branch, and
then gives back held on every step, which adds nothing. Other held work, whose release changed a
setting, so nothing was rolled back (D-154 addition 3), and held work the Warden closed are answered
without an act, once the Warden's stop is clear. All held work stays at Watch and report, with no
line, until the Warden lifts the hold (rule 36, `sds.orchestrator.lift_the_hold`), whether or not
the Warden closed it or the client cancelled it (D-156). The Warden lifts a hold with nothing rolled
back only once the work is closed or cancelled (D-156 change 4).

Once the Warden lifts the hold of held work the Warden closed or the client cancelled, and the
Warden's stop is clear, it isn't tried again: it takes the path of other ended work at Watch and
report (D-152, below), so the stage runs with the work ended and the work ends.

Once the Warden lifts the hold of other held work, and the Warden's stop is clear, the work goes
round again at Make, on the default branch with the revert, as a failed round does (D-156): the step
asks rule 37's budget whether another round may start, as `next_move` does after a failed round, and
moves the work to Make in the next round, by the instance. When the budget refuses the round, the
work is stopped, as an alert, at the held round. The `Held` entry stays in the record (rule 28). The
new round has no acceptance until it gets its own: the client's acceptance and SDS's check's are
each read for their own round.

Work cancelled or closed at Make or later goes on, once the Warden's stop is clear: its later stages
each get a "nothing was needed" line, it moves to Watch and report, and that stage runs and deletes
its round branches (D-148, `next_move.after_the_end`). A stop after the cancel or the close still
stops it, until the Warden's retry lifts it (D-153): then Watch and report runs again, and a kept
reply is used as it is, so a branch already deleted isn't asked again. Lifted at an earlier stage,
the work goes on to Watch and report as above, and the stage it stopped at doesn't run again. Or the
Warden closes it a second time (D-153): the work ends there, as closed, with no stage run and no
call placed, whatever the Warden's stop says.

Each stop is numbered at its place, its work, stage, and round: the step counts the stops the
record holds there, and the next one gets the next number, so a stop after a retry is a new entry
and raises its own alert.

At Propose, a step reads the model's draft from its stored reply, once, and adds what it gives: the
version's tasks for Make (`BrokenDown`) and then the proposal version, or the request's coming to
the Warden. A refused draft stops the work. Only this step reads a model's reply; a stage never
does (rule 22).

For work a reported fact started, a step at Propose writes the proposal version before the stage
runs, as the module that reported the fact (D-120): from the fact's report in the member's record,
which it only reads, the declared kinds of fact, and the declared proposal texts. No model is asked
and no size check counts it. What isn't joined, or a member's record that raises, is refused with
nothing stored, so a later step tries again. A record that disagrees with itself or with the
declarations stops the work, by a reason in fixed words.

A version that updates a dependency is checked against the member's version limits before it's
kept (D-137, D-138). Past a limit, Propose keeps no version, and its line says nothing was needed,
because the client's version limit stops it; the work then ends with no alert. Limits that aren't
joined, can't be read, are another member's, or can't be checked are refused with nothing stored,
so a later step asks again, and Propose's time limit raises the work (rule 21). No reason names a
version, the dependency, or an error's text.

When no limit stops it, the update is checked against the member's standing holds (rule 36, D-156):
a hold on earlier work of the member's, for the same dependency by its exact name and the same new
version by SemVer precedence (D-159), holds it, even when that work was closed or cancelled. Held,
Propose keeps no version, and its line says nothing was needed, because the update is held; the
work then ends with no alert. Holds that aren't joined, can't be read, name work that isn't the
member's, or hold a version that can't be read are refused with nothing stored, as the limits are.

At Release, every step reads the member's footprint Release part and passes it to the stage: before
the merge, it says whether the app's health is read before the write (D-154), and after it, what
Release gives out (D-134). A reader that isn't joined, that raises, or that
gives another member's part, or no part, is refused with nothing stored, so a later step asks again,
and Release's time limit raises the work (rule 21). No reason names an error's text.

When `next_move` moves a rebuilt round of work someone asked for to Release as the same change, a
step adds SDS's acceptance of the round, by the instance, naming the round whose client acceptance
the change matched (`sds.orchestrator.place.accepted_round`, the round Verify compared with;
D-136). With no such round, the step is refused by name and adds nothing.

At Watch and report, for work Release deployed that hasn't ended
(`sds.watch_and_report.read_again.reads_again`), a step reads the footprint Release part as at
Release and passes it to the stage, for the addresses of its running-commit read and its health
read (D-154); the same refusals apply, and Watch and report's time limit raises the work.
It's read only once every round branch's delete has its answer, so a part that can't be read holds
back the reads alone, never a delete: the deletes need no footprint.
The running-commit read waits the set time from the work's arrival at Watch and report (D-149):
until then, a step that the stage answers with that read places no call and adds nothing, and the
work waits, under its limit, with no alert. The round branches' deletes don't wait, and the health
read, which the stage asks only after the running-commit read passes, has no wait of its own. The
stage stays a function of what it's given: it never reads the time.

House rule 5's backup of a member's databases needs no footprint part at any stage: Release backs
up the databases the approved version names, and Watch and report reads Release's replies.

For a restart of a member's app (house rule 4), Make needs no footprint Make part, and Watch and
report is given the Release part while the work hasn't ended, for the address of its health read
(`sds.watch_and_report.restart`). That read waits the set time from the work's arrival at Watch and
report, as the running-commit read does. At Release, each of a restart's health reads after the
first waits the set time after the reply to the read before it (`sds.release.restart`), so a
restarting app isn't read without a pause; the work waits under Release's limit, with no alert.

At Release, before each act of work that names its member, a step reads the record through `works`:
a restart waits while a deploy, a rollback, or another restart of the member's app is acting, and
other work waits while a restart of it is (`sds.orchestrator.under_way`,
`sds.orchestrator.beside_a_restart`). A rollback's deploy, at Watch and report, waits so too. The
work waits under its stage's limit, with no alert, and past the limit the alarm raises it (rule 21).
With no `works` joined, the step is refused by name and adds nothing. Every step at Release, but a
restart's, also waits while a member's default branch catches up with a rollback of other work of
that member's (`sds.orchestrator.beside_a_rollback`), a call already out included, so nothing of
theirs is released meanwhile.

At Make, before a rotation of one of SDS's own secrets first asks for anything, a step reads the
record through `works`, and the rotation waits, under Make's limit, while another of the same secret
goes first (`sds.orchestrator.beside_a_rotation`).

Work the Warden closed, or the client cancelled, reads nothing again at Watch and report (D-152):
the stage is given that the work ended (`Given.ended`), and a running-commit read or health read
still out when it ended isn't asked again, so the step runs the stage, which deletes the round
branches and adds its line. The rollback's calls after a failed health read never wait the set time,
which has passed by then, and one still out when the work ended isn't asked again either: the
Warden's close ends the work there, so nothing more is deployed, and the default branch isn't moved.
Only the revert's own call is asked again, so the stage can delete the branch it may have written.
Once the app reports the commit before the merge, the stage gives back held, and the step adds the
`Held` entry, by the instance, naming that commit (D-154, D-156). At Watch and report the stage is
also told whether the work is past its time limit, for a rollback that's then stuck. For a candidate
whose statement changed a setting, the stage gives back held on the failed health read itself, and
the step adds a `Held` entry that names no commit: nothing was rolled back (D-154 addition 3). Work
stuck at Watch and report has none of the rollback's calls out, and the stage asks none for ended
work, since it reads nothing again: the Warden's close of it asks no more of the rollback.

At Make, a done line that says the round's launch was left, since the landlord refused its removal
after the round's commit or couldn't check it in any try, comes with the `LaunchLeft` entry, by the
instance, which the step adds before the line (D-165). The work isn't stopped and doesn't wait: it
goes on to Verify as after any done line, the landlord's time limit removes the launch, and the
alarm raises it to the Warden from that entry. Make's "nothing was needed" line that says the
install changed nothing and the dependency was already at the approved version ends the work quietly
at Make: Verify and Release each get a "nothing was needed" line, Watch and report runs, and there's
no alert about the ending (D-165).

While SDS doesn't take change requests (`change_requests`, `sds.intake.change_requests`), a step
refuses work a person at the client asked for, in place of running Intake: Intake's "nothing was
needed" line says SDS refused it and why, every later stage gets its line, and the work finishes,
with no station called and no alert. A request that was past Intake already is refused the same way
at Propose, Decide, or Make, whichever it stands at or comes to next with no line there, even when a
call there is out: every model call is asked at Propose or Make, so none is asked for it. A
launch still open at Make is left for the landlord's time limit, as when work is closed there. A
request that already waits for the Warden, since it came to the Warden or is stuck at Make, still
waits, with no model called: the Warden's close ends it, and a retry at Make meets the refusal. At
Verify or later a request goes on, since no model is called there. Work that came in because
something happened is never refused so.

An entry that the record refuses for holding a secret's shape (rule 23) stops the work: a station's
reply, a stage's line, or a call. The reason names what held the shape and the shapes' kinds, never
the text. Without the stop, the next step would ask the station again, and the work would never
stop (rule 21).
"""

from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import Enum
from typing import Final, Protocol, runtime_checkable

from sds.checks.result import Answer
from sds.checks.run_check import CouldntCheckError, run_check
from sds.checks.secret_shapes import SECRET_SHAPES
from sds.decide.expiry import check_reminder, what_the_wait_calls_for
from sds.identity_and_secrets.rotation_steps import is_a_confirm
from sds.intake.change_requests import (
    CHANGE_REQUESTS,
    REFUSED_AT_INTAKE,
    REFUSED_PAST_INTAKE,
    ChangeRequests,
)
from sds.intake.kinds_of_fact import KindOfFact
from sds.members_and_directives.declared import Declared
from sds.members_and_directives.footprint import (
    Deploys,
    DoesntDeploy,
    MakePart,
    ReadsMakeParts,
    ReadsReleaseParts,
    ReleasePart,
)
from sds.members_and_directives.kinds_of_change import SECURITY_PATCH
from sds.members_and_directives.people import Member
from sds.members_and_directives.version_limits import ReadsVersionLimits
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.beside_a_restart import why_a_rollback_waits, why_it_waits
from sds.orchestrator.beside_a_rollback import why_it_waits_for_a_rollback
from sds.orchestrator.beside_a_rotation import why_a_rotation_waits
from sds.orchestrator.budget import Budget
from sds.orchestrator.calls import Asked, Call, ModelCall, Reply, reply_problem
from sds.orchestrator.entries import (
    AcceptedAsTheSameChange,
    AcceptedByCheck,
    BrokenDown,
    Called,
    CameToTheWarden,
    Entry,
    Expired,
    Happened,
    Held,
    LaunchLeft,
    Made,
    Moved,
    Outcome,
    Proposed,
    Replied,
    Requested,
    SecretToRotate,
    StageLine,
    Stopped,
    Stuck,
    WhyLeft,
    WhyRotate,
    check_time,
)
from sds.orchestrator.held_updates import HeldUpdate, ReadsHeldUpdates, holds
from sds.orchestrator.kind_of_work import (
    DOOR,
    THE_CLIENT_IS_TOLD,
    WHY_INTAKE_ENDS_THE_WORK,
    WHY_MAKE_ENDS_THE_WORK,
    WHY_PROPOSE_ENDS_THE_WORK,
    Door,
    TheClientIsTold,
    WhyIntakeEndsTheWork,
    WhyMakeEndsTheWork,
    WhyProposeEndsTheWork,
)
from sds.orchestrator.limits import PastLimit, TimeLimits
from sds.orchestrator.next_move import (
    THE_CLIENT_CANCELLED,
    THE_WARDEN_CLOSED,
    Finish,
    MoveTo,
    Stop,
    UnstatedCaseError,
    Wait,
    after_the_end,
    next_move,
)
from sds.orchestrator.place import (
    Place,
    accepted_round,
    asks_the_client_at_decide,
    backup_of,
    first_entry,
    restart_of,
    rotation_of,
    round_candidate,
    unanswered,
    where_it_stands,
)
from sds.orchestrator.record import Record
from sds.orchestrator.says_why import named
from sds.orchestrator.stage_contract import (
    Given,
    Returned,
    StageContract,
    contract_problems,
    given_to_a_stage,
    made_on,
)
from sds.orchestrator.stages import FIRST, LAST, Stage
from sds.orchestrator.stations import Stations
from sds.orchestrator.stop import Switch, WardensStop, read_stop
from sds.orchestrator.waiting import past_its_limit
from sds.orchestrator.work_name import work_name_in
from sds.propose.dependency import Dependency
from sds.propose.draft import Drafted, Refused, check_size_limit, read_draft
from sds.propose.from_a_fact import NotBuilt, happened_of, member_of, version_from_a_fact
from sds.propose.proposal_texts import ProposalTexts
from sds.propose.rotation import WRITER as THE_ROTATIONS_WRITER
from sds.propose.rotation import version_for_a_rotation
from sds.propose.stage import DRAFT_CALL, SIZE_CHECK, request_of
from sds.propose.version_limit import check_version_limits
from sds.propose.what_it_may_touch import ItemKind
from sds.record.errors import SecretInEntryError
from sds.record.member_entries import MemberName
from sds.record.member_record import MemberRecord
from sds.record.work_list import WorkList
from sds.release.restart import read_waits_from
from sds.watch_and_report.branches import deletes_answered
from sds.watch_and_report.health_after import is_the_health_read
from sds.watch_and_report.read_again import is_a_read, reads_again
from sds.watch_and_report.restart import is_the_restart_read
from sds.watch_and_report.revert import (
    is_the_rollbacks,
    is_the_rollbacks_deploy,
    writes_the_revert,
)
from sds.watch_and_report.wait import check_wait

KINDS_OF_SHAPE = tuple(dict.fromkeys(kind for kind, _ in SECRET_SHAPES))
NO_ACCEPTED_ROUND = (
    "Verify's line says the rebuilt change is the same, and no earlier round holds the client's "
    "acceptance"
)
NO_RELEASE_PARTS = (
    "Release, and Watch and report after a deploy, need the member's footprint Release part"
)
READ_WAITS = "Watch and report waits the set time before it reads the running commit again"
RESTART_READ_WAITS = "Release waits the set time before it reads the restarted app again"
ANOTHER_MEMBERS_PART = "the footprint Release part read is for another member, or isn't one"
NO_MAKE_PARTS = "Make needs the member's footprint Make part"
ANOTHER_MEMBERS_MAKE_PART = "the footprint Make part read is for another member, or isn't one"
NO_HELD_UPDATES = "checking the holds needs the member's held updates"
NOT_THE_MEMBERS_HOLDS = "the held updates read aren't all the member's"
NO_WORKS = "the record's list of works isn't joined, to see the other works beside this one"


# The facts on the line that refuses a change request, at each stage that does.
REFUSES_A_CHANGE_REQUEST: Final = {
    Stage.INTAKE: (
        DOOR.said(Door.SOMEONE_ASKED),
        WHY_INTAKE_ENDS_THE_WORK.said(WhyIntakeEndsTheWork.CHANGE_REQUESTS_ARE_REFUSED),
    ),
    Stage.PROPOSE: (
        WHY_PROPOSE_ENDS_THE_WORK.said(WhyProposeEndsTheWork.CHANGE_REQUESTS_ARE_REFUSED),
    ),
    Stage.DECIDE: (),
    Stage.MAKE: (WHY_MAKE_ENDS_THE_WORK.said(WhyMakeEndsTheWork.CHANGE_REQUESTS_ARE_REFUSED),),
}


class StepKind(Enum):
    MOVED = "the work moved"
    RAN = "the stage ran"
    REPLIED = "a station replied"
    WAITING = "the work waits"
    CAME_TO_THE_WARDEN = "the work came to the Warden"
    STUCK = "the work is stuck"
    CHANGE_HELD = "the change is held"
    EXPIRED = "the proposal version expired unanswered"
    HELD = "the Warden's stop holds the work"
    REFUSED = "what happens next is refused"
    STOPPED = "the work is stopped"
    CANCELLED = THE_CLIENT_CANCELLED
    CLOSED = THE_WARDEN_CLOSED
    FINISHED = "the work is finished"


@dataclass(frozen=True)
class Step:
    """`waits_for_the_client` is a wait on a call that asks the client at Decide. Decide asks the
    client when nothing covers the act, so the wait is an alert (rule 2). `a_reply_may_come` says
    that a station may still give a reply to work that ended at once, which a later step keeps."""

    kind: StepKind
    reason: str = ""
    waits_for_the_client: bool = False
    a_reply_may_come: bool = False

    def __post_init__(self) -> None:
        if self.waits_for_the_client and self.kind is not StepKind.WAITING:
            raise ValueError("only a wait can wait for the client")

    @property
    def alert(self) -> bool:
        alerts = (
            StepKind.REFUSED,
            StepKind.STOPPED,
            StepKind.CAME_TO_THE_WARDEN,
            StepKind.STUCK,
            StepKind.CHANGE_HELD,
            StepKind.EXPIRED,
        )
        return self.kind in alerts or self.waits_for_the_client


@runtime_checkable
class KeepsReplies(Protocol):
    """A station that may hold the reply to an ask it sent before, such as one sent off the runner's
    loop (`sds.instance.off_the_loop`)."""

    def finished(self, asked: Asked) -> Reply | None:
        """The reply to `asked`, when it's done, or None. Raises what the station raised. Sends
        nothing."""
        ...

    def under_way(self, asked: Asked) -> bool:
        """Whether the station is answering `asked` now."""
        ...

    def dealt_with(self, asked: Asked) -> None:
        """The record holds the reply to `asked`, or a stop that refuses it, so the station keeps
        it no longer. Until this is called, the station gives the same reply again."""
        ...


class StageRaisedError(Exception):
    """A stage raised in place of giving back an outcome. The message names the stage."""


class StationRaisedError(Exception):
    """A station raised in place of replying. The message names the stage and the call."""


@dataclass(frozen=True, kw_only=True)
class Orchestrator:
    """`size_limit` is the value of Propose's size limit, the caller's to read.

    `members`, `facts`, and `texts` are what the step needs to write the proposal version of work a
    fact started: the member's record, which it only reads, and the declared kinds of fact and
    proposal texts. With any of them not joined, that step is refused. `version_limits` reads the
    member's version limits, and `held_updates` the member's standing held updates; each is needed
    only for a version that updates a dependency.
    `release_parts` reads the member's footprint Release part; it's needed only at Release, on
    every step, and at Watch and report, for work Release deployed. `make_parts` reads the member's
    footprint Make part; it's needed only at Make, on every step, and at Release, on every step of
    work whose round's candidate names a database to migrate, for the member's migration command
    (D-172). `works` lists every work the record holds; it's needed at Release, for work that names
    its member, to see whether it waits beside a restart or a rollback
    (`sds.orchestrator.beside_a_restart`, `beside_a_rollback`), before a rollback's deploy at
    Watch and report, and at Make for a rotation (`beside_a_rotation`).

    `wait` is the value of Watch and report's wait, in seconds, the caller's to read. It must be
    below Watch and report's time limit.

    `decide_reminder_after` is the value of the reminder at Decide, the caller's to read. It must
    be below Decide's time limit. With none, the client's wait at Decide is never reminded, and it
    still expires at Decide's time limit.

    `change_requests` is whether SDS takes a client's request for a change. It's a release's own
    fact (rule 32): only a test gives it.

    `now`, which each step is given, is when the step began, for working out what's due. The
    runner's record gives each entry the time it's added (`sds.instance.acting`), so a reply isn't
    timed before its call.
    """

    instance: Actor
    record: Record
    stages: Mapping[Stage, StageContract]
    stations: Stations
    stop: WardensStop
    budget: Budget
    limits: TimeLimits
    size_limit: int
    wait: int
    members: MemberRecord | None = None
    facts: Declared[KindOfFact] | None = None
    texts: ProposalTexts | None = None
    version_limits: ReadsVersionLimits | None = None
    held_updates: ReadsHeldUpdates | None = None
    release_parts: ReadsReleaseParts | None = None
    make_parts: ReadsMakeParts | None = None
    works: WorkList | None = None
    decide_reminder_after: timedelta | None = None
    change_requests: ChangeRequests = CHANGE_REQUESTS

    def __post_init__(self) -> None:
        if type(self.instance) is not Actor or self.instance.kind is not ActorKind.INSTANCE:
            raise ValueError("the orchestrator acts as an instance")
        if self.stop is None:
            raise ValueError("the orchestrator needs the Warden's stop")
        if not isinstance(self.budget, Budget):
            raise ValueError("the orchestrator needs a budget")
        if not isinstance(self.limits, TimeLimits):
            raise ValueError("the orchestrator needs its limits")
        check_size_limit(self.size_limit)
        check_wait(self.wait, self.limits.of(Stage.WATCH_AND_REPORT))
        if self.decide_reminder_after is not None:
            check_reminder(self.decide_reminder_after, self.limits)
        for name, stage in self.stages.items():
            if stage.stage is not name:
                raise ValueError(f"the stage joined as {name.value} says it's another")

    def past_limit(self, work: str, now: datetime) -> PastLimit | None:
        """Whether the work has been where it is for too long."""
        place = where_it_stands(work, self.record.entries(work))
        if place is None:
            raise ValueError(f"{work} hasn't entered the flow")
        return self.limits.past(place, now)

    def step(self, work: str, now: datetime) -> Step:
        check_time(now)
        entries = self.record.entries(work)
        place = where_it_stands(work, entries)
        if place is not None and place.ends_at_once:
            # Asked first, so a reply that comes in between is kept here or by the next step.
            under_way = self._has_a_call_under_way(place, entries)
            kept = self._keep_a_finished_reply(place, entries, now)
            return Step(_ended_as(place), a_reply_may_come=under_way or kept is not None)
        if place is not None and place.stopped is not None:
            return Step(StepKind.STOPPED, place.stopped.reason)
        if place is not None and place.finished:
            return Step(StepKind.FINISHED)
        stop = read_stop(self.stop, FIRST if place is None else place.stage)
        if stop.switch is not Switch.CLEAR:
            kept = None if place is None else self._keep_a_finished_reply(place, entries, now)
            if kept is not None and kept.kind is StepKind.STOPPED:
                return kept
            return Step(StepKind.HELD, stop.reason)
        if place is None:
            return self._move(work, FIRST, 1, now)
        if place.ended is not None:
            last = self._the_last_call_of_ended_work(place, entries, now)
            if last is not None:
                return last
            if place.stage is not LAST:
                return self._after_the_end(place, entries, now)
        return self._for_the_warden(place, now) or self._at_its_stage(place, entries, now)

    def _at_its_stage(self, place: Place, entries: Sequence[Entry], now: datetime) -> Step:
        """The act at the stage where the work stands: go on from its line, refuse a change request,
        ask the station whose reply isn't in, or run the stage."""
        if place.line is not None:
            return self._go_on(place, place.line, entries, now)
        if self._refuses_the_request(place, entries):
            return self._refuse_the_request(place, now)
        if place.stage is Stage.MAKE:
            waits = self._beside_a_rotation(place, entries)
            if waits is not None:
                return waits
        if place.stage is Stage.RELEASE:
            waits = self._beside_a_rollback(place, entries) or self._beside_a_restart(
                place, entries, now
            )
            if waits is not None:
                return waits
        out = _still_asked(place, entries)
        if out is not None:
            late = self._unanswered_at_decide(place, entries, now)
            return late or self._ask(place, out, entries, now)
        return self._write_or_run(place, entries, now)

    def _refuses_the_request(self, place: Place, entries: Sequence[Entry]) -> bool:
        """Whether the work is a client's request, at a stage that refuses it while SDS doesn't take
        change requests."""
        return (
            self.change_requests is not ChangeRequests.TAKEN
            and place.stage in REFUSES_A_CHANGE_REQUEST
            and any(isinstance(entry, Requested) for entry in entries)
        )

    def _refuse_the_request(self, place: Place, now: datetime) -> Step:
        """The "nothing was needed" line that says SDS refused the request, and why. What follows
        is `next_move`'s."""
        returned = Returned(
            Outcome.NOTHING_NEEDED,
            REFUSED_AT_INTAKE if place.stage is Stage.INTAKE else REFUSED_PAST_INTAKE,
            facts=REFUSES_A_CHANGE_REQUEST[place.stage],
        )
        line = self._line(place, place.stage, returned, now)
        stops = self._keep(place, line, f"the line from {place.stage.value}", now)
        return stops or Step(StepKind.RAN)

    def _unanswered_at_decide(
        self, place: Place, entries: Sequence[Entry], now: datetime
    ) -> Step | None:
        """The client's wait at Decide past the reminder time adds the version's `Reminded`, and
        still waits for the client; past Decide's time limit it adds the version's `Expired`, an
        alert, and the next step runs Decide, whose line ends the work (rule 21). None while the
        wait calls for neither (`sds.decide.expiry`)."""
        late = what_the_wait_calls_for(
            place,
            entries,
            now,
            remind_after=self.decide_reminder_after,
            limits=self.limits,
            by=self.instance,
        )
        if late is None:
            return None
        stops = self._keep(place, late, f"the {type(late).__name__.lower()} entry at Decide", now)
        if stops is not None:
            return stops
        if isinstance(late, Expired):
            return Step(StepKind.EXPIRED, f"proposal version {late.number} expired unanswered")
        reminded = f"the client is reminded to answer proposal version {late.number}"
        return Step(StepKind.WAITING, reminded, waits_for_the_client=True)

    def _write_or_run(self, place: Place, entries: Sequence[Entry], now: datetime) -> Step:
        """At Propose, write the version of work a fact started, or read the model's draft, before
        the stage runs. Otherwise, run the stage."""
        rotation = _rotation_to_propose(place, entries)
        if rotation is not None:
            return self._propose_a_rotation(place, rotation, now)
        happened = _fact_to_propose(place, entries)
        if happened is not None:
            return self._propose_from_a_fact(place, happened, now)
        told = self._what_the_client_is_told(place, entries)
        if isinstance(told, Step):
            return told
        if told is not None:
            return self._told_at_propose(place, now, told)
        draft = _draft_to_read(place, entries)
        if draft is not None:
            return self._read_draft(place, draft, entries, now)
        return self._run(place, entries, now)

    def _what_the_client_is_told(
        self, place: Place, entries: Sequence[Entry]
    ) -> TheClientIsTold | Step | None:
        """What Propose's done line tells the client, once the version from a fact is written: a
        rotated secret was exposed (rule 24), or house rule 7's patch went past the client's
        version limit. The refused step when the limit couldn't be checked; None when the line
        tells nothing. Worked out from the record on the step after `Proposed` is kept, so a step
        run again after a lost line still writes it (rule 21)."""
        if place.stage is not Stage.PROPOSE or place.proposed is None:
            return None
        rotation = rotation_of(place.work, entries)
        if rotation is not None:
            return (
                TheClientIsTold.THE_SECRET_IS_EXPOSED if rotation.why is WhyRotate.EXPOSED else None
            )
        happened = happened_of(entries)
        version = place.proposed.version
        if happened is None or version.dependency is None or version.kind != SECURITY_PATCH.name:
            return None
        past = self._past_a_version_limit(happened, version.dependency)
        if isinstance(past, Step):
            return past
        return TheClientIsTold.PAST_THE_VERSION_LIMIT if past else None

    def _move(self, work: str, stage: Stage, round: int, now: datetime) -> Step:
        self.record.add(Moved(work=work, stage=stage, round=round, by=self.instance, at=now))
        return Step(StepKind.MOVED)

    def _go_on(
        self, place: Place, line: StageLine, entries: Sequence[Entry], now: datetime
    ) -> Step:
        try:
            then = next_move(place, line.outcome, self.budget)
        except UnstatedCaseError as case:
            return Step(StepKind.REFUSED, f"the model doesn't say what follows: {case}")
        if isinstance(then, Finish):
            return Step(StepKind.FINISHED)
        if isinstance(then, Wait):
            return Step(StepKind.WAITING, then.reason)
        if isinstance(then, MoveTo) and then.accepted_as_the_same_change:
            return self._accept_as_the_same_change(place, then, entries, now)
        self._account_for(then, _because(then, place, line), place, now)
        if isinstance(then, Stop):
            return self._stop(place, then.reason, now)
        if then.accepted_by_check:
            self.record.add(
                AcceptedByCheck(
                    work=place.work, stage=then.stage, round=then.round, by=self.instance, at=now
                )
            )
        return self._move(place.work, then.stage, then.round, now)

    def _for_the_warden(self, place: Place, now: datetime) -> Step | None:
        """The wait of work that waits for the Warden (`_waits_for_the_warden`). Held work whose
        hold the Warden lifted goes round again at Make, in the next round, unless rule 37's budget
        refuses the round, which stops it (D-156). None for any other work, and for lifted held work
        that was closed or cancelled, which goes on as other ended work at Watch and report does
        (D-152)."""
        waits = _waits_for_the_warden(place)
        if waits is not None or place.lifted is None or place.ended is not None:
            return waits
        refused = self.budget.refuses_a_round(place)
        if refused is not None:
            return self._stop(place, refused, now)
        return self._move(place.work, Stage.MAKE, place.round + 1, now)

    def _accept_as_the_same_change(
        self, place: Place, then: MoveTo, entries: Sequence[Entry], now: datetime
    ) -> Step:
        """Add SDS's acceptance of the round, naming the round the client accepted, then the move.
        The move accounts for no stage, so no line comes before it."""
        matched = accepted_round(entries, then.round)
        if matched is None:
            return Step(StepKind.REFUSED, NO_ACCEPTED_ROUND)
        self.record.add(
            AcceptedAsTheSameChange(
                work=place.work,
                stage=then.stage,
                round=then.round,
                by=self.instance,
                at=now,
                matched_round=matched,
            )
        )
        return self._move(place.work, then.stage, then.round, now)

    def _after_the_end(self, place: Place, entries: Sequence[Entry], now: datetime) -> Step:
        """Work closed or cancelled at Make or later, before Watch and report: the later stages'
        lines, then the move (D-148). A retry after some of the lines skips them, since they're
        lines in the round."""
        lined = {
            entry.stage
            for entry in entries
            if isinstance(entry, StageLine) and entry.round == place.round
        }
        then = after_the_end(place, lined)
        assert then.because is not None
        self._account_for(then, then.because, place, now)
        return self._move(place.work, then.stage, then.round, now)

    def _account_for(self, then: MoveTo | Stop, because: str, place: Place, now: datetime) -> None:
        """These lines hold only fixed text, a round's number, and the work's id. The record refuses
        one for a secret's shape only when the id holds it, and then the refusal raises, as
        `_stop`'s does.

        The lines come before the move, so a retry after some of them adds only repeats."""
        why = f"nothing was needed, because {because}"
        for stage in then.accounts_for:
            returned = Returned(Outcome.NOTHING_NEEDED, why)
            self.record.add(self._line(place, stage, returned, now))

    def _line(self, place: Place, stage: Stage, returned: Returned, now: datetime) -> StageLine:
        return StageLine(
            work=place.work,
            stage=stage,
            round=place.round,
            by=self.instance,
            at=now,
            outcome=returned.outcome,
            line=returned.line,
            names=returned.names,
            facts=returned.facts,
        )

    def _keep(self, place: Place, entry: Entry, what: str, now: datetime) -> Step | None:
        """Add the entry. If the record refuses it for a secret's shape, stop the work with a
        reason that says `what` held it and names the shapes' kinds."""
        try:
            self.record.add(entry)
        except SecretInEntryError as refused:
            return self._stop(place, f"{what} holds a secret's shape: {kinds_named(refused)}", now)
        return None

    def _stop(self, place: Place, reason: str, now: datetime) -> Step:
        """Add `Stopped` with the reason, numbered after the stops the record holds at its place.

        If the record refuses the reason for a secret's shape, a fixed reason that names only the
        shapes' kinds takes its place. If the record refuses that too, the work's own id holds a
        shape: the work can't be recorded at all, so the refusal raises. Keeping such work out is
        Intake's job (rule 30).
        """
        number = 1 + _stops_at(self.record.entries(place.work), place)
        try:
            self.record.add(self._stopped(place, number, reason, now))
        except SecretInEntryError as refused:
            reason = f"the reason for stopping holds a secret's shape: {kinds_named(refused)}"
            self.record.add(self._stopped(place, number, reason, now))
        return Step(StepKind.STOPPED, reason)

    def _stopped(self, place: Place, number: int, reason: str, now: datetime) -> Stopped:
        return Stopped(
            work=place.work,
            stage=place.stage,
            round=place.round,
            by=self.instance,
            at=now,
            reason=reason,
            number=number,
        )

    def _run(self, place: Place, entries: Sequence[Entry], now: datetime) -> Step:
        """Run the stage, and keep what it gave back (`_keep_what_it_gave_back`).

        Work cancelled or closed after Make runs only Watch and report, which asks no model, so the
        budget isn't asked: a close of work stopped for overspending must reach the deletes (D-150).
        """
        overspent = None if place.ended is not None else self.budget.is_overspent(place)
        if overspent is not None:
            return self._stop(place, overspent, now)
        stage = self.stages.get(place.stage)
        if stage is None:
            return Step(StepKind.REFUSED, f"{place.stage.value} isn't joined")
        given = self._given(place, entries, now)
        if self._needs_the_release_part(place, given):
            part = self._release_part(given)
            if isinstance(part, Step):
                return part
            given = replace(given, release_part=part)
        if self._needs_the_make_part(place, given):
            part = self._make_part(given)
            if isinstance(part, Step):
                return part
            given = replace(given, make_part=part)
        returned = _as_the_stage(place, lambda: stage.run(given))
        problems = contract_problems(given, returned)
        if problems:
            return Step(StepKind.REFUSED, f"{place.stage.value}: {'; '.join(problems)}")
        return self._keep_what_it_gave_back(place, given, returned, now)

    def _given(self, place: Place, entries: Sequence[Entry], now: datetime) -> Given:
        """What the stage is given, with whether the work is past its time limit at Watch and
        report, the one stage that reads it."""
        given = given_to_a_stage(place, entries)
        if place.stage is not Stage.WATCH_AND_REPORT:
            return given
        return replace(given, past_limit=past_its_limit(self.limits, place, now) is not None)

    def _keep_what_it_gave_back(
        self, place: Place, given: Given, returned: Returned, now: datetime
    ) -> Step:
        """Keep what a stage gave back that the contract passed: a call, a line, for stuck work the
        stuck entry, by the instance, naming the reply the stage is stuck on (D-127), for held work
        the held entry, by the instance, naming the commit before the merge, or none (D-154), or
        what Make made, by the module whose reply it rests on (D-141). With Make's done line that
        says a launch was left, the `LaunchLeft` entry, by the instance, comes before the line, so a
        step run again after it adds the line alone; the work then goes on to Verify as after any
        done line (D-165).

        The contract checks that a stuck work's reply is in the record at its place, so the
        record's `RefusedStuckError` can't be reached from here. If it is, `_keep` doesn't catch it,
        and it raises out of the step.
        """
        if returned.call is not None and self._read_waits(place, given, returned.call, now):
            waits = RESTART_READ_WAITS if place.stage is Stage.RELEASE else READ_WAITS
            return Step(StepKind.WAITING, waits)
        if returned.call is not None:
            beside = self._before_a_rollbacks_deploy(place, given.entries, returned.call, now)
            return beside or self._place_call(place, returned.call, now)
        if returned.outcome is Outcome.STUCK:
            return self._stuck(place, returned, now)
        if returned.outcome is Outcome.HELD:
            return self._held(place, returned, now)
        if returned.outcome is Outcome.MADE:
            return self._made(place, given, returned, now)
        if returned.left is not None:
            left = self._left(place, returned.left, now)
            stops = self._keep(place, left, f"the launch left at {place.stage.value}", now)
            if stops is not None:
                return stops
        line = self._line(place, place.stage, returned, now)
        stops = self._keep(place, line, f"the line from {place.stage.value}", now)
        return stops or Step(StepKind.RAN)

    def _beside_a_restart(
        self, place: Place, entries: Sequence[Entry], now: datetime
    ) -> Step | None:
        """The wait at Release of a restart beside the member's other work that's acting on the app,
        or of other work beside a restart that is; None when the work doesn't wait, and for a
        backup, which doesn't touch the app. With no list of works joined, other work that names its
        member is refused, so a later step asks again."""
        if first_entry(place.work, entries) is None or backup_of(place.work, entries) is not None:
            return None
        if self.works is None:
            return Step(StepKind.REFUSED, NO_WORKS)
        why = why_it_waits(place.work, entries, self.works, self.limits, now)
        return None if why is None else Step(StepKind.WAITING, why)

    def _before_a_rollbacks_deploy(
        self, place: Place, entries: Sequence[Entry], call: Call, now: datetime
    ) -> Step | None:
        """The wait of a rollback's deploy, at Watch and report, beside a restart of the member's
        app that's acting; None when the call isn't that deploy, or doesn't wait."""
        if place.stage is not Stage.WATCH_AND_REPORT or not is_the_rollbacks_deploy(call.name):
            return None
        if self.works is None:
            return Step(StepKind.REFUSED, NO_WORKS)
        why = why_a_rollback_waits(place.work, entries, self.works, self.limits, now)
        return None if why is None else Step(StepKind.WAITING, why)

    def _beside_a_rollback(self, place: Place, entries: Sequence[Entry]) -> Step | None:
        """The wait at Release of work whose member's default branch catches up with a rollback of
        other work; None when it doesn't wait, and for a backup or a restart, which release nothing.
        Work that names its member is refused with no list of works joined, as beside a restart."""
        releases_nothing = any(
            of(place.work, entries) is not None for of in (backup_of, restart_of)
        )
        if first_entry(place.work, entries) is None or releases_nothing:
            return None
        if self.works is None:
            return Step(StepKind.REFUSED, NO_WORKS)
        why = why_it_waits_for_a_rollback(place.work, entries, self.works)
        return None if why is None else Step(StepKind.WAITING, why)

    def _beside_a_rotation(self, place: Place, entries: Sequence[Entry]) -> Step | None:
        """The wait at Make of a rotation beside another of its secret, or None."""
        if rotation_of(place.work, entries) is None:
            return None
        if self.works is None:
            return Step(StepKind.REFUSED, NO_WORKS)
        why = why_a_rotation_waits(place.work, entries, self.works)
        return None if why is None else Step(StepKind.WAITING, why)

    @staticmethod
    def _needs_the_release_part(place: Place, given: Given) -> bool:
        """At Release, on every step of work whose first entry names its member: without one, the
        stage refuses the work by name. At Watch and report, once there's a read, for work Release
        deployed in this round that hasn't ended, and every round branch's delete has its answer.
        Both its running-commit read and its health read take their address from it. A backup
        needs none."""
        if backup_of(given.work, given.entries) is not None:
            return False
        if place.stage is Stage.RELEASE:
            return first_entry(given.work, given.entries) is not None
        restart = restart_of(given.work, given.entries)
        if place.stage is Stage.WATCH_AND_REPORT and restart is not None:
            return not given.ended
        if place.stage is Stage.WATCH_AND_REPORT:
            return reads_again(given) and _as_the_stage(place, lambda: deletes_answered(given))
        return False

    @staticmethod
    def _needs_the_make_part(place: Place, given: Given) -> bool:
        """At Make, on every step of work whose first entry names its member: a launch's ask names
        the member's repository by the landlord's name for it (D-163). At Release, on every step of
        such work whose round's candidate names a database to migrate: the run's ask names the
        member's migration command (D-172). A restart and a backup make nothing, so they need
        none."""
        if any(of(given.work, given.entries) is not None for of in (restart_of, backup_of)):
            return False
        if first_entry(given.work, given.entries) is None:
            return False
        if place.stage is Stage.RELEASE:
            made = round_candidate(given.entries, given.round)
            return made is not None and any(kind is ItemKind.DATABASE for kind, _ in made.statement)
        return place.stage is Stage.MAKE

    def _read_waits(self, place: Place, given: Given, call: Call, now: datetime) -> bool:
        """Whether the call is Watch and report's running-commit read, a rotation's confirm, or a
        restart's read there, before the wait from the work's arrival there is over. The health
        read comes only after the running-commit read, so it doesn't wait, and the rollback's reads
        come later still, so the wait is over. At Release, a restart's read after
        the first waits the set time after the reply to the read before it (house rule 4)."""
        wait = timedelta(seconds=self.wait)
        if place.stage is Stage.RELEASE:
            since = read_waits_from(given, call)
            return since is not None and now < since + wait
        if place.stage is not Stage.WATCH_AND_REPORT:
            return False
        if not (is_a_read(call) or is_a_confirm(call) or is_the_restart_read(call)):
            return False
        return now < place.arrived_at + wait

    def _stuck(self, place: Place, returned: Returned, now: datetime) -> Step:
        """The step is the one `_waits_for_the_warden` gives on the next step (rule 21)."""
        assert returned.stuck_on is not None
        stuck = Stuck(
            work=place.work,
            stage=place.stage,
            round=place.round,
            by=self.instance,
            at=now,
            call_name=returned.stuck_on,
        )
        stops = self._keep(place, stuck, f"the stuck entry at {place.stage.value}", now)
        return stops or Step(StepKind.STUCK, stuck.said)

    def _held(self, place: Place, returned: Returned, now: datetime) -> Step:
        """The `Held` entry, naming the commit before the merge the hold gives, or none when nothing
        was rolled back (D-154 addition 3). A round is held once, so a hold given back again, as
        once the default branch followed the app, adds nothing (rule 21)."""
        assert returned.held is not None
        if place.held is not None:
            return Step(StepKind.CHANGE_HELD, place.held.said)
        held = Held(
            work=place.work,
            stage=place.stage,
            round=place.round,
            by=self.instance,
            at=now,
            commit=returned.held.commit,
        )
        stops = self._keep(place, held, f"the held entry at {place.stage.value}", now)
        return stops or Step(StepKind.CHANGE_HELD, held.said)

    def _made(self, place: Place, given: Given, returned: Returned, now: datetime) -> Step:
        """The `Made` entry, by the module whose reply it rests on (rule 11), holding the
        candidate the stage gave back (D-141). It doesn't end Make: the stage runs again on the
        next step, so the step is the one any stage's run gives."""
        assert returned.made is not None
        made = Made(
            work=place.work,
            stage=place.stage,
            round=place.round,
            by=made_on(given, returned.made).by,
            at=now,
            candidate=returned.made.candidate,
        )
        stops = self._keep(place, made, f"what {place.stage.value} made", now)
        return stops or Step(StepKind.RAN)

    def _left(self, place: Place, why: WhyLeft, now: datetime) -> LaunchLeft:
        return LaunchLeft(
            work=place.work,
            stage=place.stage,
            round=place.round,
            by=self.instance,
            at=now,
            why=why,
        )

    def _place_call(self, place: Place, call: Call, now: datetime) -> Step:
        """Put the call in the record. The next step asks the station.

        A call that holds a secret's shape stops the work, and no station is asked.
        """
        if place.stage is Stage.MAKE and isinstance(call, ModelCall):
            refused = self.budget.refuses_a_model_call(place)
            if refused is not None:
                return self._stop(place, refused, now)
        called = Called(
            work=place.work,
            stage=place.stage,
            round=place.round,
            by=self.instance,
            at=now,
            call=call,
            stands_in_for=self.stations.stands_in_for(call),
        )
        stops = self._keep(place, called, f"the call {call.name} at {place.stage.value}", now)
        return stops or Step(StepKind.RAN)

    def _ask(self, place: Place, called: Called, entries: Sequence[Entry], now: datetime) -> Step:
        """Ask the station, and add its reply.

        A reply that the record refuses for a secret's shape stops the work, so the station isn't
        asked again. Its cost isn't counted, because cost is counted from kept replies.
        """
        call = called.call
        station = self.stations.taking(call, called.stands_in_for)
        if station is None:
            return Step(StepKind.REFUSED, f"no station takes {call.name} at {place.stage.value}")
        asked = self._what_is_asked(place, called, entries)
        try:
            reply = station.call(asked)
        except Exception as error:
            raise _station_raised(place, call) from error
        if reply is None:
            return Step(
                StepKind.WAITING,
                f"{call.name} has no reply yet",
                waits_for_the_client=asks_the_client_at_decide(called),
            )
        stops = self._add_reply(place, called, asked, reply, now)
        if isinstance(station, KeepsReplies):
            station.dealt_with(asked)
        return stops or Step(StepKind.REPLIED)

    def keep_a_finished_reply(self, work: str, now: datetime) -> Step | None:
        """The step that keeps the reply a station holds now to the work's ask, or None when none
        does. Nothing is sent, so a runner that's ending keeps what its last calls did."""
        check_time(now)
        entries = self.record.entries(work)
        place = where_it_stands(work, entries)
        return None if place is None else self._keep_a_finished_reply(place, entries, now)

    def _keep_a_finished_reply(
        self, place: Place, entries: Sequence[Entry], now: datetime
    ) -> Step | None:
        """For work under the Warden's stop, cancelled, or closed, keep the reply to its ask that a
        station sent before that and holds now, so the record says what happened (rule 6). Nothing
        is sent. The step that says so; None when there's no such reply."""
        for station, called, asked in self._held_by_stations(place, entries):
            try:
                reply = station.finished(asked)
            except Exception as error:
                raise _station_raised(place, called.call) from error
            if reply is not None:
                stops = self._add_reply(place, called, asked, reply, now)
                station.dealt_with(asked)
                return stops or Step(StepKind.REPLIED)
        return None

    def _the_last_call_of_ended_work(
        self, place: Place, entries: Sequence[Entry], now: datetime
    ) -> Step | None:
        """The wait of work cancelled or closed while a station answers its call, or the step that
        keeps that call's reply, so what follows, such as deleting the round's branches, knows what
        the call did. None when no station holds one."""
        for station, called, asked in self._held_by_stations(place, entries):
            if station.under_way(asked):
                return Step(StepKind.WAITING, f"{called.name} is still under way")
        return self._keep_a_finished_reply(place, entries, now)

    def _has_a_call_under_way(self, place: Place, entries: Sequence[Entry]) -> bool:
        return any(
            station.under_way(asked) for station, _, asked in self._held_by_stations(place, entries)
        )

    def _held_by_stations(
        self, place: Place, entries: Sequence[Entry]
    ) -> Iterator[tuple[KeepsReplies, Called, Asked]]:
        """Each call here with no reply whose station keeps replies, and that station. It's every
        one, not the first alone, since ended work goes past a call that isn't asked again to a
        later one (`_still_asked`), and a station may hold the reply to either."""
        for called in unanswered(entries, place.stage, place.round):
            station = self.stations.taking(called.call, called.stands_in_for)
            if isinstance(station, KeepsReplies):
                yield station, called, self._what_is_asked(place, called, entries)

    def _add_reply(
        self, place: Place, called: Called, asked: Asked, reply: Reply, now: datetime
    ) -> Step | None:
        """Add the station's reply. The step when it stops the work; None once it's added. Either
        way the record has dealt with the reply, and the caller tells a station that keeps it. When
        adding the entry or the stop raises, it hasn't, so the station gives the reply again."""
        call = called.call
        problem = reply_problem(asked, reply)
        if problem is not None:
            return self._stop(place, f"the reply to {call.name} is refused: {problem}", now)
        replied = Replied(
            work=place.work,
            stage=place.stage,
            round=place.round,
            by=reply.by,
            at=now,
            call_name=call.name,
            reply=reply,
            stood_in_for=called.stands_in_for,
        )
        return self._keep(place, replied, f"the reply to {call.name}", now)

    def _read_draft(
        self, place: Place, draft: Replied, entries: Sequence[Entry], now: datetime
    ) -> Step:
        """Read the model's draft and add what it gives: the version's tasks for Make, then the
        proposal version, both by the model, so a step run again after the tasks finds them a
        repeat; or the request's coming to the Warden, called by the model or by the size check.

        A refused draft stops the work, for a reason in fixed words that holds nothing from the
        reply. Its `Replied` stays in the record. That differs from a reply `_ask` refuses, which
        stops the work before any `Replied` is kept.
        """
        request = request_of(place.work, entries)
        answer = read_draft(
            draft.reply.data,
            client=request.client,
            member=request.member,
            size_limit=self.size_limit,
        )
        if isinstance(answer, Refused):
            return self._stop(place, f"the draft is refused: {answer.reason.value}", now)
        work, stage, round = place.work, place.stage, place.round
        if isinstance(answer, Drafted):
            # A draft is the round's first version; its tasks are named by its number.
            number, by = 1, draft.by
            tasks = BrokenDown(
                work=work,
                stage=stage,
                round=round,
                by=by,
                at=now,
                number=number,
                tasks=answer.tasks,
            )
            stops = self._keep(place, tasks, "the version's tasks", now)
            if stops is not None:
                return stops
            proposed = Proposed(
                work=work,
                stage=stage,
                round=round,
                by=by,
                at=now,
                number=number,
                version=answer.version,
            )
            stops = self._keep(place, proposed, "the proposal version", now)
            return stops or Step(StepKind.RAN)
        by = draft.by if answer.by is ActorKind.MODEL else SIZE_CHECK
        came = CameToTheWarden(work=work, stage=stage, round=round, by=by, at=now, case=answer.case)
        stops = self._keep(place, came, "the request's coming to the Warden", now)
        return stops or Step(StepKind.CAME_TO_THE_WARDEN, came.said)

    def _propose_from_a_fact(self, place: Place, happened: Happened, now: datetime) -> Step:
        """Write the proposal version of work a fact started, by the module that reported it."""
        members, facts, texts = self.members, self.facts, self.texts
        if members is None or facts is None or texts is None:
            missing = [
                what
                for what, joined in (
                    ("the member's record", members),
                    ("the declared kinds of fact", facts),
                    ("the declared proposal texts", texts),
                )
                if joined is None
            ]
            return Step(StepKind.REFUSED, f"writing the fact's version needs {', '.join(missing)}")
        try:
            about_the_member = tuple(members.entries(member_of(happened)))
        except Exception as error:
            # Not swallowed: refused, so a later step tries again (rule 21), naming the error's
            # type and its reasons in SDS's own words. Not its text, which can repeat what the
            # member's record holds.
            return Step(StepKind.REFUSED, f"the member's record couldn't be read: {named(error)}")
        version = version_from_a_fact(happened, about_the_member, facts, texts)
        if isinstance(version, NotBuilt):
            reason = f"the proposal version from the fact isn't written: {version.value}"
            return self._stop(place, reason, now)
        if version.dependency is not None:
            patch = version.kind == SECURITY_PATCH.name
            if patch:
                past = self._past_a_version_limit(happened, version.dependency)
                if isinstance(past, Step):
                    return past
            why = self._why_propose_ends_it(happened, version.dependency, limits_stop=not patch)
            if isinstance(why, Step):
                return why
            if why is not None:
                return self._ends_at_propose(place, why, now)
        proposed = Proposed(
            work=place.work,
            stage=place.stage,
            round=place.round,
            by=happened.by,
            at=now,
            number=1,
            version=version,
        )
        stops = self._keep(place, proposed, "the proposal version", now)
        return stops or Step(StepKind.RAN)

    def _propose_a_rotation(self, place: Place, rotation: SecretToRotate, now: datetime) -> Step:
        """Write the proposal version of a rotation, by the secret store module, whoever opened
        the work: the Warden asks for one, and the module writes its version (rule 11)."""
        proposed = Proposed(
            work=place.work,
            stage=place.stage,
            round=place.round,
            by=THE_ROTATIONS_WRITER,
            at=now,
            number=1,
            version=version_for_a_rotation(rotation),
        )
        stops = self._keep(place, proposed, "the proposal version", now)
        return stops or Step(StepKind.RAN)

    def _why_propose_ends_it(
        self, happened: Happened, dependency: Dependency, *, limits_stop: bool
    ) -> WhyProposeEndsTheWork | Step | None:
        """Why Propose ends work that updates `dependency`, the refused step when that couldn't be
        checked, or None when the work goes on. The version limit is checked first, and the holds
        only when it doesn't stop the work, so the line names one reason. For house rule 7's
        patch, `limits_stop` is False: a version limit doesn't stop it, and a hold still does (HQ's
        call, 2026-12-16)."""
        limit = (self._past_a_version_limit, WhyProposeEndsTheWork.THE_CLIENTS_VERSION_LIMIT)
        held = (self._the_update_is_held, WhyProposeEndsTheWork.THE_UPDATE_IS_HELD)
        for check, why in (limit, held) if limits_stop else (held,):
            answer = check(happened, dependency)
            if isinstance(answer, Step):
                return answer
            if answer:
                return why
        return None

    def _past_a_version_limit(self, happened: Happened, dependency: Dependency) -> bool | Step:
        """Whether the dependency update is past one of the member's version limits, or the refused
        step when that couldn't be checked (D-138). The reasons are fixed, or name only an error's
        type, so none repeats a version, the dependency, or what the store said."""
        reader = self.version_limits
        if reader is None:
            return Step(
                StepKind.REFUSED, "checking the version limits needs the member's version limits"
            )
        expected = member_of(happened)
        try:
            member, limits = reader.limits(expected)
            limits = tuple(limits)
        except Exception as error:
            # Not swallowed: refused, so a later step asks again and Propose's time limit raises
            # the work (rule 21), naming the error's type and its reasons in SDS's own words. Not
            # its text, which can repeat a limit.
            return Step(StepKind.REFUSED, f"the version limits couldn't be read: {named(error)}")
        if not isinstance(member, Member) or MemberName.of(member) != expected:
            return Step(StepKind.REFUSED, "the version limits read are for another member")
        result = run_check(
            "version limits", lambda: check_version_limits(dependency, member, limits)
        )
        if result.answer is Answer.PASSED:
            return False
        if result.answer is Answer.FAILED:
            return True
        # The result's reason can hold an error's text, so it isn't repeated.
        return Step(StepKind.REFUSED, "the version limits couldn't be checked")

    def _the_update_is_held(self, happened: Happened, dependency: Dependency) -> bool | Step:
        """Whether a standing hold on the member's work holds the dependency update (rule 36,
        D-156, D-159), or the refused step when that couldn't be checked, so couldn't check is
        never a lift. Each held update's work must be the member's, by its first entry in this
        record. The reasons are fixed, or name only an error's type, so none repeats a version or
        the dependency."""
        reader = self.held_updates
        if reader is None:
            return Step(StepKind.REFUSED, NO_HELD_UPDATES)
        expected = member_of(happened)
        try:
            updates = tuple(reader.held_updates(expected))
            theirs = all(isinstance(update, HeldUpdate) for update in updates) and all(
                self._the_members(work, expected) for work in {update.work for update in updates}
            )
        except Exception as error:
            # Not swallowed: refused, so a later step asks again and Propose's time limit raises
            # the work (rule 21), naming the error's type and its reasons in SDS's own words. Not
            # its text, which can repeat a hold's work, round, or version.
            return Step(StepKind.REFUSED, f"the held updates couldn't be read: {named(error)}")
        if not theirs:
            return Step(StepKind.REFUSED, NOT_THE_MEMBERS_HOLDS)
        try:
            return holds(updates, dependency)
        except CouldntCheckError:
            # Not swallowed: refused, as above. Its text names which version couldn't be read, and
            # the fixed reason says as much.
            return Step(StepKind.REFUSED, "the held updates couldn't be checked")

    def _the_members(self, work: str, member: MemberName) -> bool:
        """Whether the work's first entry, in this record, names `member`."""
        first = first_entry(work, self.record.entries(work))
        return first is not None and MemberName(client=first.client, name=first.member) == member

    def _release_part(self, given: Given) -> ReleasePart | Step:
        """The work's member's footprint Release part, or the refused step (`_footprint_part`)."""
        reader = self.release_parts
        if reader is None:
            return Step(StepKind.REFUSED, NO_RELEASE_PARTS)
        return _footprint_part(
            given, reader.release_part, (Deploys, DoesntDeploy), "Release", ANOTHER_MEMBERS_PART
        )

    def _make_part(self, given: Given) -> MakePart | Step:
        """The work's member's footprint Make part, or the refused step (`_footprint_part`)."""
        reader = self.make_parts
        if reader is None:
            return Step(StepKind.REFUSED, NO_MAKE_PARTS)
        return _footprint_part(
            given, reader.make_part, (MakePart,), "Make", ANOTHER_MEMBERS_MAKE_PART
        )

    def _ends_at_propose(self, place: Place, why: WhyProposeEndsTheWork, now: datetime) -> Step:
        """Propose's "nothing was needed" line, which says why the work ends there: the client's
        version limit stops it (D-137), or the update is held (D-156). What follows is
        `next_move`'s."""
        returned = Returned(
            Outcome.NOTHING_NEEDED, why.value, facts=(WHY_PROPOSE_ENDS_THE_WORK.said(why),)
        )
        line = self._line(place, place.stage, returned, now)
        stops = self._keep(place, line, "the line from Propose", now)
        return stops or Step(StepKind.RAN)

    def _told_at_propose(self, place: Place, now: datetime, told: TheClientIsTold) -> Step:
        """Propose's done line that tells the client something: house rule 7's patch went past the
        client's version limit, and the patch goes on; or a rotated secret was exposed (rule 24).
        Change Manager shows the line; nothing is sent, since alert setup isn't settled."""
        returned = Returned(
            Outcome.DONE,
            f"proposal version 1 is in the record; {told.value}, and the client is told",
            facts=(THE_CLIENT_IS_TOLD.said(told),),
        )
        line = self._line(place, place.stage, returned, now)
        stops = self._keep(place, line, "the line from Propose", now)
        return stops or Step(StepKind.RAN)

    def _what_is_asked(self, place: Place, called: Called, entries: Sequence[Entry]) -> Asked:
        call = called.call
        said = {entry.key: entry.reply.data for entry in entries if isinstance(entry, Replied)}
        has_budget = place.stage is Stage.MAKE and isinstance(call, ModelCall)
        return Asked(
            work=place.work,
            stage=place.stage,
            round=place.round,
            call=call,
            passed=tuple(said[key] for key in call.passes),
            cost_limit=self.budget.cost - place.cost if has_budget else None,
            stands_in_for=called.stands_in_for,
            work_name=work_name_in(place.work, entries),
        )


def _footprint_part[Part: (ReleasePart, MakePart)](
    given: Given,
    read: Callable[[MemberName], tuple[Member, Part]],
    kinds: tuple[type[Part], ...],
    which: str,
    another_members: str,
) -> Part | Step:
    """The work's member's footprint part, as `read` gives it, or the refused step when it couldn't
    be read or is another member's, or isn't one of `kinds` (D-134, D-163). The reasons are fixed,
    or name only an error's type, so none repeats what the footprint holds. The caller has found
    the work's first entry."""
    first = first_entry(given.work, given.entries)
    assert first is not None
    expected = MemberName(client=first.client, name=first.member)
    try:
        member, part = read(expected)
    except Exception as error:
        # Not swallowed: refused, so a later step asks again and the stage's time limit raises the
        # work (rule 21), naming the error's type and its reasons in SDS's own words. Not its
        # text, which can repeat the footprint.
        return Step(
            StepKind.REFUSED, f"the footprint {which} part couldn't be read: {named(error)}"
        )
    if (
        not isinstance(member, Member)
        or not isinstance(part, kinds)
        or MemberName.of(member) != expected
        or MemberName.of(part.member) != expected
    ):
        return Step(StepKind.REFUSED, another_members)
    return part


def _because(then: MoveTo | Stop, place: Place, line: StageLine) -> str:
    """A move's `because`, when it has one. Otherwise, what the stage's outcome was."""
    if isinstance(then, MoveTo) and then.because is not None:
        return then.because
    cause = "failed" if line.outcome is Outcome.FAILED else "needed nothing"
    return f"{place.stage.value} {cause}"


def _as_the_stage[T](place: Place, act: Callable[[], T]) -> T:
    """What the stage's own code gives; a raise in it is the stage's raise."""
    try:
        return act()
    except Exception as error:
        raise StageRaisedError(f"{place.work}: {place.stage.value} raised") from error


def _station_raised(place: Place, call: Call) -> StationRaisedError:
    return StationRaisedError(
        f"{place.work}: the station called {call.name} at {place.stage.value} raised"
    )


def _stops_at(entries: Sequence[Entry], place: Place) -> int:
    """How many stops the record holds at the place's stage and round."""
    here = (place.stage, place.round)
    return sum(
        isinstance(entry, Stopped) and (entry.stage, entry.round) == here for entry in entries
    )


def _still_asked(place: Place, entries: Sequence[Entry]) -> Called | None:
    """The first call here with no reply that's still asked. Once the work ended at Watch and
    report, a running-commit read, a health read, or a call of the rollback's still out isn't asked
    again: the stage reads nothing again and rolls nothing back for ended work, and runs to its line
    (D-152). The revert's own call is asked again, since it writes nothing but SDS's branch, and
    the stage deletes that branch only once a reply names its commit."""
    out = unanswered(entries, place.stage, place.round)
    if place.ended is None or place.rolling_back or place.stage is not Stage.WATCH_AND_REPORT:
        return next(iter(out), None)
    return next(
        (
            called
            for called in out
            if not (
                is_a_read(called.call)
                or is_the_health_read(called.call)
                or (is_the_rollbacks(called.name) and not writes_the_revert(called.name))
            )
        ),
        None,
    )


def _ended_as(place: Place) -> StepKind:
    """Closed for the Warden's close or second close, even after a cancel (D-153); cancelled for
    the client's cancel."""
    if place.closed_again is None and place.cancelled is not None:
        return StepKind.CANCELLED
    return StepKind.CLOSED


def _waits_for_the_warden(place: Place) -> Step | None:
    """Work that came to the Warden at Propose, that's stuck at Make, Release, or Watch and report,
    or that's held at Watch and report, waits until the Warden acts. Stuck work at Make waits until
    the Warden's retry, which starts a new launch, or close, after which it goes on to Watch and
    report as other work closed at Make does (D-148, D-165). Stuck work at Watch and report, on any
    step of the rollback (D-158, D-162), waits until the Warden's retry or close, even once the
    client cancelled it while its default branch still has to follow the app: closed, it's ended
    work, and goes on as other ended work at Watch and report does (D-152). Stuck work at Release
    that's closed never reaches here. Held work waits until the Warden lifts the hold, whether or
    not it was closed or cancelled (D-156), once no rollback goes on there
    (`Place.rolling_back`)."""
    if place.came_to_the_warden is not None:
        return Step(StepKind.CAME_TO_THE_WARDEN, place.came_to_the_warden.said)
    if place.stuck is not None and (place.ended is None or place.rolling_back):
        return Step(StepKind.STUCK, place.stuck.said)
    if (held := place.held_unlifted) is not None and not place.rolling_back:
        return Step(StepKind.CHANGE_HELD, held.said)
    return None


def _fact_to_propose(place: Place, entries: Sequence[Entry]) -> Happened | None:
    """The work's `Happened`, while a fact's work is at Propose and its round holds no version."""
    if place.stage is not Stage.PROPOSE or place.proposed is not None:
        return None
    return happened_of(entries)


def _rotation_to_propose(place: Place, entries: Sequence[Entry]) -> SecretToRotate | None:
    """The work's `SecretToRotate`, while a rotation's work is at Propose and its round holds no
    version."""
    if place.stage is not Stage.PROPOSE or place.proposed is not None:
        return None
    return rotation_of(place.work, entries)


def _draft_to_read(place: Place, entries: Sequence[Entry]) -> Replied | None:
    """The model's reply to Propose's draft call in this round, while nothing has been read from it.

    A request that came to the Warden is answered before this is asked.
    """
    if place.stage is not Stage.PROPOSE or place.proposed is not None:
        return None
    here = (Stage.PROPOSE, place.round, DRAFT_CALL)
    return next(
        (
            entry
            for entry in entries
            if isinstance(entry, Replied) and (entry.stage, entry.round, entry.name) == here
        ),
        None,
    )


def kinds_named(refused: SecretInEntryError) -> str:
    """The kinds of shape that the refusal holds, of the kinds in `KINDS_OF_SHAPE` only.

    A record's refusal can hold any text, so a kind that isn't one of those never reaches a reason.
    A refusal that holds no known kind raises again, so no reason is given without its kinds.
    """
    kinds = [kind for kind in KINDS_OF_SHAPE if kind in refused.kinds]
    if not kinds:
        raise refused
    return ", ".join(kinds)
