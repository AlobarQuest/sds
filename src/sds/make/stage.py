"""Make's stage for a dependency update (D-125, D-141, D-163, D-164, D-165).

The work is a dependency update: the approved proposal version, at Propose in round
`PROPOSED_IN`, names its dependency. With no version, or a version that names none, it's Make for a
change, which isn't built, and the stage raises by name with no call. It's given the member's
footprint Make part, which the conveyor reads and passes in; with none, it raises by name.

The stage asks its calls in order (`names`), each given back until its reply is in this round:
- the GitHub module's read of the default branch's head, with no commit: the round's base (D-141);
- the toolchain module's read of the form of the dependency's spec in the member's manifest at that
  head;
- the landlord's start of a launch, through the secret store module, on the Make part's repository
  at that head, numbered by the Warden's retries at Make in this round plus one, since a retry
  starts a new launch (D-165);
- the landlord's run of npm's install command in that launch, as its step 1, keeping the spec's
  form (D-164);
- once the install finished with exit code 0, the landlord's close of the launch's network;
- the GitHub module's write of the round's commit from the launch, on the head read, with a message
  of fixed words, the work, and the round. Written, or already there, gives back `Outcome.MADE`,
  resting on the write's reply, and the conveyor records the candidate's `Made`;
- on the next run, with the round's candidate in the record, the landlord's removal of the launch,
  and then Make's done line, naming the candidate's commit and base and that the launch was removed
  or was already gone. A removal refused, or couldn't check in every try, gives the done line too,
  saying the launch was left for the landlord's time limit, which removes every launch (D-163), and
  says why, refused or couldn't check, for the conveyor's `LaunchLeft` entry: the work goes on to
  Verify, and the alarm raises it to the Warden (D-165).
The two reads act on nothing; every other call may act on the work's member, and the removal also
on the launch, which it names as what it deletes (rule 25): the work names it at Make
(`Given.launches`).

Every reply is read strictly by its call's own reader, and only when the module itself gave it
(`asking`). A start's reply is read at the time its reply was recorded, so the same given gives the
same outcome; a launch expired since then answers gone at the run. Couldn't check is asked again
up to `this_round.TRIES` tries, then raises. An install or a write still running is asked again on
a later step, under a name that counts its asks (`still_running`), and isn't a try.

Which answers give the work out as stuck, on the reply that holds why, and each line, are
`stuck`'s. A write with nothing to write raises `NothingChangedNotBuiltError`, since that case
isn't built.

After the Warden's retry, the calls are asked again from the step whose call the retry names
(`this_round.chain_after_retries`): one that names the head read or the spec form reads the head
again; one that names the start or any call in the launch starts a new launch at the head already
read.

The launch's image, CPU, memory, and time limits are the stage's own fields until they're settings,
each refused on construction where the landlord's contract refuses it.
"""

from dataclasses import dataclass
from typing import ClassVar, Final

from sds.identity_and_secrets import launch_call, launch_run_call
from sds.identity_and_secrets.landlord_launch import (
    LONGEST_TIME_LIMIT_S,
    MOST_CPU_MILLICORES,
    MOST_MEMORY_MIB,
    Remove,
    RemoveAnswer,
    Start,
    StartAnswer,
    StartAsk,
    check_whole,
    is_a_pinned_image,
)
from sds.identity_and_secrets.landlord_launch_run import (
    Close,
    CloseAnswer,
    Run,
    RunAnswer,
    RunAsk,
)
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.make import stuck
from sds.make.asking import Answered, Ask, answered
from sds.make.candidate import Candidate
from sds.make.errors import (
    NO_DEPENDENCY,
    NO_VERSION,
    CouldntCheckError,
    NoMakePartError,
    NotAnUpdateError,
    NothingChangedNotBuiltError,
)
from sds.make.names import CLOSE, HEAD, INSTALL, REMOVE, SPEC_FORM, START, WRITE, in_round
from sds.make.still_running import latest
from sds.members_and_directives.footprint import MakePart
from sds.modules.github import head_call, round_write_call
from sds.modules.github.answers import CouldntCheck, Read
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.round_write import HOLDS_FILES, RoundAsk, RoundWrite, RoundWriteAnswer
from sds.modules.toolchain import npm, spec_form_call
from sds.modules.toolchain.npm import SpecForm
from sds.modules.toolchain.spec_form_read import SpecFormAnswer, SpecFormRead
from sds.orchestrator.entries import Outcome, Replied, WhyLeft
from sds.orchestrator.place import proposed_here, round_candidate
from sds.orchestrator.stage_contract import Given, Making, Returned
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES, retry_count
from sds.propose.dependency import Dependency
from sds.verify.stage import PROPOSED_IN

