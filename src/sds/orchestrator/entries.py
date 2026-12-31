"""The entries the orchestrator adds to a work's record.

An entry is never changed. Its key is what it's about, so a repeated step makes the same entry and
adds nothing.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import ClassVar, Final

from sds.identity_and_secrets.values import Fingerprint
from sds.make.candidate import Candidate
from sds.modules.github.repository import COMMIT
from sds.orchestrator.actors import PEOPLE, Actor, ActorKind
from sds.orchestrator.calls import Call, EntryKey, Reply
from sds.orchestrator.stages import ORDER, Stage
from sds.propose.proposal_version import ProposalVersion
from sds.propose.refusals import Refusal
from sds.propose.tasks import check_tasks


class Outcome(Enum):
    DONE = "done"
    NOTHING_NEEDED = "nothing was needed"
    FAILED = "failed"
    CALL = "a station is called"
    STUCK = "the work is stuck"
    HELD = "the change is held"
    MADE = "the candidate is made"


ENDS_A_STAGE = frozenset({Outcome.DONE, Outcome.NOTHING_NEEDED, Outcome.FAILED})


class ConflictError(Exception):
    """A different entry is already where this one goes."""


@dataclass(frozen=True, kw_only=True)
class Entry:
    """`at` isn't part of what an entry is: the same step repeated later makes the same entry."""

    by_whom: ClassVar[frozenset[ActorKind]] = frozenset()

    work: str
    stage: Stage
    round: int
    by: Actor
    at: datetime = field(compare=False)

    def __post_init__(self) -> None:
        if type(self.by) is not Actor:
            raise ValueError(f"an entry names an actor, not {type(self.by).__name__}")
        if self.by.kind not in self.by_whom:
            raise ValueError(f"{type(self).__name__} can't be by {self.by.kind.value}")
        if type(self.work) is not str or not self.work.strip():
            raise ValueError("an entry names its work")
        if type(self.stage) is not Stage:
            raise ValueError(f"not a stage: {self.stage!r}")
        if type(self.round) is not int or self.round < 1:
            raise ValueError(f"not a round: {self.round!r}")
        check_time(self.at)

    @property
    def name(self) -> str:
        return ""

    @property
    def key(self) -> EntryKey:
        return EntryKey(type(self).__name__, self.work, self.stage, self.round, self.name)


@dataclass(frozen=True, kw_only=True)
class Moved(Entry):
    """The work arrived at the stage."""

    by_whom = frozenset({ActorKind.INSTANCE})


@dataclass(frozen=True, kw_only=True)
class Requested(Entry):
    """A request from a person at the client, held as typed, at Intake: the work it starts.

    Its work is named from the request's own name, which is also its name in the record's key. It
    names the one member the work is about: `client` is the client's name and `member` the member's
    own name. It approves nothing.
    """

    by_whom = frozenset({ActorKind.PERSON_AT_THE_CLIENT})

    text: str
    client: str
    member: str

    def __post_init__(self) -> None:
        super().__post_init__()
        if (self.stage, self.round) != (Stage.INTAKE, 1):
            raise ValueError("a request starts its work, so it's at Intake, round 1")
        if type(self.text) is not str or not self.text.strip():
            raise ValueError("a request says what is asked")
        for what, name in (("a client", self.client), ("a member", self.member)):
            if type(name) is not str or not name.strip():
                raise ValueError(f"a request names {what}")

    @property
    def name(self) -> str:
        return self.work


@dataclass(frozen=True, kw_only=True)
class Happened(Entry):
    """A reported fact whose kind named a kind of change, at Intake: the work it starts.

    It's the "something happened" door's first entry, as `Requested` is the "someone asked" door's.
    It's by the module that reported the fact. It names the client, the member, the fact's own
    name, and the kind of change the fact's rule gave, so the work keeps the kind that started it.
    The fact's values stay in the member's record, in its `Reported`. Its name is its work's, and it
    approves nothing.
    """

    by_whom = frozenset({ActorKind.MODULE})

    client: str
    member: str
    fact: str
    kind: str

    def __post_init__(self) -> None:
        super().__post_init__()
        if (self.stage, self.round) != (Stage.INTAKE, 1):
            raise ValueError("a reported fact starts its work, so it's at Intake, round 1")
        for what, name in (
            ("a client", self.client),
            ("a member", self.member),
            ("its fact", self.fact),
            ("its kind of change", self.kind),
        ):
            if type(name) is not str or not name.strip():
                raise ValueError(f"the work a fact starts names {what}")

    @property
    def name(self) -> str:
        return self.work


class WhyRotate(Enum):
    EXPOSED = "the secret is exposed"
    PAST_ITS_AGE = "the secret is past its rotation age"
    # Read one release before it's written.
    THE_WARDEN_ASKED = "the Warden asked for it"


