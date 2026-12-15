"""Work that stands at Make for a dependency update, for Make's stage's tests: built entry by entry,
or run on the conveyor.

`AtMake` builds the record by hand: the work's first entry, the approved proposal version with its
dependency, the lines up to Make, each reply a test adds to Make's calls in its round, each after
its own call, and the `Made` the conveyor records from the round's write; `rebuilt_round_2` builds
it at Make in round 2, rebuilt because the default branch moved after round 1. `Making` runs the
flow of `tests/orchestrator/conftest.py`, with scripted stages up to Make, the approved version
added by hand, and one station for each module Make calls, replying through each call's contract
with what the test holds for the call's name.

Every call's name is written out here, so a test doesn't read a name from the code it checks. The
dependency's name, the repository's, the install's output, a reply's couldn't check reason, and a
path the round's write names each hold a marker, so a test can show none reaches a line, an error,
or the commit's message.
"""

from dataclasses import dataclass, field, replace
from datetime import timedelta

import pytest

from sds.identity_and_secrets import launch_call, launch_run_call
from sds.identity_and_secrets.landlord_launch import (
    Remove,
    RemoveAnswer,
    Start,
    StartAnswer,
    StartAsk,
)
from sds.identity_and_secrets.landlord_launch_read import Unwritable
from sds.identity_and_secrets.landlord_launch_run import (
    Close,
    CloseAnswer,
    Network,
    Run,
    RunAnswer,
    RunAsk,
)
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.landlord_replies import Refusal as LandlordRefusal
from sds.make.candidate import Candidate
from sds.make.stage import MakeStage
from sds.members_and_directives.footprint import MakePart
from sds.members_and_directives.people import Client, Member
from sds.modules.github import head_call, locked_version_call, round_write_call
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.github.branch_answers import Why
from sds.modules.github.branch_writer import round_branch
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.round_write import RoundAsk, RoundWrite, RoundWriteAnswer, WrittenBlob
from sds.modules.toolchain import npm, spec_form_call
from sds.modules.toolchain.npm import Refusal, SpecForm
from sds.modules.toolchain.spec_form_read import SpecFormAnswer, SpecFormRead
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.conveyor import StageRaisedError, StepKind
from sds.orchestrator.entries import (
    Accepted,
    Called,
    Entry,
    Made,
    Moved,
    Outcome,
    Proposed,
    Replied,
    Requested,
    Retried,
    StageLine,
)
from sds.orchestrator.kind_of_work import (
    APPROVED_BY,
    DOOR,
    WHY_RELEASE_FAILED,
    Approval,
    Door,
    WhyReleaseFailed,
)
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stage_contract import given_to_a_stage
from sds.orchestrator.stages import Stage
from sds.propose.dependency import Dependency
from sds.propose.proposal_version import ProposalVersion
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from tests.orchestrator.conftest import START
from tests.orchestrator.make_part.conftest import MakingFlow, Reader, gives

WORK = "work-1"
MEMBER = "member-1"
# Distinctive, so a test can show none reaches a line, an error, or the record's words.
MARKER = "zz-make-marker-w5"
REPOSITORY = f"{MARKER}-repository"
DEPENDENCY = Dependency(name=f"{MARKER}-dependency", old="1.2.3", new="1.4.0")
OUTPUT = f"npm wrote {MARKER} and more"
HEAD = "a" * 40
OTHER_HEAD = "b" * 40
LAUNCH = "launch-1"
OTHER_LAUNCH = "launch-2"
IMAGE = "registry.example/sds/launch@sha256:" + "0" * 64
CPU, MEMORY, LAUNCH_LIMIT, INSTALL_LIMIT = 1_000, 2_048, 1_800, 600
STAGE = MakeStage(
    image=IMAGE,
    cpu_millicores=CPU,
    memory_mib=MEMORY,
    launch_time_limit_s=LAUNCH_LIMIT,
    install_time_limit_s=INSTALL_LIMIT,
)

THE_CLIENT = Client("client-1", "made-up identification")
THE_MEMBER = Member(MEMBER, THE_CLIENT)
PART = MakePart(THE_MEMBER, REPOSITORY)

CLIENT = Actor(ActorKind.PERSON_AT_THE_CLIENT, "the client")
INSTANCE = Actor(ActorKind.INSTANCE, "instance-1")
MODULE_ACTOR = Actor(ActorKind.MODULE, "module-1")
MODEL = Actor(ActorKind.MODEL, "model-1")
WARDEN = Actor(ActorKind.WARDEN, "the Warden")