START_WHAT: Final = "the launch's start"
INSTALL_WHAT: Final = "the install's run"
CLOSE_WHAT: Final = "the launch's network close"
REMOVE_WHAT: Final = "the launch's removal"

MESSAGE: Final = "SDS's update for {work}, round {round}"
DONE: Final = "Make made the candidate {commit}, on the base {base}, and the launch was {removed}"
REMOVED: Final = {Remove.REMOVED: "removed", Remove.ALREADY_GONE: "already gone"}
LEFT: Final = "left for the landlord's time limit"

NOT_PINNED: Final = "a launch's image is a name pinned by its digest, as name@sha256:<64 hex>"


def _tries_used(module: str, what: str) -> str:
    return f"the {module} module couldn't check {what} in any of its {TRIES} tries"


@dataclass(frozen=True, kw_only=True)
class MakeStage:
    stage: ClassVar[Stage] = Stage.MAKE

    image: str
    cpu_millicores: int
    memory_mib: int
    launch_time_limit_s: int
    install_time_limit_s: int

    def __post_init__(self) -> None:
        if not is_a_pinned_image(self.image):
            raise ValueError(NOT_PINNED)
        check_whole(self.cpu_millicores, "a launch's CPU millicores", MOST_CPU_MILLICORES)
        check_whole(self.memory_mib, "a launch's memory in MiB", MOST_MEMORY_MIB)
        check_whole(
            self.launch_time_limit_s, "a launch's time limit in seconds", LONGEST_TIME_LIMIT_S
        )
        check_whole(
            self.install_time_limit_s, "the install's time limit in seconds", LONGEST_TIME_LIMIT_S
        )

    def run(self, given: Given) -> Returned:
        dependency = _dependency(given)
        part = _the_part(given)
        names = in_round(given)
        head = answered(given, _head(names[HEAD][0]), _read_head)
        if isinstance(head, Returned):
            return head
        form = _formed(given, names[SPEC_FORM][0], dependency, head.answer)
        if isinstance(form, Returned):
            return form
        launch = self._started(given, names[START][0], part, head.answer)
        if isinstance(launch, Returned):
            return launch
        run = RunAsk(
            launch=launch,
            step=1,
            command=npm.install_command(dependency, form),
            time_limit_s=self.install_time_limit_s,
        )
        installed = _installed(given, names[INSTALL], run, part)
        if installed is not None:
            return installed
        closed = _closed(given, names[CLOSE][0], launch, part)
        if closed is not None:
            return closed
        asked = RoundAsk(
            work=given.work,
            round=given.round,
            launch=launch,
            base=head.answer,
            message=MESSAGE.format(work=given.work, round=given.round),
        )
        written = _written(given, names[WRITE], asked, part)
        if isinstance(written, Returned):
            return written
        made = round_candidate(given.entries, given.round)
        if made is None:
            return _made(written, head.answer)
        return _removed(given, names[REMOVE][0], launch, part, made)

    def _started(self, given: Given, name: str, part: MakePart, head: str) -> Returned | str:
        """The launch's name once it's started, or what to give back until then."""
        asked = StartAsk(
            work=given.work,
            round=given.round,
            number=retry_count(given) + 1,
            image=self.image,
            repository=part.repository,
            commit=head,
            cpu_millicores=self.cpu_millicores,
            memory_mib=self.memory_mib,
            time_limit_s=self.launch_time_limit_s,
        )
        ask = Ask(
            name=name,
            what=START_WHAT,
            module=SECRET_STORE,
            ask=launch_call.start_ask(asked),
            may_act_on=(part.member.name,),
            line="the secret store module is asked to start a launch at the head",
            tries_used=_tries_used("secret store", START_WHAT),
        )
        started = answered(given, ask, lambda replied: _read_start(replied, asked))
        if isinstance(started, Returned):
            return started
        if started.answer.launch is None:
            return _stuck(stuck.START_STUCK[started.answer.answer], started)
        return started.answer.launch