@dataclass(frozen=True, kw_only=True)
class SecretToRotate(Entry):
    """A secret SDS makes for itself, to be rotated, at Intake: the work it starts, through the
    "something happened" door (house rules 1 and 2).

    It's the reported fact itself, held as the work's own first entry: the secret is the client's
    instance's, not a member's, so it names the client and no member, and no member's record holds
    it (HQ's answer to B2, 2026-12-16). It's by the module that reported it, or by the Warden, who
    opens one for no reason but that they asked. It names the secret by the store's name, why it's
    rotated, the fact's own name, and the kind of change. Its name is its work's, and it approves
    nothing.
    """

    # The Warden's is read one release before it's written.
    by_whom = frozenset({ActorKind.MODULE, ActorKind.WARDEN})

    client: str
    secret: str
    why: WhyRotate
    fact: str
    kind: str

    def __post_init__(self) -> None:
        super().__post_init__()
        if (self.stage, self.round) != (Stage.INTAKE, 1):
            raise ValueError("a secret to rotate starts its work, so it's at Intake, round 1")
        if type(self.why) is not WhyRotate:
            raise ValueError("a secret to rotate says why, as a `WhyRotate`")
        if self.by.kind is ActorKind.WARDEN and not self.the_warden_asked:
            raise ValueError("a secret to rotate by the Warden says that the Warden asked for it")
        for what, name in (
            ("a client", self.client),
            ("its secret", self.secret),
            ("its fact", self.fact),
            ("its kind of change", self.kind),
        ):
            if type(name) is not str or not name.strip():
                raise ValueError(f"the work a secret to rotate starts names {what}")

    @property
    def the_warden_asked(self) -> bool:
        return self.why is WhyRotate.THE_WARDEN_ASKED

    @property
    def name(self) -> str:
        return self.work


@dataclass(frozen=True, kw_only=True)
class Proposed(Entry):
    """One proposal version, at Propose.

    For a request, a model writes it, or the Warden standing in for one, and it holds no kind of
    change: a model never says the kind (rule 22). For work that came in because something
    happened, the module that reported the fact writes it, or for a rotation the secret store
    module, and it holds that work's kind.

    Its name is its number, so a new version is a new entry under the next number, and none is
    changed. Its fingerprint isn't kept: it's derived from the version.
    """

    by_whom = frozenset({ActorKind.MODEL, ActorKind.WARDEN, ActorKind.MODULE})

    number: int
    version: ProposalVersion

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.stage is not Stage.PROPOSE:
            raise ValueError("a proposal version is written at Propose")
        if type(self.number) is not int or self.number < 1:
            raise ValueError("a proposal version's number is a whole number from 1")
        if type(self.version) is not ProposalVersion:
            raise ValueError("a proposal version's entry holds a proposal version")
        by_a_module = self.by.kind is ActorKind.MODULE
        if by_a_module and self.version.kind is None:
            raise ValueError("a proposal version by a module holds its work's kind of change")
        if not by_a_module and self.version.kind is not None:
            raise ValueError(
                "a proposal version by a model, or by the Warden standing in for one, "
                "holds no kind of change"
            )

    @property
    def name(self) -> str:
        return str(self.number)


@dataclass(frozen=True, kw_only=True)
class BrokenDown(Entry):
    """Propose's breakdown of a proposal version into tasks, for Make (D-112).

    It's kept beside the version, never in it, so the version's stored content and its fingerprint
    don't hold the tasks. Whoever wrote the draft the version came from writes it: a model, or the
    Warden standing in for one. The conveyor adds it before the version, so a step run again after
    it finds it a repeat. Its name is the version's number.
    """

    by_whom = frozenset({ActorKind.MODEL, ActorKind.WARDEN})

    number: int
    tasks: tuple[str, ...]

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.stage is not Stage.PROPOSE:
            raise ValueError("a breakdown is written at Propose")
        if type(self.number) is not int or self.number < 1:
            raise ValueError("a breakdown names its proposal version's number, from 1")
        check_tasks(self.tasks)

    @property
    def name(self) -> str:
        return str(self.number)


@dataclass(frozen=True, kw_only=True)
class DraftTried(Entry):
    """One send of Propose's draft call to a model: the try's number, what it cost, and why its
    draft wasn't used, as a `Refusal` in fixed words, or None for a draft given to the conveyor. It
    holds nothing from the reply (rule 23).

    Propose's draft station counts a round's tries from these, every send among them, so a restart
    or a reply the conveyor didn't keep gives none again (rule 21), and tells the model why its last
    draft wasn't used. Its name is the try's number.
    """

    by_whom = frozenset({ActorKind.MODEL})

    number: int
    cost: int
    reason: Refusal | None

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.stage is not Stage.PROPOSE:
            raise ValueError("a draft is tried at Propose")
        if type(self.number) is not int or self.number < 1:
            raise ValueError("a try's number is a whole number from 1")
        if type(self.cost) is not int or self.cost < 0:
            raise ValueError("a try's cost is a whole number from 0")
        if self.reason is not None and type(self.reason) is not Refusal:
            raise ValueError("a try says why its draft wasn't used, as a `Refusal`, or None")

    @property
    def name(self) -> str:
        return str(self.number)


