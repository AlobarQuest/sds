"""Work that stands at Release, for Release's tests: built entry by entry, or run on the conveyor.

`AtRelease` builds the record by hand, so a test can hold what the conveyor never makes, such as
work at Release with no acceptance. `Releasing` runs the flow of `tests/orchestrator/conftest.py`,
with scripted stages up to Verify, a candidate added at Make by hand, and the GitHub module's
station replying through the call's contract. Each is given, or reads, a footprint Release part
for a member whose app doesn't deploy, unless a test says otherwise, so Release asks no health read
before the write. Each work adds its own door's first entry, which
names its member: the shared flow holds none. A reply by hand is to the write's try named, the
first unless a test says otherwise; the station answers each try of the write and raises on any
other name.
"""

from dataclasses import dataclass, field, replace

import pytest

from sds.make.candidate import Candidate
from sds.members_and_directives.footprint import DoesntDeploy, ReleasePart
from sds.members_and_directives.people import Client, Member
from sds.modules.github import put_call
from sds.modules.github.files_changed_call import MODULE
from sds.modules.github.write_answers import Put, PutAnswer, Why
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.entries import (
    Accepted,
    AcceptedByCheck,
    Called,
    Entry,
    Happened,
    Made,
    Moved,
    Outcome,
    Replied,
    Requested,
    StageLine,
)
from sds.orchestrator.kind_of_work import APPROVED_BY, DOOR, Approval, Door
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_contract import given_to_a_stage
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES
from sds.orchestrator.work_name import work_name
from sds.release.stage import PUT, ReleaseStage
from tests.orchestrator.conftest import START
from tests.orchestrator.release_part.conftest import Reader, ReadingFlow
from tests.orchestrator.verify.conftest import try_number

WORK = "work-1"
# The work as SDS names it outside the record: its first entry is at `START`.
WORK_NAME = work_name(WORK, START)
MEMBER = "member-1"
OTHER_MEMBER = "member-2"
BASE = "1" * 40
COMMIT = "2" * 40
EARLIER_BASE = "3" * 40
EARLIER_COMMIT = "4" * 40
TIP = "5" * 40
# Distinctive, so a test can show it never reaches an error or the record.
MARKER = "zz-release-marker-k7"

THE_CLIENT = Client("client-1", "made-up identification")
THE_MEMBER = Member(MEMBER, THE_CLIENT)
DOESNT_DEPLOY = DoesntDeploy(THE_MEMBER)

CLIENT = Actor(ActorKind.PERSON_AT_THE_CLIENT, "the client")
INSTANCE = Actor(ActorKind.INSTANCE, "instance-1")
MODULE_ACTOR = Actor(ActorKind.MODULE, "module-1")

# The client's acceptance, SDS's check's, both, or neither.
BY_THE_CLIENT = (Accepted,)
BY_THE_CHECK = (AcceptedByCheck,)
BY_EACH = (Accepted, AcceptedByCheck)
BY_NEITHER = ()
BY = {Accepted: CLIENT, AcceptedByCheck: INSTANCE}
THE_DOORS_OWN = {Door.SOMEONE_ASKED: BY_THE_CLIENT, Door.SOMETHING_HAPPENED: BY_THE_CHECK}

ANSWERS = {
    "done": PutAnswer("made-up", Put.DONE, COMMIT),
    "already there": PutAnswer("made-up", Put.ALREADY_THERE, TIP),
    **{
        f"refused: {why.name}": PutAnswer("made-up", Put.REFUSED, why=why, reason=MARKER)
        for why in Why
    },
    "couldn't check": PutAnswer("made-up", Put.COULDNT_CHECK, reason=MARKER),
}


def candidate(commit=COMMIT, base=BASE, statement=()):
    return Candidate(commit=commit, base=base, statement=statement)


def put_reply(answer, candidate=COMMIT, verified=BASE, acted_on=None, by=MODULE_ACTOR):
    """The module's reply to the write: the answer's text, and what it acted on, which is the
    member for done and already there unless `acted_on` says otherwise."""
    if acted_on is None:
        acted_on = (MEMBER,) if answer.answer in put_call.HOLDS_A_COMMIT else ()
    data = put_call.reply(candidate, verified, answer)
    return Reply(by=by, data=data, acted_on=acted_on)


