"""Make's stage for a dependency update, up to the install's reply (D-125, D-163, D-164, D-165).

The work is a dependency update: the approved proposal version, at Propose in round
`PROPOSED_IN`, names its dependency. With no version, or a version that names none, it's Make for a
change, which isn't built, and the stage raises by name with no call. It's given the member's
footprint Make part, which the conveyor reads and passes in; with none, it raises by name.

The stage asks four calls in order, each given back until its reply is in this round:
- the GitHub module's read of the default branch's head, with no commit: the round's base (D-141);
- the toolchain module's read of the form of the dependency's spec in the member's manifest at that
  head;
- the landlord's start of a launch, through the secret store module, on the Make part's repository
  at that head, numbered by the Warden's retries at Make in this round plus one, since a retry
  starts a new launch (D-165);
- the landlord's run of npm's install command in that launch, as its step 1, keeping the spec's
  form (D-164).
The two reads act on nothing; the start and the run may act on the work's member. No call deletes.

Every reply is read strictly by its call's own reader, and only when the module itself gave it
(`asking`). A start's reply is read at the time its reply was recorded, so the same given gives the
same outcome; a launch expired since then answers gone at the run. Couldn't check is asked again
up to `this_round.TRIES` tries, then raises. A run still running is asked again on a later step,
under a name that counts its asks (`still_running`), and isn't a try.

The work is given out as stuck, on the reply that holds why, when the toolchain module finds no
manifest or refuses it, the landlord answers the launch ended or refuses it, the run is gone or
refused, or the install finished with an exit code other than 0 or timed out. Each line is fixed
words that say what SDS knows, never that the update can't be applied, and none holds a reply's
words, the dependency, the repository, or the install's output (rule 23). An install that finished
with exit code 0 raises `RestNotBuiltError`: what Make does after it isn't built.

After the Warden's retry, the calls are asked again from the step whose call the retry names
(`this_round.chain_after_retries`): one that names the head read or the spec form reads the head
again; one that names the start, the install, or any ask of it starts a new launch at the head
already read.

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
    Start,
    StartAnswer,
    StartAsk,
    check_whole,
    is_a_pinned_image,
)
from sds.identity_and_secrets.landlord_launch_run import Run, RunAnswer, RunAsk
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.make.asking import Answered, Ask, answered
from sds.make.errors import (
    NO_DEPENDENCY,
    NO_VERSION,
    NoMakePartError,
    NotAnUpdateError,
    RestNotBuiltError,
)
from sds.make.still_running import ask_names
from sds.members_and_directives.footprint import MakePart
from sds.modules.github import head_call
from sds.modules.github.answers import CouldntCheck, Read
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.toolchain import npm, spec_form_call
from sds.modules.toolchain.npm import SpecForm
from sds.modules.toolchain.spec_form_read import SpecFormAnswer, SpecFormRead
from sds.orchestrator.entries import Outcome, Replied
from sds.orchestrator.place import proposed_here
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES, chain_after_retries, retry_count
from sds.propose.dependency import Dependency
from sds.verify.stage import PROPOSED_IN

# Each call's name is what it asks.
HEAD: Final = head_call.ASKED
SPEC_FORM: Final = "the form of the dependency's spec in the member's manifest at the head"
START: Final = "the launch's start at the head"
INSTALL: Final = "the install of the dependency's new version in the launch"

START_WHAT: Final = "the launch's start"
INSTALL_WHAT: Final = "the install's run"

STUCK: Final = "so the work is stuck at Make"
NO_MANIFEST_LINE: Final = f"the toolchain module found no manifest at the head, {STUCK}"
MANIFEST_REFUSED_LINE: Final = f"the toolchain module refused the member's manifest, {STUCK}"
LAUNCH_GONE_LINE: Final = f"the launch was gone before the install finished, {STUCK}"
LANDLORD_REFUSED_LINE: Final = f"the landlord refused the launch, {STUCK}"
INSTALL_FAILED_LINE: Final = f"the install failed, {STUCK}"
INSTALL_TIMED_OUT_LINE: Final = f"the install timed out, {STUCK}"

FORM_STUCK: Final = {
    SpecFormRead.NO_MANIFEST: NO_MANIFEST_LINE,
    SpecFormRead.REFUSED: MANIFEST_REFUSED_LINE,
}
START_STUCK: Final = {Start.ENDED: LAUNCH_GONE_LINE, Start.REFUSED: LANDLORD_REFUSED_LINE}
RUN_STUCK: Final = {Run.GONE: LAUNCH_GONE_LINE, Run.REFUSED: LANDLORD_REFUSED_LINE}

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
        head_name, form_name, start_name, *install_names = chain_after_retries(given, _chain(given))
        head = answered(given, _head(head_name), _read_head)
        if isinstance(head, Returned):
            return head
        form = _formed(given, form_name, dependency, head.answer)
        if isinstance(form, Returned):
            return form
        launch = self._started(given, start_name, part, head.answer)
        if isinstance(launch, Returned):
            return launch
        run = RunAsk(
            launch=launch,
            step=1,
            command=npm.install_command(dependency, form),
            time_limit_s=self.install_time_limit_s,
        )
        return _after_the_install(given, _installed(given, install_names, run, part))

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
            line = START_STUCK[started.answer.answer]
            return Returned(Outcome.STUCK, line, stuck_on=started.name)
        return started.answer.launch


def _chain(given: Given) -> tuple[tuple[str, ...], ...]:
    """The calls' names before any retry, in two steps: the head read and the spec form, and the
    start and every ask of the install. The install has more asks named than this round's replies,
    so one of them has no reply."""
    replies = sum(1 for replied in given.replies() if replied.round == given.round)
    return ((HEAD, SPEC_FORM), (START, *ask_names(INSTALL, replies + 1)))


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
        return Returned(Outcome.STUCK, FORM_STUCK[found.answer.answer], stuck_on=found.name)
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
    given: Given, names: list[str], run: RunAsk, part: MakePart
) -> Returned | Answered[RunAnswer]:
    """The install's call while an ask has no reply, or the first answer that isn't still running.
    `names` holds one ask more than has a reply, so there always is one."""

    def read(replied: Replied) -> RunAnswer | None:
        return _read_run(replied, run)

    asks = (answered(given, _install(name, run, part), read) for name in names)
    return next(found for found in asks if not _still_running(found))


def _install(name: str, run: RunAsk, part: MakePart) -> Ask:
    return Ask(
        name=name,
        what=INSTALL_WHAT,
        module=SECRET_STORE,
        ask=launch_run_call.run_ask(run),
        may_act_on=(part.member.name,),
        line="the secret store module is asked to run the install in the launch",
        tries_used=_tries_used("secret store", INSTALL_WHAT),
    )


def _read_run(replied: Replied, run: RunAsk) -> RunAnswer | None:
    answer = launch_run_call.read_run_reply(replied.reply.data, run)
    return None if answer.answer is Run.COULDNT_CHECK else answer


def _still_running(found: Returned | Answered[RunAnswer]) -> bool:
    return isinstance(found, Answered) and found.answer.answer is Run.RUNNING


def _after_the_install(given: Given, ran: Returned | Answered[RunAnswer]) -> Returned:
    """A finished install with exit code 0 raises by name: what Make does after it isn't built."""
    if isinstance(ran, Returned):
        return ran
    answer = ran.answer
    if answer.answer is not Run.FINISHED:
        line = RUN_STUCK[answer.answer]
    elif answer.timed_out is True:
        line = INSTALL_TIMED_OUT_LINE
    elif answer.exit_code != 0:
        line = INSTALL_FAILED_LINE
    else:
        raise RestNotBuiltError(given.work)
    return Returned(Outcome.STUCK, line, stuck_on=ran.name)