# Each call's name, written out.
HEAD_READ = "the default branch's head"
SPEC_FORM = "the form of the dependency's spec in the member's manifest at the head"
START_CALL = "the launch's start at the head"
INSTALL = "the install of the dependency's new version in the launch"
CLOSE = "the close of the launch's network"
WRITE = "the round's write from the launch"
LOCK = "the dependency's locked version at the head"
REMOVE = "the launch's removal"


def message(round=1):
    """The round's commit's message, written out: fixed words, the work, and the round."""
    return f"SDS's update for work-1, round {round}"


MESSAGE = message()
COMMIT = "e" * 40


def try_of(name, number):
    """Try `number` of the call named `name`: the first keeps the call's name."""
    return name if number == 1 else f"{name}, try {number}"


def asked_again(name, number):
    """Ask `number` of a run still running: the first keeps the call's name."""
    return name if number == 1 else f"{name}, ask {number}"


def after_retry(name, number):
    return f"{name}, after the Warden's retry {number}"


def head_reply(head=HEAD):
    return head_call.reply_no_commit(GitHubAnswer(head_call.ASKED, Read.THE_ANSWER, head))


HEAD_COULDNT = head_call.reply_no_commit(
    GitHubAnswer(head_call.ASKED, Read.COULDNT_CHECK, reason=MARKER)
)
FORM = SpecFormAnswer(SpecFormRead.FORM, form=SpecForm.CARET)
FORM_ANSWERS = {
    "form": FORM,
    "no manifest": SpecFormAnswer(SpecFormRead.NO_MANIFEST),
    "refused": SpecFormAnswer(SpecFormRead.REFUSED, refusal=Refusal.HAS_WORKSPACES),
    "couldn't check": SpecFormAnswer(SpecFormRead.COULDNT_CHECK),
}


def form_reply(answer=FORM, head=HEAD, name=DEPENDENCY.name):
    return spec_form_call.reply(name, head, answer)


def start_asked(number=1, head=HEAD, round=1):
    return StartAsk(
        work=WORK,
        round=round,
        number=number,
        image=IMAGE,
        repository=REPOSITORY,
        commit=head,
        cpu_millicores=CPU,
        memory_mib=MEMORY,
        time_limit_s=LAUNCH_LIMIT,
    )


STARTED = StartAnswer(
    Start.STARTED, launch=LAUNCH, expires_at=START + timedelta(seconds=LAUNCH_LIMIT)
)
START_ANSWERS = {
    "started": STARTED,
    "ended": StartAnswer(Start.ENDED),
    "refused": StartAnswer(Start.REFUSED, refusal=LandlordRefusal.NOT_ON_THE_LIST),
    "couldn't check": StartAnswer(Start.COULDNT_CHECK, reason=MARKER),
}


def start_reply(answer=STARTED, number=1, head=HEAD, round=1):
    return launch_call.start_reply(start_asked(number, head, round), answer)


def install_command(form=SpecForm.CARET):
    return npm.install_command(DEPENDENCY, form)


def run_asked(launch=LAUNCH, form=SpecForm.CARET):
    return RunAsk(launch=launch, step=1, command=install_command(form), time_limit_s=INSTALL_LIMIT)


def finished(exit_code: int | None = 0, output=OUTPUT):
    return RunAnswer(
        Run.FINISHED,
        exit_code=exit_code,
        timed_out=exit_code is None,
        output=output,
        output_cut=False,
        network=Network.OPEN,
    )


RUN_ANSWERS = {
    "installed": finished(0),
    "failed": finished(1),
    "timed out": finished(None),
    "running": RunAnswer(Run.RUNNING),
    "gone": RunAnswer(Run.GONE),
    "refused": RunAnswer(Run.REFUSED, refusal=LandlordRefusal.NOT_ON_THE_LIST),
    "couldn't check": RunAnswer(Run.COULDNT_CHECK, reason=MARKER),
}


def run_reply(answer, launch=LAUNCH):
    return launch_run_call.run_reply(run_asked(launch), answer)


CLOSE_ANSWERS = {
    "closed": CloseAnswer(Close.CLOSED),
    "gone": CloseAnswer(Close.GONE),
    "refused": CloseAnswer(Close.REFUSED, refusal=LandlordRefusal.NOT_ON_THE_LIST),
    "couldn't check": CloseAnswer(Close.COULDNT_CHECK, reason=MARKER),
}