@dataclass(frozen=True, kw_only=True)
class ModelSendStarted(Entry):
    """A send to a model in a model call at Make that has started: the call's name, the send's
    number in that call, counted over every run of the call, and the most it may cost. Make's model
    loop adds it before the send, so a send the instance never heard back from still counts its
    `most_cost` (rule 37). The `ModelSent` with the same call and number settles it (rule 28). Its
    name is the call's name and the send's number.
    """

    by_whom = frozenset({ActorKind.MODEL})

    call_name: str
    number: int
    most_cost: int

    def __post_init__(self) -> None:
        super().__post_init__()
        _check_send(self.stage, self.call_name, self.number)
        if type(self.most_cost) is not int or self.most_cost < 0:
            raise ValueError("the most a send may cost is a whole number from 0")

    @property
    def name(self) -> str:
        return f"{self.call_name}: send {self.number}"


def _check_send(stage: Stage, call_name: object, number: object) -> None:
    if stage is not Stage.MAKE:
        raise ValueError("a model call's send is counted at Make")
    if type(call_name) is not str or not call_name.strip():
        raise ValueError("a send names its model call")
    if type(number) is not int or number < 1:
        raise ValueError("a send's number is a whole number from 1")


@dataclass(frozen=True, kw_only=True)
class ModelSent(Entry):
    """One send to a model in a model call at Make: the call's name, the send's number in that
    call, counted over every run of the call, and what the send cost. Make's model loop adds it as
    soon as the send answers, settling the send's `ModelSendStarted`, so the spend is in the record
    even when the attempt then raises or the instance restarts, and the budget counts it (rule 37).
    A cost the model station couldn't read is kept as the most the send was allowed. Neither entry
    holds anything the model said (rule 23). Its name is the call's name and the send's number.
    """

    by_whom = frozenset({ActorKind.MODEL})

    call_name: str
    number: int
    cost: int

    def __post_init__(self) -> None:
        super().__post_init__()
        _check_send(self.stage, self.call_name, self.number)
        if type(self.cost) is not int or self.cost < 0:
            raise ValueError("a send's cost is a whole number from 0")

    @property
    def name(self) -> str:
        return f"{self.call_name}: send {self.number}"


class Answer(Enum):
    """The client's answer to a proposal version."""

    APPROVE = "approve"
    REFUSE = "refuse"


@dataclass(frozen=True, kw_only=True)
class Answered(Entry):
    """A person at the client's answer to one proposal version, at Decide: approve or refuse, with
    a reason if they give one.

    `fingerprint` is that version's, computed from the stored version. Its name is the version's
    number, so a version has one answer, and the record refuses a different one.
    """

    by_whom = frozenset({ActorKind.PERSON_AT_THE_CLIENT})

    number: int
    fingerprint: Fingerprint
    answer: Answer
    reason: str | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.stage is not Stage.DECIDE:
            raise ValueError("an answer to a proposal version is given at Decide")
        if type(self.number) is not int or self.number < 1:
            raise ValueError("a proposal version's number is a whole number from 1")
        if type(self.fingerprint) is not Fingerprint:
            raise ValueError("an answer holds the fingerprint of the version it answers")
        if type(self.answer) is not Answer:
            raise ValueError("an answer is approve or refuse")
        _check_reason(self.reason, "an answer's reason")

    @property
    def name(self) -> str:
        return str(self.number)


@dataclass(frozen=True, kw_only=True)
class Reminded(Entry):
    """The client is reminded to answer proposal version `number`, which Decide asked them to
    answer, once the wait at Decide passes the instance's reminder time (rule 21). It's the
    instance's (rule 11). Nothing is sent: Change Manager shows it from the record. Its name is the
    version's number, so a version has one reminder, and a step run again adds nothing."""

    by_whom = frozenset({ActorKind.INSTANCE})

    number: int

    def __post_init__(self) -> None:
        super().__post_init__()
        _check_at_decide(self, self.number)

    @property
    def name(self) -> str:
        return str(self.number)


@dataclass(frozen=True, kw_only=True)
class Expired(Entry):
    """Proposal version `number`, which Decide asked the client to answer, wasn't answered within
    Decide's time limit (rule 21). The work ends as a refusal ends it (D-119), and no answer after
    it is an approval (rules 7 and 31). It's the instance's (rule 11).

    `fingerprint` is that version's, computed from the stored version. Its name is the version's
    number, so a version expires once."""

    by_whom = frozenset({ActorKind.INSTANCE})

    number: int
    fingerprint: Fingerprint

    def __post_init__(self) -> None:
        super().__post_init__()
        _check_at_decide(self, self.number)
        if type(self.fingerprint) is not Fingerprint:
            raise ValueError("an expiry holds the fingerprint of the version that expired")

    @property
    def name(self) -> str:
        return str(self.number)


