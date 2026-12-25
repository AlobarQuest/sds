"""What a stage is given, what it gives back, and what is wrong with what it gave back.

A stage works out one outcome from what the record holds. It never names the next stage, moves work,
or calls a station: it has nothing to do those with.

`given_to_a_stage` builds a stage's given from the record alone. The reads a given can hold are the
member's footprint Release part and Make part: the conveyor reads them and passes them in, so the
stage itself reads nothing and the same given still gives back the same.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Protocol

from sds.checks.result import Answer
from sds.identity_and_secrets import launch_call
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.rotation_record import kept_made, temporary_made
from sds.make.candidate import Candidate
from sds.members_and_directives.footprint import MakePart, ReleasePart
from sds.modules.github import revert_call
from sds.modules.github.answers import CouldntCheck
from sds.modules.github.branch_writer import round_branch
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.health import call as health
from sds.modules.running_commit import call as running_commit
from sds.orchestrator.actors import PEOPLE, ActorKind
from sds.orchestrator.calls import Call, EntryKey, ModelCall, ModuleCall, PersonCall, Reply
from sds.orchestrator.entries import (
    ENDS_A_STAGE,
    STUCK_AT,
    Called,
    Entry,
    Made,
    Outcome,
    Replied,
    StageLine,
    WhyLeft,
    names_a_stop_at,
    stages_said,
)
from sds.orchestrator.kind_of_work import kind_fact_problems
from sds.orchestrator.place import Place, first_entry, round_candidate
from sds.orchestrator.stages import Stage
from sds.orchestrator.work_name import WorkName, work_name_in

# Where what a piece of work may act on is named, beside its member. Nothing after the decision adds
# to it: the round branches Watch and report may delete are named by the work's `Made` entries.
NAMES_THE_WORK = (Stage.INTAKE, Stage.PROPOSE)

NOT_A_STUCK_STAGE = f"only {stages_said(STUCK_AT, 'and')} give work out as stuck"
STUCK_ON_NO_REPLY = "it gave back stuck without naming a reply to its call in this round"
STUCK_ON_NOT_STUCK = "it named a reply it's stuck on with an outcome that isn't stuck"
STUCK_WITH_MORE = "it gave back stuck with a call, names, or facts"
STUCK_ON_A_STOPS_NAME = "it gave back stuck on a call whose name is a stop's name at its stage"
NOT_WATCH_AND_REPORT = "only Watch and report gives work out as held"
HELD_ON_NO_READ = (
    "it gave back held without naming a running-commit read in this round that reports the commit"
)
HELD_ON_NOT_HELD = "it named a read it's held on with an outcome that isn't held"
HELD_WITH_MORE = "it gave back held with a call, names, facts, or a reply it's stuck on"
HELD_NO_COMMIT = "it gave back held on a commit that isn't the one before the round's merge"
HELD_ON_NO_FAILED_HEALTH_READ = (
    "it gave back held with nothing rolled back without naming a failed health read in this round"
)
HELD_NO_STATEMENT = (
    "it gave back held with nothing rolled back for a round whose candidate holds no statement"
)
NOT_MAKE = "only Make gives back what it made"
MADE_ON_NOT_MADE = "it named what it made with an outcome that isn't made"
MADE_WITH_MORE = "it gave back made with a call, names, facts, a reply it's stuck on, or a hold"
MADE_ON_NO_REPLY = "it gave back made without naming a reply to its call in this round"
MADE_ON_A_REPLY_NOT_A_MODULES = "it gave back made on a reply that isn't a module's"
MADE_IN_A_MADE_ROUND = "it gave back made in a round that already has what Make made"
MADE_NO_CANDIDATE = "it gave back made without a candidate"
LEFT_NOT_MAKES_LINE = (
    "it said a launch was left with an outcome that isn't Make's done line or its \"nothing was "
    'needed" line'
)
LEFT_NOT_A_WHY = "it said a launch was left without why: refused, or couldn't check"


# What a branch SDS wrote is, in a line.
ROUND_BRANCH = "round branch"
ROLLBACKS_BRANCH = "rollback's branch"


@dataclass(frozen=True)
class RoundBranch:
    """A branch SDS wrote that this work's record names, for its `round`: `branch`, named for the
    work's name outside (`Given.work_name`) and the round, and `commit`, the commit SDS wrote on it.
    A round branch (D-141) is `round_branch`'s, with the candidate's commit in that round's `Made`;
    a rollback's is `revert_branch`'s, with the revert commit. `what` says which, in a line."""

    round: int
    branch: str
    commit: str
    what: str = ROUND_BRANCH


@dataclass(frozen=True)
class Given:
    """`entries` are what the record holds, without what any model said.

    `release_part` is the member's footprint Release part, or None. The conveyor reads it and
    passes it in only at Release, on every step, and at Watch and report, once Release deployed in
    the round, for work that hasn't ended. Release reads it before the merge, for whether the app's
    health is read before the write, and after it, for what Release gives out. Watch and report
    reads it, when it's given, for the addresses of its running-commit read and its health read;
    every other stage never reads it.

    `make_part` is the member's footprint Make part, or None. The conveyor reads it and passes it
    in only at Make, on every step, for work whose first entry names its member, and at Release, on
    every step of such work whose round's candidate names a database to migrate. Make reads it for
    the landlord's name for the member's repository, which a launch's ask names; Release for the
    member's migration command, which a run's ask names (D-172).

    `ended` is whether the client's cancel or the Warden's close counts for the work
    (`Place.ended`), and no rollback goes on there (`Place.rolling_back`). Watch and report reads
    it: for ended work, it reads nothing again (D-152).

    `past_limit` is whether the work is past its time limit where it stands. The conveyor passes it
    in only at Watch and report, so the stage itself never reads the time: a rollback whose app
    isn't back, or whose required checks haven't finished, by then is stuck.
    """

    work: str
    stage: Stage
    round: int
    entries: tuple[Entry, ...]
    release_part: ReleasePart | None = None
    make_part: MakePart | None = None
    ended: bool = False
    past_limit: bool = False

    def work_name(self) -> WorkName:
        """The work as SDS names it outside the record: from its id and its first entry's time."""
        return work_name_in(self.work, self.entries)

    def replies(self) -> tuple[Replied, ...]:
        """The replies to this stage's own calls."""
        return tuple(
            entry
            for entry in self.entries
            if isinstance(entry, Replied) and entry.stage is self.stage
        )

    def ask_of(self, name: str) -> str | None:
        """The ask of this stage's own module call named `name`, in this round, or None."""
        return next(
            (
                entry.call.ask
                for entry in self.entries
                if isinstance(entry, Called)
                and isinstance(entry.call, ModuleCall)
                and (entry.stage, entry.round, entry.name) == (self.stage, self.round, name)
            ),
            None,
        )

    def asked(self, name: str) -> bool:
        """Whether this stage asked a module the call named `name`, in this round."""
        return self.ask_of(name) is not None

    def named(self) -> frozenset[str]:
        """What this work names, and so what a module may act on: the member its first entry names,
        and the names on Intake's and Propose's lines. At Watch and report, it's also the round
        branches and the rollbacks' branches this work's record names, which that stage deletes
        (D-148), and a rotation's temporary secret and the old value's copy, which that stage
        deletes (`rotation_record`). At Make, it's also each launch this round's starts gave
        (`launches`), which Make removes (D-165).

        Only the work's own first entry gives a member, and only its member's name is read, never
        its text (rule 23). A work with no first entry of its own, more than one, or one whose
        member is empty names no member: `first_entry` gives none for each of those.
        """
        first = first_entry(self.work, self.entries)
        member = () if first is None else (first.member,)
        lines = (
            name
            for entry in self.entries
            if isinstance(entry, StageLine) and entry.stage in NAMES_THE_WORK
            for name in entry.names
        )
        watched = self.stage is Stage.WATCH_AND_REPORT
        wrote = (*self.round_branches(), *self.revert_branches()) if watched else ()
        branches = tuple(each.branch for each in wrote)
        made = (
            (temporary_made(self.work, self.entries), kept_made(self.work, self.entries))
            if watched
            else ()
        )
        temporaries = tuple(each for each in made if each is not None)
        return frozenset((*member, *lines, *branches, *temporaries, *self.launches()))

    def launches(self) -> tuple[str, ...]:
        """At Make, the landlord's name for each launch this round's starts gave; at any other
        stage, none. A start is the work's own call at Make in this round to the secret store
        module whose kept ask is a start's; its reply is read only when the module itself gave it
        (rule 16), strictly against that ask, at the time it was recorded (rule 30), and only the
        launch's checked name is kept, never the reply's other words (rule 23)."""
        if self.stage is not Stage.MAKE:
            return ()
        here = [
            entry
            for entry in self.entries
            if (entry.work, entry.stage, entry.round) == (self.work, Stage.MAKE, self.round)
        ]
        calls = {
            entry.call.name: entry.call.ask
            for entry in here
            if isinstance(entry, Called)
            and isinstance(entry.call, ModuleCall)
            and entry.call.module == SECRET_STORE
        }
        found = (
            _launch(calls[entry.call_name], entry)
            for entry in here
            if isinstance(entry, Replied)
            and entry.call_name in calls
            and entry.stood_in_for is None
            and entry.by.kind is ActorKind.MODULE
        )
        return tuple(launch for launch in found if launch is not None)

    def round_branches(self) -> tuple[RoundBranch, ...]:
        """The round branches this work's record names, in round order: one for each of the
        work's own `Made` entries whose candidate holds a commit. A candidate with no commit wrote
        no branch. There's no cap of their own on how many: the record holds one `Made` a round, so
        rule 37's budget of rounds bounds them."""
        mine = (entry for entry in self.entries if isinstance(entry, Made))
        made = sorted(
            (entry for entry in mine if entry.work == self.work), key=lambda entry: entry.round
        )
        if not made:
            return ()
        name = self.work_name()
        return tuple(
            RoundBranch(entry.round, round_branch(name, entry.round), entry.candidate.commit)
            for entry in made
            if entry.candidate.commit is not None
        )

    def revert_branches(self) -> tuple[RoundBranch, ...]:
        """The rollbacks' branches this work's record names, in the record's order: one for each
        rollback at Watch and report whose kept reply, by the module itself (rule 16) and read
        strictly against its own ask (rule 30), names the revert commit it wrote."""
        asks = {
            (entry.round, entry.name): entry.call.ask
            for entry in self.entries
            if isinstance(entry, Called)
            and entry.stage is Stage.WATCH_AND_REPORT
            and isinstance(entry.call, ModuleCall)
            and entry.call.module == GITHUB
        }
        found = (
            _reverts_branch(asks[(entry.round, entry.name)], entry)
            for entry in self.entries
            if isinstance(entry, Replied)
            and entry.stage is Stage.WATCH_AND_REPORT
            and (entry.round, entry.name) in asks
            and entry.stood_in_for is None
            and entry.by.kind is ActorKind.MODULE
        )
        return tuple(dict.fromkeys(each for each in found if each is not None))


