"""Make's stage (D-125, D-141, D-163, D-164, D-165).

The approved proposal version is the one at Propose in round `PROPOSED_IN`; with none, the stage
raises by name with no call. It's given the member's footprint Make part, which the conveyor reads
and passes in; with none, it raises by name. A version that names no dependency is a change, which
`change` makes; one that names its dependency is a dependency update, below. The calls both ask of
a launch, and how each reply is read, are `launch_calls`'s.

For a dependency update, the stage asks its calls in order (`names`), each given back until its
reply is in this round:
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

A restart of a member's app (house rule 4) and a backup of its databases (house rule 5) make
nothing: the stage's line says nothing was needed, with no call and no candidate, and the work goes
on to Verify.

A write with nothing to write means the install changed nothing. Then the GitHub module's lock read
asks for the dependency's locked version at the head, on both of its sides. Exactly the approved
version, compared as text, as Verify compares: the launch is removed as above, and Make gives back
"nothing was needed", with the head and what became of the launch, and the fact that the dependency
was already at the approved version, on which the work ends with no alert about the ending (D-165);
a launch left is raised by the alarm, as after a `Made`. Not there, or any other version: the work
is stuck at Make on the lock read's reply.

The three reads act on nothing; every other call may act on the work's member, and the removal also
on the launch, which it names as what it deletes (rule 25): the work names it at Make
(`Given.launches`).

Every reply is read strictly by its call's own reader, and only when the module itself gave it
(`asking`). A start's reply is read at the time its reply was recorded, so the same given gives the
same outcome; a launch expired since then answers gone at the run. Couldn't check is asked again
up to `this_round.TRIES` tries, then raises. An install or a write still running is asked again on
a later step, under a name that counts its asks (`still_running`), and isn't a try. Each of those
later asks waits a pause first, which bounds how many one step has unless it's set to zero
(`step_ask_pause`).

Which answers give the work out as stuck, on the reply that holds why, and each line, are
`stuck`'s.

After the Warden's retry, the calls are asked again from the step whose call the retry names
(`this_round.chain_after_retries`): one that names the head read or the spec form reads the head
again; one that names the start or any call in the launch starts a new launch at the head already
read.

The launch's CPU, memory, and time limit, and the install's time limit, which is also each time
limit of a command a model runs for a change, are the instance's settings (`launch_settings`): the
stage refuses on construction a value its setting doesn't allow, and an install's time limit not
below the launch's, naming the setting. The launch's image isn't a setting yet: it's something an
instance runs, pinned to a reviewed version, so it'll be declared in SDS's code with the toolchain
(rules 14, 32, 33). Until then it's the stage's own field, refused on construction unless it's
pinned by its digest. The budget is the conveyor's (rule 37), which Make for a change holds a new
launch to.
"""

from dataclasses import dataclass
from typing import ClassVar, Final

from sds.identity_and_secrets import launch_run_call
from sds.identity_and_secrets.landlord_launch import is_a_pinned_image
from sds.identity_and_secrets.landlord_launch_run import Run, RunAnswer, RunAsk
from sds.identity_and_secrets.rotation_steps import the_rotation
from sds.make import change, stuck
from sds.make import launch_calls as calls
from sds.make.asking import Answered, Ask, answered
from sds.make.errors import NoMakePartError, NoVersionError
from sds.make.launch_settings import (
    INSTALL_TIME_LIMIT,
    LAUNCH_CPU,
    LAUNCH_MEMORY,
    LAUNCH_TIME_LIMIT,
    check_install_below_launch,
    check_launch_setting,
)
from sds.make.names import CLOSE, HEAD, INSTALL, LOCK, REMOVE, SPEC_FORM, START, WRITE, in_round
from sds.make.rotation import make_a_rotation
from sds.make.still_running import latest
from sds.members_and_directives.footprint import MakePart
from sds.modules.github import locked_version_call
from sds.modules.github.answers import CouldntCheck, GitHubAnswer, Read
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.round_write import RoundAsk, RoundWrite
from sds.modules.toolchain import npm, spec_form_call
from sds.modules.toolchain.npm import SpecForm
from sds.modules.toolchain.spec_form_read import SpecFormAnswer, SpecFormRead
from sds.orchestrator.budget import Budget
from sds.orchestrator.entries import Outcome, Replied
from sds.orchestrator.kind_of_work import WHY_MAKE_ENDS_THE_WORK, WhyMakeEndsTheWork
from sds.orchestrator.place import backup_of, proposed_here, restart_of, round_candidate
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import retry_count
from sds.propose.dependency import Dependency
from sds.verify.stage import PROPOSED_IN