def _check_at_decide(entry: Entry, number: object) -> None:
    if entry.stage is not Stage.DECIDE:
        raise ValueError(f"{type(entry).__name__} is at Decide")
    if type(number) is not int or number < 1:
        raise ValueError("a proposal version's number is a whole number from 1")


# What Make made is under this one name, so a round has one, and a retry finds the one kept.
MADE: Final = "candidate"


@dataclass(frozen=True, kw_only=True)
class Made(Entry):
    """What Make made, at Make: the candidate, which isn't live (D-121).

    The module that made it writes it, never a model (rules 22 and 34), and it holds nothing that
    picks or tunes a check. Verify checks it, and Release puts it live, matched by its fingerprint,
    which is derived from the candidate (rule 27).
    """

    by_whom = frozenset({ActorKind.MODULE})

    candidate: Candidate

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.stage is not Stage.MAKE:
            raise ValueError("what Make made is written at Make")
        if type(self.candidate) is not Candidate:
            raise ValueError("what Make made holds a candidate")

    @property
    def name(self) -> str:
        return MADE


@dataclass(frozen=True, kw_only=True)
class StageLine(Entry):
    """What the stage did, or that nothing was needed. `names` are what the work may act on."""

    by_whom = frozenset({ActorKind.INSTANCE})

    outcome: Outcome
    line: str
    names: tuple[str, ...] = ()
    facts: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.outcome not in ENDS_A_STAGE:
            raise ValueError(f"not an outcome that ends a stage: {self.outcome!r}")
        if not self.line.strip():
            raise ValueError("a stage's line says what was done, or that nothing was needed")


@dataclass(frozen=True, kw_only=True)
class Called(Entry):
    """A station is called. It's in the record before the station is asked.

    `stands_in_for` is a module that isn't built. The person who is asked keeps the call, even when
    the module is built before they reply.
    """

    by_whom = frozenset({ActorKind.INSTANCE})

    call: Call
    stands_in_for: str | None = None

    @property
    def name(self) -> str:
        return self.call.name


@dataclass(frozen=True, kw_only=True)
class Replied(Entry):
    """`stood_in_for` is the module that isn't built, when a person did its job."""

    by_whom = PEOPLE | {ActorKind.MODULE, ActorKind.MODEL}

    call_name: str
    reply: Reply
    stood_in_for: str | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.reply.by != self.by:
            raise ValueError("a reply's entry names whoever replied")

    @property
    def name(self) -> str:
        return self.call_name


@dataclass(frozen=True, kw_only=True)
class Accepted(Entry):
    """The client accepts the result of a round of work they asked for."""

    by_whom = frozenset({ActorKind.PERSON_AT_THE_CLIENT})

    def __post_init__(self) -> None:
        super().__post_init__()
        _check_release(self)


@dataclass(frozen=True, kw_only=True)
class NotAccepted(Entry):
    """The client doesn't accept the result of a round of work they asked for (D-132), with a
    reason if they give one. The reason is theirs and stays in this entry only.

    Its key has no name, as `Accepted`'s has none, so a round holds one.
    """

    by_whom = frozenset({ActorKind.PERSON_AT_THE_CLIENT})

    reason: str | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        _check_release(self)
        _check_reason(self.reason, "a reason for not accepting")


@dataclass(frozen=True, kw_only=True)
class AcceptedByCheck(Entry):
    """SDS's own check at Verify is the acceptance of covered work: a machine's (rule 31).

    It's a kind of its own, never an `Accepted`, so it's never read as a person's acceptance.
    """

    by_whom = frozenset({ActorKind.INSTANCE})

    def __post_init__(self) -> None:
        super().__post_init__()
        _check_release(self)


@dataclass(frozen=True, kw_only=True)
class AcceptedAsTheSameChange(Entry):
    """SDS's same-change check is the acceptance of a rebuilt round: a machine's (rule 31, D-136).

    `matched_round` is the earlier round whose client acceptance the rebuilt round's change matched.
    It's a kind of its own, never an `Accepted`, so it's never read as the client's acceptance. Its
    key has no name, as `Accepted`'s has none, so a round holds one.
    """

    by_whom = frozenset({ActorKind.INSTANCE})

    matched_round: int

    def __post_init__(self) -> None:
        super().__post_init__()
        _check_release(self)
        if type(self.matched_round) is not int or not 1 <= self.matched_round < self.round:
            raise ValueError("the round it matched is an earlier round, by its number")


def _check_reason(reason: object, what: str) -> None:
    """The client's reason is text that isn't blank, or there's none."""
    if reason is not None and (type(reason) is not str or not reason.strip()):
        raise ValueError(f"{what} is text, or there's none")


def _check_release(acceptance: Entry) -> None:
    if acceptance.stage is not Stage.RELEASE:
        raise ValueError("acceptance is Release's entry condition, so its stage is Release")