@dataclass(frozen=True)
class Hold:
    """What work is held on. Rolled back (D-154): `read`, the call name of the rollback's
    running-commit read whose reply reports `commit`, the commit before the merge, which the app
    runs. Nothing rolled back (D-154 addition 3): `commit` is None, and `read` is the call name of
    the try of the health read after the release that failed."""

    read: str
    commit: str | None


@dataclass(frozen=True)
class Making:
    """What Make made: `candidate`, and `reply`, the call name of the module's reply in this round
    that it rests on, such as the GitHub module's reply to the round's write (D-141)."""

    reply: str
    candidate: Candidate


@dataclass(frozen=True)
class Returned:
    """`line` is what the record says was done, or that nothing was needed.

    `stuck_on` is the call name of the stage's reply that holds why the work is stuck, given only
    with `Outcome.STUCK`. At Make: the refusal of an ask Make needs for the candidate, the install
    that failed or timed out, the launch gone before the round's commit, the symlink in the launch's
    files, or the toolchain module's refusal of the member's manifest (D-165). At Release: GitHub's
    refusal of the merge (D-127), the landlord's refusal of the deploy (D-143), or the head read
    that found the default branch moved past the merge (D-147). At Watch and report: the reply that
    stopped the rollback (`sds.watch_and_report.revert`, D-158, D-162). For stuck work, the conveyor
    records the stuck entry and not `line`, so the stage's line for the round stays unwritten.

    `held` is the hold, given only with `Outcome.HELD`, by Watch and report once the app reports the
    commit before the merge (rule 36), or, for a candidate whose statement changed a setting, which
    a revert doesn't undo, once the health read after the release fails (D-154 addition 3). For held
    work, the conveyor records the `Held` entry and not `line`, so the stage's line for the round
    stays unwritten (rule 9).

    `made` is what Make made, given only with `Outcome.MADE`. The conveyor records the `Made` entry,
    by the module whose reply it rests on, and not `line`. Recording it doesn't end Make: the stage
    runs again on the next step, and its line for the round comes then.

    `left` is why Make left the round's launch for the landlord's time limit, given only with
    Make's done line or its "nothing was needed" line, when the launch's removal was refused or
    couldn't check in any try (D-165). The conveyor records the `LaunchLeft` entry from it, by the
    instance, and then the line.
    """

    outcome: Outcome
    line: str
    call: Call | None = None
    names: tuple[str, ...] = ()
    facts: tuple[tuple[str, str], ...] = ()
    stuck_on: str | None = None
    held: Hold | None = None
    made: Making | None = None
    left: WhyLeft | None = None