def _stuck(line: str, on: Answered[object]) -> Returned:
    """Stuck on the reply `on` was read from."""
    return Returned(Outcome.STUCK, line, stuck_on=on.name)


def _dependency(given: Given) -> Dependency:
    approved = proposed_here(given.entries, Stage.PROPOSE, PROPOSED_IN)
    if approved is None:
        raise NotAnUpdateError(given.work, NO_VERSION)
    if approved.version.dependency is None:
        raise NotAnUpdateError(given.work, NO_DEPENDENCY)
    return approved.version.dependency


def _the_part(given: Given) -> MakePart:
    part = given.make_part
    if part is None:
        raise NoMakePartError(given.work)
    return part


def _head(name: str) -> Ask:
    return Ask(
        name=name,
        what=head_call.WHAT,
        module=GITHUB,
        ask=head_call.ask_no_commit(),
        may_act_on=(),
        line="the GitHub module is asked for the default branch's head",
        tries_used=_tries_used("GitHub", head_call.WHAT),
    )


def _read_head(replied: Replied) -> str | None:
    try:
        read = head_call.read_reply_no_commit(replied.reply.data)
    except CouldntCheck:
        # Not swallowed: a reply that can't be read is couldn't check, asked again (rule 30).
        return None
    return read.value if read.answer is Read.THE_ANSWER else None


def _formed(given: Given, name: str, dependency: Dependency, head: str) -> Returned | SpecForm:
    """The spec's form at the head, or what to give back until then."""
    asked = spec_form_call.ask(dependency.name, head)
    ask = Ask(
        name=name,
        what=spec_form_call.WHAT,
        module=spec_form_call.MODULE,
        ask=asked,
        may_act_on=(),
        line="the toolchain module is asked for the form of the dependency's spec at the head",
        tries_used=_tries_used("toolchain", spec_form_call.WHAT),
    )
    found = answered(given, ask, lambda replied: _read_form(replied, asked))
    if isinstance(found, Returned):
        return found
    if found.answer.form is None:
        return _stuck(stuck.FORM_STUCK[found.answer.answer], found)
    return found.answer.form


def _read_form(replied: Replied, asked: str) -> SpecFormAnswer | None:
    try:
        answer = spec_form_call.read_reply(replied.reply.data, asked)
    except CouldntCheck:
        # Not swallowed: a reply that can't be read is couldn't check, asked again (rule 30).
        return None
    return None if answer.answer is SpecFormRead.COULDNT_CHECK else answer


def _read_start(replied: Replied, asked: StartAsk) -> StartAnswer | None:
    answer = launch_call.read_start_reply(replied.reply.data, asked, replied.at)
    return None if answer.answer is Start.COULDNT_CHECK else answer


def _installed(
    given: Given, names: tuple[str, ...], run: RunAsk, part: MakePart
) -> Returned | None:
    """What to give back until the install finished with exit code 0; then None."""

    def read(replied: Replied) -> RunAnswer | None:
        answer = launch_run_call.read_run_reply(replied.reply.data, run)
        return None if answer.answer is Run.COULDNT_CHECK else answer

    ask = launch_run_call.run_ask(run)
    asks = (
        _in_the_launch(name, INSTALL_WHAT, ask, part, "run the install in the launch")
        for name in names
    )
    ran = latest(given, asks, read, lambda answer: answer.answer is Run.RUNNING)
    if isinstance(ran, Returned):
        return ran
    line = stuck.run_line(ran.answer)
    return None if line is None else _stuck(line, ran)


def _in_the_launch(name: str, what: str, ask: str, part: MakePart, asked_to: str) -> Ask:
    """One of the secret store module's calls in the launch, which may act on the member."""
    return Ask(
        name=name,
        what=what,
        module=SECRET_STORE,
        ask=ask,
        may_act_on=(part.member.name,),
        line=f"the secret store module is asked to {asked_to}",
        tries_used=_tries_used("secret store", what),
    )