INSTALL_WHAT: Final = "the install's run"

MESSAGE: Final = "SDS's update for {work}, round {round}"
ALREADY_THERE: Final = (
    "the install changed nothing, since the dependency was already at the approved version at the "
    "base {base}, and the launch was {removed}"
)

RESTART_MAKES_NOTHING: Final = (
    "a restart changes nothing in the member's code or settings, so nothing was made"
)
BACKUP_MAKES_NOTHING: Final = (
    "a backup changes nothing in the member's code, settings, or data, so nothing was made"
)

NOT_PINNED: Final = "a launch's image is a name pinned by its digest, as name@sha256:<64 hex>"


@dataclass(frozen=True, kw_only=True)
class MakeStage:
    stage: ClassVar[Stage] = Stage.MAKE

    image: str
    cpu_millicores: int
    memory_mib: int
    launch_time_limit_s: int
    install_time_limit_s: int
    budget: Budget

    def __post_init__(self) -> None:
        if not is_a_pinned_image(self.image):
            raise ValueError(NOT_PINNED)
        check_launch_setting(LAUNCH_CPU, self.cpu_millicores)
        check_launch_setting(LAUNCH_MEMORY, self.memory_mib)
        check_launch_setting(LAUNCH_TIME_LIMIT, self.launch_time_limit_s)
        check_launch_setting(INSTALL_TIME_LIMIT, self.install_time_limit_s)
        check_install_below_launch(self.install_time_limit_s, self.launch_time_limit_s)

    def run(self, given: Given) -> Returned:
        rotation = the_rotation(given)
        if rotation is not None:
            return make_a_rotation(given, rotation)
        if restart_of(given.work, given.entries) is not None:
            return Returned(Outcome.NOTHING_NEEDED, RESTART_MAKES_NOTHING)
        if backup_of(given.work, given.entries) is not None:
            return Returned(Outcome.NOTHING_NEEDED, BACKUP_MAKES_NOTHING)
        approved = proposed_here(given.entries, Stage.PROPOSE, PROPOSED_IN)
        if approved is None:
            raise NoVersionError(given.work)
        part = _the_part(given)
        dependency = approved.version.dependency
        if dependency is None:
            return change.run(given, approved, part, self)
        return self._update(given, dependency, part)

    def _update(self, given: Given, dependency: Dependency, part: MakePart) -> Returned:
        names = in_round(given)
        head = answered(given, calls.head_ask(names[HEAD][0]), calls.read_head)
        if isinstance(head, Returned):
            return head
        form = _formed(given, names[SPEC_FORM][0], dependency, head.answer)
        if isinstance(form, Returned):
            return form
        launch = calls.started(
            given, names[START][0], part, head.answer, self, retry_count(given) + 1
        )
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
        closed = calls.closed(given, names[CLOSE][0], launch, part)
        if closed is not None:
            return closed
        asked = RoundAsk(
            work=given.work_name(),
            round=given.round,
            launch=launch,
            base=head.answer,
            message=MESSAGE.format(work=given.work, round=given.round),
        )
        written = calls.written(given, names[WRITE], asked, part)
        if isinstance(written, Returned):
            return written
        if written.answer.answer is RoundWrite.NOTHING_TO_WRITE:
            return _nothing_changed(given, names, dependency, head.answer, launch, part)
        made = round_candidate(given.entries, given.round)
        if made is None:
            return calls.made(written, head.answer, part)
        removed = calls.removed(given, names[REMOVE][0], launch, part)
        if isinstance(removed, Returned):
            return removed
        said, left = removed
        return Returned(
            Outcome.DONE,
            calls.DONE.format(commit=made.commit, base=made.base, removed=said),
            left=left,
        )