def _reverts_branch(ask: str, replied: Replied) -> RoundBranch | None:
    """The branch a rollback's reply says it wrote, or None when `ask` isn't a rollback's, or its
    reply names no revert commit."""
    try:
        rollback = revert_call.asked(ask)
        commit = revert_call.read_reply(replied.reply.data, rollback).commit
    except (ValueError, CouldntCheck):
        # Not swallowed: the stage's other asks to the GitHub module aren't a rollback's, and a
        # reply the reader can't take names no commit SDS wrote.
        return None
    if commit is None:
        return None
    return RoundBranch(replied.round, rollback.branch, commit, ROLLBACKS_BRANCH)


def _launch(ask: str, replied: Replied) -> str | None:
    """The launch a start's reply gave, or None when `ask` isn't a start's, or its reply gave no
    launch."""
    try:
        asked = launch_call.start_asked(ask)
        return launch_call.read_start_reply(replied.reply.data, asked, replied.at).launch
    except ValueError:
        # Not swallowed: the secret store module's other asks at Make, the run, the close, and the
        # remove, aren't a start's, and an entry the reader can't take gave no launch it can name.
        return None


class StageContract(Protocol):
    @property
    def stage(self) -> Stage: ...

    def run(self, given: Given) -> Returned:
        """Give back one outcome. The same given gives back the same."""
        ...