def first_entry(door, member=MEMBER):
    if door is Door.SOMEONE_ASKED:
        return Requested(
            work=WORK,
            stage=Stage.INTAKE,
            round=1,
            by=CLIENT,
            at=START,
            text="Show prices on the menu.",
            client="client-1",
            member=member,
        )
    return Happened(
        work=WORK,
        stage=Stage.INTAKE,
        round=1,
        by=MODULE_ACTOR,
        at=START,
        client="client-1",
        member=member,
        fact="made-up fact",
        kind="made-up change",
    )


def given_on(entries, part: ReleasePart | None = DOESNT_DEPLOY):
    """What Release's stage is given, on `entries`, with `part` passed in."""
    place = where_it_stands(WORK, entries)
    assert place is not None
    return replace(given_to_a_stage(place, entries), release_part=part)


def reading_flow():
    """The flow, with a footprint reader that gives a part for a member whose app doesn't
    deploy."""
    return ReadingFlow(Reader(lambda asked: (THE_MEMBER, DOESNT_DEPLOY)))


@dataclass
class AtRelease:
    """A work's record, by hand, as it stands at Release in `round`. Each round before it made
    a candidate that Verify failed. `made` is this round's candidate, or None when Make needed
    nothing. `replies` are added to Release's call, each in its own round and to its own try's
    call, in order."""

    door: Door = Door.SOMEONE_ASKED
    round: int = 1
    made: Candidate | None = field(default_factory=candidate)
    verified: Outcome | None = Outcome.DONE
    accepted: tuple[type[Entry], ...] | None = None
    first: Entry | None | bool = True
    door_said: bool = True
    replies: list[tuple[int, Reply, str | None, str]] = field(default_factory=list)
    part: ReleasePart | None = DOESNT_DEPLOY

    def reply(self, reply, round=None, stood_in_for=None, name=PUT):
        self.replies.append((round or self.round, reply, stood_in_for, name))
        return self

    def entries(self):
        kept: list[Entry] = [*self._first(), *self._before_make()]
        for round in range(1, self.round):
            kept += self._round(round, candidate(EARLIER_COMMIT, EARLIER_BASE), Outcome.FAILED)
        kept += self._round(self.round, self.made, self.verified)
        accepted = THE_DOORS_OWN[self.door] if self.accepted is None else self.accepted
        kept += [kind(**self._at(Stage.RELEASE, self.round, BY[kind])) for kind in accepted]
        kept.append(Moved(**self._at(Stage.RELEASE, self.round)))
        for round, reply, stood_in_for, name in self.replies:
            kept += self._call_and_reply(round, reply, stood_in_for, name)
        return tuple(kept)

    def given(self):
        return given_on(self.entries(), self.part)

    def run(self):
        return ReleaseStage().run(self.given())

    def raised(self, kind):
        """The error of `kind` Release's stage raised."""
        with pytest.raises(kind) as raised:
            self.run()
        assert type(raised.value) is kind
        return raised.value

    def _first(self):
        if self.first is True:
            return [first_entry(self.door)]
        return [] if self.first in (None, False) else [self.first]

    def _before_make(self):
        facts = (DOOR.said(self.door),) if self.door_said else ()
        return [
            Moved(**self._at(Stage.INTAKE, 1)),
            StageLine(**self._at(Stage.INTAKE, 1), outcome=Outcome.DONE, line="in", facts=facts),
            Moved(**self._at(Stage.DECIDE, 1)),
            StageLine(
                **self._at(Stage.DECIDE, 1),
                outcome=Outcome.DONE,
                line="approved",
                facts=(APPROVED_BY.said(Approval.THE_CLIENT),),
            ),
        ]

    def _round(self, round, made, verified):
        kept: list[Entry] = [Moved(**self._at(Stage.MAKE, round))]
        made_line = Outcome.NOTHING_NEEDED if made is None else Outcome.DONE
        kept.append(StageLine(**self._at(Stage.MAKE, round), outcome=made_line, line="made"))
        if made is not None:
            kept.append(Made(**self._at(Stage.MAKE, round, MODULE_ACTOR), candidate=made))
        kept.append(Moved(**self._at(Stage.VERIFY, round)))
        if verified is not None:
            line = StageLine(**self._at(Stage.VERIFY, round), outcome=verified, line="checked")
            kept.append(line)
        return kept

    def _call_and_reply(self, round, reply, stood_in_for, name):
        call = ModuleCall(name=name, ask="made-up", module=MODULE, may_act_on=(MEMBER,))
        return [
            Called(**self._at(Stage.RELEASE, round), call=call, stands_in_for=stood_in_for),
            Replied(
                **self._at(Stage.RELEASE, round, reply.by),
                call_name=name,
                reply=reply,
                stood_in_for=stood_in_for,
            ),
        ]

    @staticmethod
    def _at(stage, round, by=INSTANCE):
        return {"work": WORK, "stage": stage, "round": round, "by": by, "at": START}