def close_reply(answer=CLOSE_ANSWERS["closed"], launch=LAUNCH):
    return launch_run_call.close_reply(launch, answer)


def round_asked(launch=LAUNCH, base=HEAD, round=1):
    return RoundAsk(work=WORK, round=round, launch=launch, base=base, message=message(round))


# A path named with the marker, so a test can show no line holds a path the reply names.
MARKED_PATH = f"{MARKER}/app/menu.json"
FILES = (WrittenBlob(MARKED_PATH, "100644", "f" * 40),)
BRANCH = round_branch(WORK, 1)
WRITE_ANSWERS = {
    "written": RoundWriteAnswer(RoundWrite.WRITTEN, commit=COMMIT, branch=BRANCH, files=FILES),
    "already there": RoundWriteAnswer(
        RoundWrite.ALREADY_THERE, commit=COMMIT, branch=BRANCH, files=FILES
    ),
    "nothing to write": RoundWriteAnswer(RoundWrite.NOTHING_TO_WRITE),
    "unwritable": RoundWriteAnswer(
        RoundWrite.UNWRITABLE, unwritable=(Unwritable(MARKED_PATH, "a symlink"),)
    ),
    "running": RoundWriteAnswer(RoundWrite.RUNNING),
    "gone": RoundWriteAnswer(RoundWrite.GONE),
    "refused": RoundWriteAnswer(RoundWrite.REFUSED, why=LandlordRefusal.NOT_ON_THE_LIST),
    "refused by GitHub": RoundWriteAnswer(
        RoundWrite.REFUSED, why=Why.GITHUB, githubs_reason=f"GitHub said {MARKER}"
    ),
    "couldn't check": RoundWriteAnswer(RoundWrite.COULDNT_CHECK, reason=MARKER),
}


def write_reply(answer=WRITE_ANSWERS["written"], launch=LAUNCH, base=HEAD, round=1):
    return round_write_call.reply(round_asked(launch, base, round), answer)


REMOVE_ANSWERS = {
    "removed": RemoveAnswer(Remove.REMOVED, launch=LAUNCH),
    "already gone": RemoveAnswer(Remove.ALREADY_GONE, launch=LAUNCH),
    "refused": RemoveAnswer(Remove.REFUSED, refusal=LandlordRefusal.NOT_ON_THE_LIST),
    "couldn't check": RemoveAnswer(Remove.COULDNT_CHECK, reason=MARKER),
}


def remove_reply(answer=REMOVE_ANSWERS["removed"], launch=LAUNCH):
    return launch_call.remove_reply(launch, answer)


def locked(version):
    return GitHubAnswer(locked_version_call.ASKED_AT_BASE, Read.THE_ANSWER, version)


# The lock read's answers at the head. Each version that isn't exactly the approved one holds the
# marker in a way a loose compare would miss.
LOCK_ANSWERS: dict[str, GitHubAnswer[str]] = {
    "the approved version": locked(DEPENDENCY.new),
    "not there": GitHubAnswer(locked_version_call.ASKED_AT_BASE, Read.NOT_THERE),
    "another version": locked(DEPENDENCY.old),
    "a v prefix": locked(f"v{DEPENDENCY.new}"),
    "a build part": locked(f"{DEPENDENCY.new}+{MARKER}"),
    "couldn't check": GitHubAnswer(
        locked_version_call.ASKED_AT_BASE, Read.COULDNT_CHECK, reason=MARKER
    ),
}


def lock_ask(base=HEAD):
    return locked_version_call.ask(DEPENDENCY.name, base, base)


def lock_reply(answer=LOCK_ANSWERS["the approved version"], base=HEAD):
    """The reply to the lock read at `base` on both sides, each side with `answer`."""
    return locked_version_call.reply(DEPENDENCY.name, base, base, answer, answer)


CANDIDATE = Candidate(commit=COMMIT, base=HEAD)


def approved_version(dependency: Dependency | None = DEPENDENCY):
    return ProposalVersion(
        restatement="Update the dependency to its new version.",
        what_would_change="The manifest and the lock file.",
        may_touch=WhatItMayTouch(((ItemKind.FILE_PATH, "app/menu.py"),)),
        client=THE_CLIENT.name,
        member=MEMBER,
        what_the_client_sees="Nothing.",
        dependency=dependency,
    )


def proposed(version, work=WORK, at=START):
    return Proposed(
        work=work, stage=Stage.PROPOSE, round=1, by=MODEL, at=at, number=1, version=version
    )