def given_to_a_stage(place: Place, entries: Sequence[Entry]) -> Given:
    seen = tuple(_without_a_models_words(entry) for entry in entries)
    ended = place.ended is not None and not place.rolling_back
    return Given(place.work, place.stage, place.round, seen, ended=ended)


def _without_a_models_words(entry: Entry) -> Entry:
    """A stage can pass a model's reply on by its key, and can't read it."""
    if isinstance(entry, Replied) and entry.by.kind is ActorKind.MODEL:
        return replace(entry, reply=Reply(entry.by))
    return entry


def contract_problems(given: Given, returned: object) -> tuple[str, ...]:
    if type(returned) is not Returned:
        return ("it didn't give back one outcome and what it adds",)
    if type(returned.outcome) is not Outcome:
        return ("its outcome isn't one of the contract's",)
    return (*_left_problems(given, returned), *_outcome_problems(given, returned))


def _left_problems(given: Given, returned: Returned) -> tuple[str, ...]:
    """Only Make's done line, or its "nothing was needed" line, says a launch was left, and it says
    why."""
    if returned.left is None:
        return ()
    ends_make = returned.outcome in (Outcome.DONE, Outcome.NOTHING_NEEDED)
    if given.stage is not Stage.MAKE or not ends_make:
        return (LEFT_NOT_MAKES_LINE,)
    if type(returned.left) is not WhyLeft:
        return (LEFT_NOT_A_WHY,)
    return ()


def _outcome_problems(given: Given, returned: Returned) -> tuple[str, ...]:
    if returned.outcome is Outcome.MADE:
        return (*_line_problems(returned), *_made_problems(given, returned))
    if returned.made is not None:
        return (MADE_ON_NOT_MADE,)
    if returned.outcome is Outcome.STUCK:
        return (*_line_problems(returned), *_stuck_problems(given, returned))
    if returned.outcome is Outcome.HELD:
        return (*_line_problems(returned), *_held_problems(given, returned))
    if returned.stuck_on is not None:
        return (STUCK_ON_NOT_STUCK,)
    if returned.held is not None:
        return (HELD_ON_NOT_HELD,)
    return (
        *_line_problems(returned),
        *_names_problems(given, returned),
        *_facts_problems(given, returned),
        *_call_problems(given, returned),
    )


def _line_problems(returned: Returned) -> tuple[str, ...]:
    if type(returned.line) is not str or not returned.line.strip():
        return ("it gave back no line for the record",)
    return ()