@dataclass(frozen=True, kw_only=True)
class Stopped(Entry):
    """The work goes no further. It's an alert.

    `number` counts the stops at its work, stage, and round, from 1, and its name is `stop_name`'s
    for it: the first is "", as every stop stored before stops were numbered is (rule 28), and a
    later one, after the Warden's retry lifted the one before (D-153), is a new entry under the next
    number.
    """

    by_whom = frozenset({ActorKind.INSTANCE})

    reason: str
    number: int = 1

    def __post_init__(self) -> None:
        super().__post_init__()
        if type(self.number) is not int or self.number < 1:
            raise ValueError("a stop's number is a whole number from 1")

    @property
    def name(self) -> str:
        return stop_name(self.number)


def stop_name(number: int) -> str:
    """The name of the stop numbered `number` at its place: "" for the first, and its number for a
    later one."""
    return "" if number == 1 else str(number)


def stop_number(name: object) -> int:
    """The number of the stop named `name`, which is `stop_name`'s for it. Any other name raises."""
    if type(name) is str and is_stop_name(name):
        return int(name) if name else 1
    raise ValueError("a stop's name is empty, or its number from 2")


def is_stop_name(name: object) -> bool:
    """Whether `name` is `stop_name`'s for some stop: empty, or a number from 2 written with no
    leading zero. It reads the digits without converting them, so no length of name raises."""
    if type(name) is not str:
        return False
    return name == "" or (
        name.isascii() and name.isdecimal() and not name.startswith("0") and name != "1"
    )


def names_a_stop_at(stage: Stage, name: object) -> bool:
    """Whether `name`, at `stage`, is a stop's name where the Warden's retry names a stop (D-153).
    There, a retry of that name lifts a stop, and no stuck entry has it (D-158).

    At Watch and report it's any stop's name. At Make, Verify, and Release it's the first stop's
    alone, "": a number there may be a call's name, which a retry there names. So a retry lifts no
    later stop there, and the Warden's second close ends one."""
    if Stopped not in RETRY_NAMES.get(stage, ()):
        return False
    return is_stop_name(name) if stage is Stage.WATCH_AND_REPORT else name == ""


@dataclass(frozen=True, kw_only=True)
class Stuck(Entry):
    """The work is stuck and comes to the Warden. At Make: the landlord or GitHub refused an ask
    Make needs for the candidate, the install failed or timed out, the launch was gone before the
    round's commit was written, the launch's files held a symlink, or the toolchain's module refused
    the member's manifest (D-165). At Release: GitHub refused Release's merge for its own reason (HQ
    decision D-127), the landlord refused a set of a setting (D-160) or the deploy (D-143), or a
    head read, before the sets or after them, found the default branch moved past the merge (D-147).
    At Watch and report, after a failed health check: a step of the rollback was refused, failed, or
    couldn't be checked (`sds.watch_and_report.revert`, D-158, D-162), before the app went back, or
    once it had and the default branch hadn't followed. It isn't a failed round.

    `call_name` names the call whose `Replied`, at the same work, stage, and round, holds why: that
    reply is the one home of what was said, GitHub's or the landlord's words or the moved head, and
    this entry holds none of it. `STUCK_AT` holds the stages where it's taken. Its name is
    `call_name`, so a later refusal under a new call name in the same round is a new entry. The
    Warden's `Retried` of the same call name answers it, and the work is no longer stuck. At Watch
    and report a retry with a stop's name lifts a stop, so a stuck entry there never has a stop's
    name.
    """

    by_whom = frozenset({ActorKind.INSTANCE})

    call_name: str

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.stage not in STUCK_AT:
            raise ValueError(f"work is stuck only at {stages_said(STUCK_AT)}")
        if type(self.call_name) is not str or not self.call_name.strip():
            raise ValueError("a stuck entry names the call whose reply refused")
        if names_a_stop_at(self.stage, self.call_name):
            raise ValueError("a stuck entry at Watch and report never has a stop's name")

    @property
    def name(self) -> str:
        return self.call_name

    @property
    def said(self) -> str:
        """The stage and the call, and nothing any reply said: the reply holds why."""
        return (
            f"stuck at {self.stage.value}; why is in the record, "
            f"in the reply to the call {self.call_name}"
        )


class WhyLeft(Enum):
    """Why Make left a launch after the round's commit was written, in SDS's own words, chosen from
    the landlord's answer to its removal and never from the reply's text (D-165)."""

    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"


# What a launch left says of why, for each answer.
BECAUSE: Final = {
    WhyLeft.REFUSED: "its removal was refused",
    WhyLeft.COULDNT_CHECK: "its removal couldn't be checked in any try",
}