def _closed(given: Given, name: str, launch: str, part: MakePart) -> Returned | None:
    """What to give back until the launch's network is closed; then None."""

    def read(replied: Replied) -> CloseAnswer | None:
        answer = launch_run_call.read_close_reply(replied.reply.data, launch)
        return None if answer.answer is Close.COULDNT_CHECK else answer

    ask = launch_run_call.close_ask(launch)
    close = _in_the_launch(name, CLOSE_WHAT, ask, part, "close the launch's network")
    closed = answered(given, close, read)
    if isinstance(closed, Returned):
        return closed
    if closed.answer.answer is Close.CLOSED:
        return None
    return _stuck(stuck.CLOSE_STUCK[closed.answer.answer], closed)


def _written(
    given: Given, names: tuple[str, ...], asked: RoundAsk, part: MakePart
) -> Returned | Answered[RoundWriteAnswer]:
    """The round's write's answer once it holds the round's commit, or what to give back until
    then."""

    def read(replied: Replied) -> RoundWriteAnswer | None:
        try:
            answer = round_write_call.read_reply(replied.reply.data, asked)
        except CouldntCheck:
            # Not swallowed: a reply that can't be read is couldn't check, asked again (rule 30).
            return None
        return None if answer.answer is RoundWrite.COULDNT_CHECK else answer

    ask = round_write_call.ask(asked)
    asks = (
        Ask(
            name=name,
            what=round_write_call.WHAT,
            module=round_write_call.MODULE,
            ask=ask,
            may_act_on=(part.member.name,),
            line="the GitHub module is asked to write the round's commit from the launch",
            tries_used=_tries_used("GitHub", round_write_call.WHAT),
        )
        for name in names
    )
    written = latest(given, asks, read, lambda answer: answer.answer is RoundWrite.RUNNING)
    if isinstance(written, Returned) or written.answer.answer in HOLDS_FILES:
        return written
    if written.answer.answer is RoundWrite.NOTHING_TO_WRITE:
        raise NothingChangedNotBuiltError(given.work)
    return _stuck(stuck.WRITE_STUCK[written.answer.answer], written)


def _made(written: Answered[RoundWriteAnswer], head: str) -> Returned:
    candidate = Candidate(commit=written.answer.commit, base=head)
    return Returned(
        Outcome.MADE,
        f"the round's commit {candidate.commit} is written",
        made=Making(reply=written.name, candidate=candidate),
    )


def _removed(given: Given, name: str, launch: str, part: MakePart, made: Candidate) -> Returned:
    """The launch's removal, given back until its reply is in; then Make's done line. A removal
    refused, or couldn't check in every try, leaves the launch for the landlord's time limit, and
    the done line says so, with why (D-165)."""

    def read(replied: Replied) -> RemoveAnswer | None:
        answer = launch_call.read_remove_reply(replied.reply.data, launch)
        return None if answer.answer is Remove.COULDNT_CHECK else answer

    remove = Ask(
        name=name,
        what=REMOVE_WHAT,
        module=SECRET_STORE,
        ask=launch_call.remove_ask(launch),
        may_act_on=(part.member.name, launch),
        line="the secret store module is asked to remove the launch",
        tries_used=_tries_used("secret store", REMOVE_WHAT),
        may_delete=(launch,),
    )
    try:
        removed = answered(given, remove, read)
    except CouldntCheckError:
        # Not swallowed: a removal that couldn't check in any try leaves the launch, which the done
        # line says and the record's `LaunchLeft` holds, so the alarm raises it (D-165).
        return _done(made, LEFT, WhyLeft.COULDNT_CHECK)
    if isinstance(removed, Returned):
        return removed
    if removed.answer.answer is Remove.REFUSED:
        return _done(made, LEFT, WhyLeft.REFUSED)
    return _done(made, REMOVED[removed.answer.answer])


def _done(made: Candidate, said: str, left: WhyLeft | None = None) -> Returned:
    """Make's done line, with `said`, what became of the launch, and why it was left, if it was."""
    return Returned(
        Outcome.DONE, DONE.format(commit=made.commit, base=made.base, removed=said), left=left
    )