def _stuck_problems(given: Given, returned: Returned) -> tuple[str, ...]:
    """Only the stages in `STUCK_AT` give work out as stuck, adding nothing but the
    reply it's stuck on: one to its own call in this round, whose name isn't a stop's name there
    (`names_a_stop_at`), since the stuck entry would be refused. `kind_fact_problems` has nothing to
    check, since stuck says no facts."""
    problems = []
    if given.stage not in STUCK_AT:
        problems.append(NOT_A_STUCK_STAGE)
    if _adds_more(returned) or returned.held is not None:
        problems.append(STUCK_WITH_MORE)
    if not _are_names((returned.stuck_on,)) or _named_reply(given, returned.stuck_on) is None:
        problems.append(STUCK_ON_NO_REPLY)
    elif names_a_stop_at(given.stage, returned.stuck_on):
        problems.append(STUCK_ON_A_STOPS_NAME)
    return tuple(problems)


def _held_problems(given: Given, returned: Returned) -> tuple[str, ...]:
    """Only Watch and report gives work out as held, adding nothing but the hold. A hold with a
    commit names the commit before the merge, the round's candidate's base, and the read it's held
    on, a running-commit read here whose reply in this round reports that commit. A hold with
    nothing rolled back names a failed health read in this round, for a round whose candidate holds
    a statement; whether the app was already failing before the merge, when it's alerted and never
    held (D-154 addition 1), is the stage's to read
    (`sds.watch_and_report.health_after.FailedHealth`)."""
    problems = []
    if given.stage is not Stage.WATCH_AND_REPORT:
        problems.append(NOT_WATCH_AND_REPORT)
    if _adds_more(returned) or returned.stuck_on is not None:
        problems.append(HELD_WITH_MORE)
    held = returned.held
    if type(held) is Hold and held.commit is None:
        if not _is_a_failed_health_read(given, held.read):
            problems.append(HELD_ON_NO_FAILED_HEALTH_READ)
        if not _holds_a_statement(given):
            problems.append(HELD_NO_STATEMENT)
        return tuple(problems)
    if type(held) is not Hold or not _reports(given, held.read, held.commit):
        problems.append(HELD_ON_NO_READ)
    if type(held) is not Hold or not _is_before_the_merge(given, held.commit):
        problems.append(HELD_NO_COMMIT)
    return tuple(problems)


def _made_problems(given: Given, returned: Returned) -> tuple[str, ...]:
    """Only Make gives back what it made, adding nothing but that: a candidate, resting on a
    module's reply to its own call in this round (rules 22 and 30), in a round with no `Made`
    yet. Which replies a candidate may rest on beyond that is the stage's own check."""
    problems = []
    if given.stage is not Stage.MAKE:
        problems.append(NOT_MAKE)
    if _adds_more(returned) or returned.stuck_on is not None or returned.held is not None:
        problems.append(MADE_WITH_MORE)
    made = returned.made
    reply = _named_reply(given, made.reply) if type(made) is Making else None
    if reply is None:
        problems.append(MADE_ON_NO_REPLY)
    elif reply.by.kind is not ActorKind.MODULE:
        problems.append(MADE_ON_A_REPLY_NOT_A_MODULES)
    if round_candidate(given.entries, given.round) is not None:
        problems.append(MADE_IN_A_MADE_ROUND)
    if type(made) is not Making or type(made.candidate) is not Candidate:
        problems.append(MADE_NO_CANDIDATE)
    return tuple(problems)


def made_on(given: Given, made: Making) -> Replied:
    """The reply in this round that what Make made rests on. Only for a return the contract
    passed, which names one."""
    reply = _named_reply(given, made.reply)
    assert reply is not None
    return reply


def _named_reply(given: Given, name: object) -> Replied | None:
    """The reply to this stage's own call named `name`, in this round, or None."""
    return next(
        (reply for reply in given.replies() if (reply.round, reply.name) == (given.round, name)),
        None,
    )


def _is_a_failed_health_read(given: Given, name: object) -> bool:
    """Whether `name` is a call to the health module here whose reply in this round reads failed
    against the address its own call asked (rule 30). Whose reply it is the stage's read checks
    before it gives a hold (rule 16)."""
    call = next(
        (
            entry.call
            for entry in given.entries
            if _is_here(given, entry) and isinstance(entry, Called) and entry.name == name
        ),
        None,
    )
    if not isinstance(call, ModuleCall) or call.module != health.MODULE:
        return False
    replied = _named_reply(given, name)
    if replied is None:
        return False
    try:
        host, path = health.asked(call.ask)
    except ValueError:
        # Not swallowed: an ask the record can't read names no failed health read.
        return False
    return health.read_reply(replied.reply.data, host, path).answer is Answer.FAILED


def _holds_a_statement(given: Given) -> bool:
    """Whether this round's candidate holds a statement."""
    candidate = round_candidate(given.entries, given.round)
    return candidate is not None and bool(candidate.statement)