def requested(member=MEMBER, work=WORK):
    return Requested(
        work=work,
        stage=Stage.INTAKE,
        round=1,
        by=CLIENT,
        at=START,
        text="Update the dependency.",
        client=THE_CLIENT.name,
        member=member,
    )


@dataclass
class AtMake:
    """A work's record, by hand, as it stands at Make in `round`. `version` is the approved one, or
    none for None; `part` is the Make part the stage is given. `head` is the default branch's head
    the round's replies read. `earlier` are the entries after Make's move in round 1 up to and
    including the move into Make in `round`: none in round 1. `added` are the replies and the
    Warden's retries, in the order a test adds them."""

    version: ProposalVersion | None = field(default_factory=approved_version)
    part: MakePart | None = PART
    added: list[Entry] = field(default_factory=list)
    round: int = 1
    head: str = HEAD
    earlier: tuple[Entry, ...] = ()

    def reply(
        self, name, data, by=MODULE_ACTOR, stood_in_for=None, at=START, ask="made-up", module=None
    ):
        """Make's call named `name`, asking `ask` of `module`, and its reply, `data`, by `by`,
        recorded at `at`. A test that reads no call's ask leaves it made up."""
        call = ModuleCall(name=name, ask=ask, module=module or "made-up", may_act_on=(MEMBER,))
        self.added += [
            Called(**_at(Stage.MAKE, round=self.round), call=call, stands_in_for=stood_in_for),
            Replied(
                **_at(Stage.MAKE, by, at, self.round),
                call_name=name,
                reply=Reply(by=by, data=data),
                stood_in_for=stood_in_for,
            ),
        ]
        return self

    def retry(self, name):
        """The Warden's retry naming `name`."""
        self.added.append(Retried(**_at(Stage.MAKE, WARDEN, round=self.round), call_name=name))
        return self

    def to_the_spec_form(self, head_name=HEAD_READ):
        return self.reply(head_name, head_reply(self.head))

    def to_the_start(self, head_name=HEAD_READ, form_name=SPEC_FORM):
        return self.to_the_spec_form(head_name).reply(form_name, form_reply(head=self.head))

    def to_the_install(self, names=(HEAD_READ, SPEC_FORM, START_CALL), number=1):
        head_name, form_name, start_name = names
        self.to_the_start(head_name, form_name)
        data = start_reply(number=number, head=self.head, round=self.round)
        return self.started(start_name, data, number)

    def started(self, name, data, number=1, by=MODULE_ACTOR, stood_in_for=None):
        """The start's call named `name`, with its own ask of launch `number`, and its reply."""
        ask = launch_call.start_ask(start_asked(number, self.head, self.round))
        return self.reply(name, data, by, stood_in_for, ask=ask, module=SECRET_STORE)

    def to_the_close(self, names=(HEAD_READ, SPEC_FORM, START_CALL, INSTALL)):
        *before, install = names
        return self.to_the_install(tuple(before)).reply(
            install, run_reply(RUN_ANSWERS["installed"])
        )

    def to_the_write(self):
        return self.to_the_close().reply(CLOSE, close_reply())

    def made(self, write=WRITE_ANSWERS["written"]):
        """The round's commit written, and the `Made` the conveyor records from it: `write`'s
        commit, on the head."""
        assert write.commit is not None
        self.to_the_write().reply(WRITE, self.write_reply(write))
        candidate = Candidate(commit=write.commit, base=self.head)
        made = Made(**_at(Stage.MAKE, MODULE_ACTOR, round=self.round), candidate=candidate)
        self.added.append(made)
        return self

    def write_reply(self, answer):
        return write_reply(answer, base=self.head, round=self.round)

    def nothing_to_write(self):
        """The round's write found nothing to write: the install changed nothing."""
        return self.to_the_write().reply(WRITE, self.write_reply(WRITE_ANSWERS["nothing to write"]))

    def lock(self, data, name=LOCK):
        """The lock read named `name`, with its own ask, and its reply, `data`."""
        return self.reply(name, data, ask=lock_ask(self.head), module=GITHUB)

    def already_there(self):
        """The install changed nothing, and the head's lock file holds the approved version."""
        return self.nothing_to_write().lock(lock_reply(base=self.head))

    def entries(self):
        kept: list[Entry] = [requested()]
        if self.version is not None:
            kept.append(proposed(self.version))
        kept += [
            Moved(**_at(Stage.INTAKE)),
            StageLine(
                **_at(Stage.INTAKE),
                outcome=Outcome.DONE,
                line="in",
                facts=(DOOR.said(Door.SOMEONE_ASKED),),
            ),
            Moved(**_at(Stage.DECIDE)),
            StageLine(
                **_at(Stage.DECIDE),
                outcome=Outcome.DONE,
                line="approved",
                facts=(APPROVED_BY.said(Approval.THE_CLIENT),),
            ),
            Moved(**_at(Stage.MAKE)),
        ]
        return (*kept, *self.earlier, *self.added)

    def given(self):
        entries = self.entries()
        place = where_it_stands(WORK, entries)
        assert place is not None
        return replace(given_to_a_stage(place, entries), make_part=self.part)

    def run(self, stage=STAGE):
        return stage.run(self.given())

    def call(self):
        """The call the stage gives back."""
        returned = self.run()
        assert returned.outcome is Outcome.CALL
        assert isinstance(returned.call, ModuleCall)
        return returned.call

    def raised(self, kind):
        """The error of `kind` the stage raised."""
        with pytest.raises(kind) as raised:
            self.run()
        assert type(raised.value) is kind
        return raised.value