@dataclass(frozen=True, kw_only=True)
class LaunchLeft(Entry):
    """Make left the round's launch for the landlord's time limit, which removes every launch
    (D-163, D-165): after the round's commit was written, the landlord refused the launch's removal,
    or couldn't check it in any try. The work goes on to Verify, and the alarm raises it from this
    entry to the Warden.

    It's a stage's own entry, so it's the instance's, as Make's line is (rule 11). It holds why, in
    SDS's own words, and nothing from the reply. Its key has no name, so a round holds one.
    """

    by_whom = frozenset({ActorKind.INSTANCE})

    why: WhyLeft

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.stage is not Stage.MAKE:
            raise ValueError("a launch is left only at Make")
        if type(self.why) is not WhyLeft:
            raise ValueError("a launch left says why: refused, or couldn't check")

    @property
    def said(self) -> str:
        """The stage, the round, and why, from nothing outside SDS."""
        return (
            f"left a launch at {self.stage.value}, round {self.round}, for the landlord's time "
            f"limit, which removes it: {BECAUSE[self.why]}"
        )


@dataclass(frozen=True, kw_only=True)
class Held(Entry):
    """The change is held at Watch and report (rule 36, D-154, D-156): the app failed its health
    check after the release. The work waits held, with no line, and it's raised to the Warden as an
    alert (rule 21).

    `commit` is the commit before the merge when the change was rolled back: SDS deployed it, and
    the app reports it. The default branch then follows, and the work waits until the Warden lifts
    the hold. It's None when nothing was rolled back, since the release changed a setting, which a
    revert doesn't undo (D-154 addition 3): the app still runs the failed release, and there's
    nothing to retry, so the work waits until it's closed or cancelled, and the hold until the
    Warden lifts it (D-156 change 4).

    It's the instance's act under house rule 3 (rule 11). Its key has no name, so a work holds one
    in each round. It holds that commit's id, or none, and nothing from any reply.
    """

    by_whom = frozenset({ActorKind.INSTANCE})

    commit: str | None

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.stage is not Stage.WATCH_AND_REPORT:
            raise ValueError("work is held only at Watch and report")
        if self.commit is not None and (
            type(self.commit) is not str or COMMIT.fullmatch(self.commit) is None
        ):
            raise ValueError(
                "a hold names the commit the app is back on, 40 lowercase hex, or none"
            )

    @property
    def said(self) -> str:
        """That the change was rolled back, the commit the app runs while the default branch
        follows, and that the work is held; or, with nothing rolled back, that the app still runs
        the failed release, and what ends the hold. Never the setting, nor its value (rule 23)."""
        if self.commit is None:
            return (
                f"held at {self.stage.value}: the app failed its health check after the release, "
                "and nothing was rolled back, since a revert doesn't undo the setting the release "
                "changed: the app still runs the failed release, and the setting's change stays. "
                "Nothing is retried: the Warden lifts the hold once the work is closed or cancelled"
            )
        return (
            f"held at {self.stage.value}: the change was rolled back, and the app runs the commit "
            f"before the merge, {self.commit}, while the default branch follows it with a revert; "
            "the work is held until the Warden lifts the hold"
        )


@dataclass(frozen=True, kw_only=True)
class Retried(Entry):
    """The Warden retries Propose on a request whose drafts all failed: the draft station gets its
    tries again (`sds.propose.draft_station`), and its time limit starts again. The Warden retries
    Make on work stuck there, or on work waiting there past its time limit (D-165, which applies
    D-145 at Make): the retry starts a new launch and Make runs again. The Warden retries Verify on
    work waiting there past its time limit (D-135 and D-145, read for Verify): Verify asks each read
    afresh and its check runs again. The Warden retries Release on stuck work (HQ decision D-127),
    or on work waiting at Release past its time limit (D-144, D-145), at the stage and round where
    the work stands. Or the Warden retries Watch and report on work stuck there (D-158), on work
    waiting there on a failed health read when SDS can't say whether the app was failing before the
    merge (D-157 A). Or the Warden retries work closed or cancelled that SDS stopped at Make or
    later (D-153): before Watch and report, the stage doesn't run again, and the work goes on to
    Watch and report. It isn't a failed round, so the round doesn't change and rule 37's count
    doesn't move.

    `call_name` is its name, and `RETRY_NAMES` says what it names at its stage. For stuck work it's
    the call name of the `Stuck` it retries, so one retry answers one stuck entry. At Propose it's
    the number of the draft's try it follows, the `DraftTried`'s name. For other waiting work it's
    the call name of the latest `Replied` at the stage in the round, at Make, at Verify, at Release,
    or, for the failed health read, at Watch and report, so a retry sent again with no new reply is
    a repeat. A stop's name (`names_a_stop_at`) names the `Stopped` it lifts, so one retry lifts one
    stop, and any other name names a stuck entry or a reply. It holds no text of
    its own and none of GitHub's words.
    """

    by_whom = frozenset({ActorKind.WARDEN})

    call_name: str

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.stage not in RETRY_NAMES:
            raise ValueError(f"the Warden retries only at {stages_said(RETRY_NAMES)}")
        if not self.names_a_stop and (
            type(self.call_name) is not str or not self.call_name.strip()
        ):
            raise ValueError("a retry names the call of the stuck entry or the reply it retries")

    @property
    def name(self) -> str:
        return self.call_name

    @property
    def names_a_stop(self) -> bool:
        """Whether it names a `Stopped`, which it lifts (D-153): at a stage where a retry names a
        stop, when its name is a stop's name."""
        return names_a_stop_at(self.stage, self.call_name)