def _reports(given: Given, name: object, commit: object) -> bool:
    """Whether `name` is a running-commit read here whose reply in this round reports `commit`,
    against the address its own call asked (rule 30)."""
    call = next(
        (
            entry.call
            for entry in given.entries
            if _is_here(given, entry) and isinstance(entry, Called) and entry.name == name
        ),
        None,
    )
    replied = _named_reply(given, name)
    if not isinstance(call, ModuleCall) or call.module != running_commit.MODULE or replied is None:
        return False
    try:
        host, path = running_commit.asked(call.ask)
    except ValueError:
        # Not swallowed: an ask the record can't read names no read that reports the commit.
        return False
    reported = running_commit.read_reply(replied.reply.data, host, path).commit
    return reported is not None and reported == commit


def _is_before_the_merge(given: Given, commit: object) -> bool:
    candidate = round_candidate(given.entries, given.round)
    return candidate is not None and commit is not None and commit == candidate.base


def _adds_more(returned: Returned) -> bool:
    """Whether it gives back a call, names, or facts."""
    return returned.call is not None or returned.names != () or returned.facts != ()


def _names_problems(given: Given, returned: Returned) -> tuple[str, ...]:
    if not _are_names(returned.names):
        return ("its names aren't a list of names",)
    if not returned.names:
        return ()
    if given.stage not in NAMES_THE_WORK:
        return (f"{given.stage.value} can't add to what the work names",)
    if returned.outcome not in ENDS_A_STAGE:
        return ("it named something with a call, and a call has no line to hold it",)
    return ()


def _facts_problems(given: Given, returned: Returned) -> tuple[str, ...]:
    facts = returned.facts
    if type(facts) is not tuple or not all(_is_a_fact(fact) for fact in facts):
        return ("its facts aren't names with values",)
    if facts and returned.outcome not in ENDS_A_STAGE:
        return ("it added facts with a call, and a call has no line to hold them",)
    return kind_fact_problems(given.stage, returned.outcome, facts)


def _is_a_fact(value: object) -> bool:
    """A name and its value. The value can be empty."""
    if type(value) is not tuple or len(value) != 2:
        return False
    return _are_names(value[:1]) and type(value[1]) is str


def _call_problems(given: Given, returned: Returned) -> tuple[str, ...]:
    call = returned.call
    if returned.outcome is not Outcome.CALL:
        return () if call is None else ("it gave back a call with an outcome that ends the stage",)
    if type(call) not in (PersonCall, ModelCall, ModuleCall):
        return ("it gave back no call to a person, a model, or a module",)
    assert isinstance(call, Call)
    return (*_any_call_problems(given, call), *_kind_of_call_problems(given, call))


def _any_call_problems(given: Given, call: Call) -> tuple[str, ...]:
    problems = []
    if not _are_names((call.name, call.ask)):
        problems.append("its call has no name, or doesn't say what it asks")
    if any(_is_here(given, entry) and entry.name == call.name for entry in given.entries):
        problems.append("its call has the name of one it already made in this round")
    if type(call.passes) is not tuple or any(type(key) is not EntryKey for key in call.passes):
        return (*problems, "what its call passes on isn't a list of replies")
    replies = {entry.key for entry in given.entries if isinstance(entry, Replied)}
    if any(key not in replies for key in call.passes):
        problems.append("its call passes on a reply that isn't in the record")
    return tuple(problems)


def _is_here(given: Given, entry: Entry) -> bool:
    return isinstance(entry, Called) and (entry.stage, entry.round) == (given.stage, given.round)


def _kind_of_call_problems(given: Given, call: Call) -> tuple[str, ...]:
    if isinstance(call, PersonCall):
        if type(call.of) is ActorKind and call.of in PEOPLE:
            return ()
        return ("its call is of a kind of actor that isn't a person",)
    if not isinstance(call, ModuleCall):
        return ()
    if not _are_names((call.module,)):
        return ("its call names no module",)
    if not _are_names(call.may_act_on) or not _are_names(call.may_delete):
        return ("what its module may act on or delete isn't a list of names",)
    problems = []
    if not set(call.may_act_on) <= given.named():
        problems.append("its module may act on something the work doesn't name")
    if not set(call.may_delete) <= set(call.may_act_on):
        problems.append("its module may delete something it may not act on")
    return tuple(problems)


def _are_names(value: object) -> bool:
    return type(value) is tuple and all(type(name) is str and name.strip() for name in value)