def _the_part(given: Given) -> MakePart:
    part = given.make_part
    if part is None:
        raise NoMakePartError(given.work)
    return part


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
        tries_used=calls.tries_used("toolchain", spec_form_call.WHAT),
    )
    found = answered(given, ask, lambda replied: _read_form(replied, asked))
    if isinstance(found, Returned):
        return found
    if found.answer.form is None:
        return calls.stuck_on(stuck.FORM_STUCK[found.answer.answer], found)
    return found.answer.form


def _read_form(replied: Replied, asked: str) -> SpecFormAnswer | None:
    try:
        answer = spec_form_call.read_reply(replied.reply.data, asked)
    except CouldntCheck:
        # Not swallowed: a reply that can't be read is couldn't check, asked again (rule 30).
        return None
    return None if answer.answer is SpecFormRead.COULDNT_CHECK else answer


def _installed(
    given: Given, names: tuple[str, ...], run: RunAsk, part: MakePart
) -> Returned | None:
    """What to give back until the install finished with exit code 0; then None."""

    def read(replied: Replied) -> RunAnswer | None:
        answer = launch_run_call.read_run_reply(replied.reply.data, run)
        return None if answer.answer is Run.COULDNT_CHECK else answer

    ask = launch_run_call.run_ask(run)
    asks = (
        calls.in_the_launch(name, INSTALL_WHAT, ask, part, "run the install in the launch")
        for name in names
    )
    ran = latest(given, asks, read, lambda answer: answer.answer is Run.RUNNING)
    if isinstance(ran, Returned):
        return ran
    line = stuck.run_line(ran.answer)
    return None if line is None else calls.stuck_on(line, ran)


def _nothing_changed(
    given: Given,
    names: dict[str, tuple[str, ...]],
    dependency: Dependency,
    head: str,
    launch: str,
    part: MakePart,
) -> Returned:
    """After a write with nothing to write: the lock read at the head, then, when it holds exactly
    the approved version, the launch's removal and Make's "nothing was needed" line with why;
    otherwise, stuck on the lock read's reply."""
    locked = _locked(given, names[LOCK][0], dependency, head)
    if isinstance(locked, Returned):
        return locked
    if locked.answer != dependency.new:
        return calls.stuck_on(stuck.LOCK_STUCK_LINE, locked)
    removed = calls.removed(given, names[REMOVE][0], launch, part)
    if isinstance(removed, Returned):
        return removed
    said, left = removed
    why = WHY_MAKE_ENDS_THE_WORK.said(WhyMakeEndsTheWork.ALREADY_AT_THE_APPROVED_VERSION)
    line = ALREADY_THERE.format(base=head, removed=said)
    return Returned(Outcome.NOTHING_NEEDED, line, facts=(why,), left=left)


def _locked(
    given: Given, name: str, dependency: Dependency, head: str
) -> Returned | Answered[str | None]:
    """The dependency's locked version at the head, None when it's not there, or what to give back
    until its reply is in."""

    def read(replied: Replied) -> GitHubAnswer[str] | None:
        # Both sides are asked at the head, so the base's side is the read; the other repeats it.
        at_head = locked_version_call.read_reply(replied.reply.data, dependency.name, head, head)[0]
        return None if at_head.answer is Read.COULDNT_CHECK else at_head

    ask = Ask(
        name=name,
        what=locked_version_call.WHAT,
        module=GITHUB,
        ask=locked_version_call.ask(dependency.name, head, head),
        may_act_on=(),
        line="the GitHub module is asked for the dependency's locked version at the head",
        tries_used=calls.tries_used("GitHub", locked_version_call.WHAT),
    )
    found = answered(given, ask, read)
    if isinstance(found, Returned):
        return found
    return Answered(found.answer.value, found.name)