def _at(stage, by=INSTANCE, at=START, round=1):
    return {"work": WORK, "stage": stage, "round": round, "by": by, "at": at}


MOVED = WHY_RELEASE_FAILED.said(WhyReleaseFailed.THE_DEFAULT_BRANCH_MOVED)


def rebuilt_round_2(head):
    """Work at Make in round 2, rebuilt because the default branch moved, with nothing asked yet in
    round 2, whose head read will read `head`. Round 1 is as the conveyor writes it: Make's calls
    and replies through the removal at `HEAD`, Make's done line with its `Made`, Verify's done
    line, the client's acceptance, and Release's failed line saying the default branch moved."""
    round_1 = AtMake().made()
    round_1.reply(REMOVE, remove_reply())
    earlier = (
        *round_1.added,
        StageLine(**_at(Stage.MAKE), outcome=Outcome.DONE, line="made"),
        Moved(**_at(Stage.VERIFY)),
        StageLine(**_at(Stage.VERIFY), outcome=Outcome.DONE, line="verified"),
        Accepted(**_at(Stage.RELEASE, CLIENT)),
        Moved(**_at(Stage.RELEASE)),
        StageLine(**_at(Stage.RELEASE), outcome=Outcome.FAILED, line="moved", facts=(MOVED,)),
        Moved(**_at(Stage.MAKE, round=2)),
    )
    return AtMake(round=2, head=head, earlier=earlier)


@pytest.fixture
def at_make():
    """Work someone asked for, approved, at Make in round 1, with nothing asked yet."""
    return AtMake()