@pytest.fixture
def at_release():
    """Work someone asked for, which the client accepted, at Release in round 1."""
    return AtRelease()


class Releasing:
    """The flow, for work someone asked for, with the GitHub module's station replying `answer` to
    each try of the write, for the ask's own candidate and verified commit, or the answer
    `answer_by_try` holds for the try, or no reply for None. `reading_flow` gives a flow whose
    footprint reader gives a part for a member whose app doesn't deploy.

    Work something happened to start isn't run here: its first entry makes Propose write the fact's
    version, which needs parts this flow doesn't hold. `AtRelease` builds it by hand.
    """

    def __init__(self, flow):
        self.flow = flow
        self.answer = ANSWERS["done"]
        self.answer_by_try = {}
        self.acted_on = None
        flow.record.add(first_entry(Door.SOMEONE_ASKED))
        flow.modules[MODULE] = flow.module
        flow.module.script = self.station
        flow.stages[Stage.RELEASE] = ReleaseStage()

    def station(self, placed):
        number = try_number(PUT, placed.call.name)
        answer = self.answer_by_try.get(number, self.answer)
        if answer is None:
            return None
        made, verified = put_call.asked(placed.call.ask)
        return put_reply(answer, made, verified, self.acted_on)

    def to_release(self, made=None):
        """Step until the work stands at Release, before its stage runs."""
        flow = self.flow
        flow.run_to(Stage.MAKE)
        flow.record.add(
            Made(
                work=flow.work,
                stage=Stage.MAKE,
                round=1,
                by=flow.module_actor,
                at=flow.now,
                candidate=made or candidate(),
            )
        )
        flow.run_to(Stage.RELEASE)
        return flow

    def to_the_reply(self):
        """Step until the write's reply is kept, and Release's stage hasn't run on it: each call
        before it, the write alone or the health read then the write, and its reply."""
        flow = self.to_release()
        while not any(replied.call_name == PUT for replied in self.replies()):
            assert flow.step().kind is StepKind.RAN
            assert flow.step().kind is StepKind.REPLIED
        return flow

    def through_the_tries(self):
        """Step through each try after the first, the stage's call and its reply, until `TRIES`
        tries have replies."""
        for _ in range(TRIES - 1):
            assert self.flow.step().kind is StepKind.RAN
            assert self.flow.step().kind is StepKind.REPLIED

    def raised(self, kind):
        """The error of `kind` Release's stage raised from the next step, which added nothing."""
        kept = list(self.flow.record.kept)
        with pytest.raises(StageRaisedError) as raised:
            self.flow.step()
        cause = raised.value.__cause__
        assert type(cause) is kind
        assert self.flow.record.kept == kept
        return cause

    def calls(self):
        return [entry for entry in self.flow.of(Called) if entry.stage is Stage.RELEASE]

    def replies(self):
        return [entry for entry in self.flow.of(Replied) if entry.stage is Stage.RELEASE]

    def given(self):
        return given_on(self.flow.record.entries(self.flow.work))


@pytest.fixture
def releasing():
    """Work someone asked for, on the conveyor."""
    return Releasing(reading_flow())