@dataclass(frozen=True, kw_only=True)
class Lifted(Entry):
    """The Warden lifts the hold on work SDS held at Watch and report (rule 36, HQ decisions D-128
    and D-156), at the stage and round of its `Held` entry. For a change rolled back, the next step
    sends the work round again at Make, in the next round, under rule 37's budget; work held with
    nothing rolled back is lifted only once it's closed or cancelled, and then it ends there.

    It's the Warden's alone (rule 11), and it adds no approval, answer, or directive (rule 7). It
    holds no text of its own. Its key has no name, so a held round holds one lift.
    """

    by_whom = frozenset({ActorKind.WARDEN})

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.stage is not Stage.WATCH_AND_REPORT:
            raise ValueError("the Warden lifts a hold only at Watch and report")


# What the Warden's retry names at each stage where there is one, at its work, stage, round, and
# name: at Propose, a draft's try; at Make, a stuck entry or a reply (D-165, which applies D-145 at
# Make); at Verify, a reply (D-145 read for Verify, since Verify raises no work as stuck); at
# Release, a stuck entry or a reply (D-127, D-144, D-145); at Watch and report, a stuck entry
# (D-158) or a reply (D-157 A); and at each from Make on, a stop on work that had ended (D-153).
# `names_a_stop_at` tells a stop apart by the name.
# The Warden's act, not the record, takes a retry naming a reply at Watch and report only for a
# failed health read (`sds.orchestrator.retrying`).
RETRY_NAMES: Final[Mapping[Stage, tuple[type[Entry], ...]]] = {
    Stage.PROPOSE: (DraftTried,),
    Stage.MAKE: (Stuck, Replied, Stopped),
    Stage.VERIFY: (Replied, Stopped),
    Stage.RELEASE: (Stuck, Replied, Stopped),
    Stage.WATCH_AND_REPORT: (Stuck, Replied, Stopped),
}


# The stages where work is stuck: those where the Warden's retry names a stuck entry.
STUCK_AT: Final = frozenset(stage for stage, names in RETRY_NAMES.items() if Stuck in names)


def stages_said(stages: Iterable[Stage], last_joined_by: str = "or") -> str:
    """The stages in the flow's order, as a sentence says them: "Release or Watch and report", or
    "Make, Release, or Watch and report". A refusal that names where work is stuck or waits builds
    its words with this from the stages' one home, such as `STUCK_AT`."""
    named = frozenset(stages)
    names = [stage.value for stage in ORDER if stage in named]
    if len(names) < 3:
        return f" {last_joined_by} ".join(names)
    return f"{', '.join(names[:-1])}, {last_joined_by} {names[-1]}"


# The stages of work that reached Make. Work closed or cancelled at one of them goes on to Watch
# and report (D-148), and its close or cancel says what was done there (D-151); the Warden may
# close work stopped at one of them (D-150).
FROM_MAKE: Final = ORDER[ORDER.index(Stage.MAKE) :]


# The stages from Release on. A move into one of them starts Release (`sds.orchestrator.place`).
FROM_RELEASE: Final = ORDER[ORDER.index(Stage.RELEASE) :]


@dataclass(frozen=True, kw_only=True)
class Cancelled(Entry):
    """A person at the client cancels their own work, at the stage and round where it stands.

    A cancel comes before Release starts, so its stage is never Release. It's before Release, or at
    Watch and report for held work, from the hold (HQ decision D-156): the record takes one there
    only in the round of a `Held` with no `Lifted` (`sds.record.cancelled_check`). `account` is
    what was done at that stage (`check_account`). Its key has no name, so a work has one cancel in
    one place.
    """

    by_whom = frozenset({ActorKind.PERSON_AT_THE_CLIENT})

    account: str | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        check_account(self, self.account)
        if self.stage is Stage.RELEASE:
            raise ValueError("a cancel comes before Release starts, so its stage isn't Release")