class Making:
    """The flow, for work someone asked for to update a dependency, with a station for each module
    Make calls. Each station replies through its call's contract: `heads`, `forms`, `starts`,
    `runs`, `closes`, `writes`, and `removes` hold the answer for a call's name, a head of None
    being couldn't check, and a name not held gets the first answer of its kind above, so the chain
    runs to Make's done line. The close and the remove ask the same shape, so their station tells
    them apart by the call's name, as the GitHub station tells the lock read from the head read; the
    lock read's answer, in `locks`, is given on both sides of its reply."""

    def __init__(self, flow):
        self.flow = flow
        self.heads: dict[str, str | None] = {}
        self.forms: dict[str, SpecFormAnswer] = {}
        self.starts: dict[str, StartAnswer] = {}
        self.runs: dict[str, RunAnswer] = {}
        self.closes: dict[str, CloseAnswer] = {}
        self.writes: dict[str, RoundWriteAnswer] = {}
        self.removes: dict[str, RemoveAnswer] = {}
        self.locks: dict[str, GitHubAnswer[str]] = {}
        self.flow.stages[Stage.MAKE] = STAGE
        actor = self.flow.module_actor
        for module, script in (
            (GITHUB, self.github),
            (spec_form_call.MODULE, self.form),
            (SECRET_STORE, self.launch),
        ):
            station = type(self.flow.module)(actor)
            station.script = script
            self.flow.modules[module] = station

    def github(self, placed):
        if placed.call.name.startswith(WRITE):
            asked = round_write_call.asked(placed.call.ask)
            answer = self.writes.get(placed.call.name, WRITE_ANSWERS["written"])
            if answer.answer in (RoundWrite.WRITTEN, RoundWrite.ALREADY_THERE):
                answer = replace(answer, branch=round_branch(asked.work, asked.round))
            return Reply(self.flow.module_actor, round_write_call.reply(asked, answer))
        if placed.call.name.startswith(LOCK):
            name, base, commit = locked_version_call.asked(placed.call.ask)
            answer = self.locks.get(placed.call.name, LOCK_ANSWERS["the approved version"])
            data = locked_version_call.reply(name, base, commit, answer, answer)
            return Reply(self.flow.module_actor, data)
        return self.head(placed)

    def head(self, placed):
        assert head_call.asked_either(placed.call.ask) is None
        head = self.heads.get(placed.call.name, HEAD)
        return Reply(self.flow.module_actor, HEAD_COULDNT if head is None else head_reply(head))

    def form(self, placed):
        name, commit = spec_form_call.asked(placed.call.ask)
        answer = self.forms.get(placed.call.name, FORM)
        return Reply(self.flow.module_actor, spec_form_call.reply(name, commit, answer))

    def launch(self, placed):
        ask = placed.call.ask
        name = placed.call.name
        if name.startswith(CLOSE):
            launch = launch_run_call.close_asked(ask)
            answer = self.closes.get(name, CLOSE_ANSWERS["closed"])
            return Reply(self.flow.module_actor, launch_run_call.close_reply(launch, answer))
        if name.startswith(REMOVE):
            launch = launch_call.remove_asked(ask)
            answer = self.removes.get(name, REMOVE_ANSWERS["removed"])
            if answer.launch is not None:
                answer = replace(answer, launch=launch)
            return Reply(self.flow.module_actor, launch_call.remove_reply(launch, answer))
        if '"command"' in ask:
            asked = launch_run_call.run_asked(ask)
            answer = self.runs.get(placed.call.name, RUN_ANSWERS["installed"])
            return Reply(self.flow.module_actor, launch_run_call.run_reply(asked, answer))
        started = launch_call.start_asked(ask)
        answer = self.starts.get(placed.call.name, STARTED)
        if answer.answer is Start.STARTED:
            expires = self.flow.now + timedelta(seconds=LAUNCH_LIMIT)
            answer = replace(answer, expires_at=expires)
        return Reply(self.flow.module_actor, launch_call.start_reply(started, answer))

    def to_make(self):
        """Step until the work stands at Make, with the approved version kept."""
        flow = self.flow
        flow.run_to(Stage.MAKE)
        flow.record.add(proposed(approved_version(), work=flow.work, at=flow.now))
        return flow

    def asked_and_replied(self, times):
        """Step through `times` of Make's calls, each placed and then replied to."""
        for _ in range(times):
            assert self.flow.step().kind is StepKind.RAN
            assert self.flow.step().kind is StepKind.REPLIED

    def raised(self, kind):
        """The error of `kind` Make's stage raised from the next step, which added nothing."""
        kept = list(self.flow.record.kept)
        with pytest.raises(StageRaisedError) as raised:
            self.flow.step()
        cause = raised.value.__cause__
        assert type(cause) is kind
        assert self.flow.record.kept == kept
        return cause

    def calls(self):
        return [entry for entry in self.flow.of(Called) if entry.stage is Stage.MAKE]

    def replies(self):
        return [entry for entry in self.flow.of(Replied) if entry.stage is Stage.MAKE]


@pytest.fixture
def making():
    """Work someone asked for, on the conveyor."""
    return Making(MakingFlow(Reader(gives(THE_MEMBER, PART))))


class MakingAChange:
    """Work someone asked for, on the conveyor, whose approved version names no dependency, so it's
    Make for a change. The model station replies to each call with a cost of 1."""

    def __init__(self, making):
        self.flow = making.flow
        self.flow.model.script = lambda placed: Reply(self.flow.model_actor, "a reply", cost=1)

    def run_at_make(self, steps=40):
        """Step until the work leaves Make, or for `steps` steps. Gives back the flow."""
        flow = self.flow
        flow.run_to(Stage.MAKE)
        flow.record.add(proposed(approved_version(dependency=None), work=flow.work, at=flow.now))
        for _ in range(steps):
            flow.step()
            if flow.visits()[-1][0] is not Stage.MAKE:
                break
        return flow


@pytest.fixture
def making_a_change(making):
    """Make for a change, which isn't built (B1)."""
    return MakingAChange(making)