@dataclass(frozen=True, kw_only=True)
class Closed(Entry):
    """The Warden closes work that came to them, that SDS raised as stuck, that waits past its time
    limit, that SDS holds at Watch and report, or that SDS stopped, at the stage and round where it
    stands. Closed held work stays held until the Warden lifts the hold. Or the Warden closes, a
    second time, work closed or cancelled that SDS stopped at Make or later, or that's past Watch
    and report's time limit (D-153): the second close, which ends the work where it stands.

    `ends_stop` is None for a first close, and for a second close the number of the stop it ends
    at its place, or, when no stop shows there, the number the next one would have
    (`sds.orchestrator.place.stop_a_second_close_names`). `account` is what was done at that stage
    (`check_account`); a second close always holds Watch and report's. A first close's name is "",
    as every close stored before the second close is (rule 28), so a work has one first close in one
    place. A second close's name is `second_close_name`'s for its stop, as a retry names the stop it
    lifts, so it never shares a key with a first close at Watch and report, or with a second close
    of another stop. Who may close what is `sds.orchestrator.closing`'s to say.
    """

    by_whom = frozenset({ActorKind.WARDEN})

    account: str | None = None
    ends_stop: int | None = None

    def __post_init__(self) -> None:
        super().__post_init__()
        check_account(self, self.account)
        if self.ends_stop is None:
            return
        if type(self.ends_stop) is not int or self.ends_stop < 1:
            raise ValueError("the stop a second close ends is named by its number, from 1")
        if self.stage not in FROM_MAKE:
            raise ValueError("a second close is at Make or later")
        if self.account is None:
            raise ValueError("a second close holds Watch and report's account")

    @property
    def second(self) -> bool:
        """Whether it's the Warden's second close (D-153)."""
        return self.ends_stop is not None

    @property
    def name(self) -> str:
        return "" if self.ends_stop is None else second_close_name(self.ends_stop)


# What a second close's name starts with: the name of the stop it ends follows it, after a space,
# when that name isn't "".
SECOND_CLOSE: Final = "second"


def second_close_name(number: int) -> str:
    """The name of the second close that ends the stop numbered `number` at its place: "second" for
    the first stop, and "second <n>" for stop n from 2, after `stop_name`'s numbering."""
    stop = stop_name(number)
    return SECOND_CLOSE if stop == "" else f"{SECOND_CLOSE} {stop}"


def stop_a_close_ends(name: object) -> int | None:
    """The number of the stop a close named `name` ends: None for a first close, named "", and the
    stop's number for a second close, named `second_close_name`'s for it. Any other name raises."""
    if name == "":
        return None
    if name == SECOND_CLOSE:
        return 1
    later = f"{SECOND_CLOSE} "
    if type(name) is str and name.startswith(later):
        number = stop_number(name.removeprefix(later))
        if number > 1:
            return number
    raise ValueError("a close's name is empty, or a second close's for the stop it ends")


def check_account(entry: Entry, account: object) -> None:
    """A cancel's or a close's `account` is what was done at the stage where the work stood, for
    work that reached Make: the account of that stage, which gets no second line (rule 6, HQ
    decision D-151). `sds.orchestrator.stage_account` builds it from the record when the act is
    taken. It's None before Make, and in a row stored before entries held it (rule 28).

    It's part of what the entry is, so one built from a newer record isn't a repeat."""
    if account is None:
        return
    if type(account) is not str or not account.strip():
        raise ValueError("what was done at the stage is text that isn't blank, or there's none")
    if entry.stage not in FROM_MAKE:
        raise ValueError("work ended before Make keeps no text of what was done")


class CaseForTheWarden(Enum):
    """Why a request comes to the Warden at Propose in place of a proposal (HQ decision D-101)."""

    TOO_BIG = "too big"
    TOO_VAGUE = "too vague"
    NOT_OFFERED = "not offered"


CASE_REFUSED = "a case for the Warden is too big, too vague, or not offered"


def case_named(value: object) -> CaseForTheWarden:
    """The case whose words are `value`, such as a model's flag (rule 30). The refusal doesn't
    repeat it."""
    case = next((case for case in CaseForTheWarden if case.value == value), None)
    if case is None:
        raise ValueError(CASE_REFUSED)
    return case


@dataclass(frozen=True, kw_only=True)
class CameToTheWarden(Entry):
    """A request that's too big, too vague, or not offered comes to the Warden, at Propose.

    Its actor is who called the case: a model, which may only flag it (rule 22), or a module's
    mechanical check. It holds no text. Its key has no name, so a work has one in each round, and
    another case or caller in the same place is a conflict.
    """

    by_whom = frozenset({ActorKind.MODEL, ActorKind.MODULE})

    case: CaseForTheWarden

    def __post_init__(self) -> None:
        super().__post_init__()
        if self.stage is not Stage.PROPOSE:
            raise ValueError("a request comes to the Warden at Propose")
        if type(self.case) is not CaseForTheWarden:
            raise ValueError(CASE_REFUSED)

    @property
    def said(self) -> str:
        """The case and who called it, from nothing a client typed."""
        return f"the request is {self.case.value}, called by {self.by.kind.value} {self.by.name}"


def check_time(at: object) -> None:
    if not isinstance(at, datetime) or at.utcoffset() is None:
        raise ValueError("a time needs a time zone")


def is_repeat(kept: Iterable[Entry], entry: Entry) -> bool:
    """Whether the record already holds this entry. A record asks this before it adds one."""
    for other in kept:
        if other.key != entry.key:
            continue
        if other == entry:
            return True
        raise ConflictError(
            f"{entry.work}: another {entry.key.kind} is at {entry.stage.value}, round {entry.round}"
        )
    return False
