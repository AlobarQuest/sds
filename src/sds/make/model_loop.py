"""Make for a change's model loop: the station a model call at Make reaches (D-163, D-164, D-166,
D-169, D-170; rules 13, 21, 22, 30, 34, 37).

The wiring builds it as `ModelLoop(actor, model, launch, record, *, clock, sleep)`: the model's
actor, which names the model; the model station's adapter
(`sds.modules.model_station.contract.TalksToAModel`); the secret store station, which asks the
landlord to write files into a launch and to run a command in it, and gives back only the answer;
the record, where each send's cost is added; the clock its entries are stamped with; and how to wait
between asks of a step still running.

One call is one attempt (`attempt`): the ask names the launch, which Make started at the round's
base and closed the network of, the approved version's content, and the commands the member picks.
The loop sends the model the conversation and reads each reply as one action (`model_actions`,
rule 30), until the model says it's done or the attempt ends:
- a malformed reply, or the model station's couldn't check, ends it;
- a write is refused, with nothing asked of the landlord, when it names a path that isn't one the
  version may touch; otherwise the landlord writes it, as the next step of the launch (D-169);
- a run is refused, with nothing asked of the landlord, unless the model station's check passes it
  for the commands this work allows (rule 34); otherwise the landlord runs it, as the next step,
  in the launch whose network is closed (D-164), and its exit code and the end of its output, at
  most `MOST_OUTPUT_TO_THE_MODEL` characters, go back to the model, or `SECRET_IN_OUTPUT` in its
  place when the whole output holds a secret's shape (rule 13);
- a landlord's answer that isn't written, finished with the network closed, or a path refused ends
  it;
- before each send, the cost the conveyor said is left is compared with what this attempt spent,
  and none left ends it; so does the last of `MOST_TURNS` turns (rule 37). Each send is told the
  cost left, the most the model station lets it cost, so no send passes the budget's cost. Each
  send's cost is added to the record as a `ModelSent` as soon as it answers, numbered after the
  call's sends already there, so an attempt that raises, or runs again after a restart, still has
  its spend counted.

The model is told only the version's content, Propose's tasks, which the record's screen kept free
of a secret's shape, fixed words, the paths it named, and the launch's output; it never sees a
secret (rule 13). What it says only acts in the launch: the round's commit
is written by the GitHub module, once Make reads that the attempt ended done (rule 22). The reply
is `attempt.ended_reply`, with this run's cost. The same call again gives the same reply, while the
instance runs; after a restart, the attempt runs again in the same launch, whose steps the landlord
answers once each, so a write or run already done answers couldn't check, and the attempt ends
without harm (rule 21).
"""

from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Final, Protocol

import structlog

from sds.checks.result import Answer
from sds.checks.secret_shapes import kinds_in
from sds.identity_and_secrets.landlord_launch_run import Network, Run, RunAnswer
from sds.identity_and_secrets.landlord_launch_write import Write, WriteAnswer
from sds.make.attempt import AttemptAsk, Ended, attempt_asked, ended_reply
from sds.make.model_actions import Done, RunCommand, WriteFiles, action_from
from sds.modules.github.branch_writer import Change
from sds.modules.model_station import allowed_commands
from sds.modules.model_station.contract import (
    Conversation,
    Said,
    Speaker,
    TalksToAModel,
    Turn,
)
from sds.modules.toolchain.npm_commands import allowed_commands as npm_commands
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, ModelCall, Reply
from sds.orchestrator.entries import Entry, ModelSent
from sds.orchestrator.stages import Stage

LOG = structlog.get_logger(__name__)

MOST_TURNS: Final = 60
MOST_OUTPUT_TO_THE_MODEL: Final = 20_000
POLL_S: Final = 5.0

SYSTEM: Final = """You make one change to a member's code, in a launch: a copy of the code at the \
commit the change starts from, with no network and no secrets. Each of your replies is exactly one \
JSON object and nothing else, one of:
{"action": "write", "files": [{"path": "<path>", "content": "<the whole file>", "mode": "100644"}]}
  writes whole files; a mode is 100644, or 100755 for a file that runs; \
{"path": "<path>", "removed": true} removes one. Only the paths you're given may be written.
{"action": "run", "command": ["<argument>", ...]}
  runs one of the commands you're given, and tells you its exit code and its output.
{"action": "done"}
  ends your work; the files you wrote become the change. Checks run on it after you.
Any other reply ends your work with no change."""
TASKS_LINE: Final = "The steps it was broken into when it was proposed: "
BRIEF: Final = (
    """The change, as the client approved it: {restatement}
What would change: {what_would_change}
"""
    + TASKS_LINE
    + """{tasks}
The files you may write: {paths}
The commands you may run: {commands}"""
)
WRITTEN: Final = "Written: {paths}."
OFF_THE_LIST: Final = "Nothing was written: {path} isn't a file this change may touch."
PATH_REFUSED: Final = "Nothing was written: the launch refused {path}."
NOT_ALLOWED: Final = "That command wasn't run: it isn't one this work allows."
FINISHED: Final = "The command ended with exit code {code}. {cut}Its output:\n{output}"
TIMED_OUT: Final = "The command ran past its time limit and was stopped. {cut}Its output:\n{output}"
CUT: Final = "Its output is cut to its end. "
SECRET_IN_OUTPUT: Final = "Its output isn't shown: it holds what looks like a secret."


class LaunchActs(Protocol):
    """What the loop needs of the secret store station."""

    def write_files(self, *, launch: str, step: int, files: tuple[Change, ...]) -> WriteAnswer: ...

    def run_in_launch(
        self, *, launch: str, step: int, command: tuple[str, ...], time_limit_s: int
    ) -> RunAnswer: ...


class KeepsSends(Protocol):
    """The part of the record the loop uses: the work's entries, for the sends already counted, and
    the one path that adds an entry, for a send."""

    def entries(self, work: str) -> Sequence[Entry]: ...

    def add(self, entry: Entry) -> None: ...


class ModelLoop:
    def __init__(
        self,
        actor: Actor,
        model: TalksToAModel,
        launch: LaunchActs,
        record: KeepsSends,
        *,
        clock: Callable[[], datetime],
        sleep: Callable[[float], None],
    ) -> None:
        if type(actor) is not Actor or actor.kind is not ActorKind.MODEL:
            raise ValueError("the model loop replies as a model")
        self._actor = actor
        self._model = model
        self._launch = launch
        self._record = record
        self._clock = clock
        self._sleep = sleep
        self._replies: dict[tuple[str, int, str], Reply] = {}

    def call(self, asking: Asked, /) -> Reply:
        """Run the attempt the call asks, once, and reply with how it ended and what it cost."""
        call = asking.call
        if not isinstance(call, ModelCall) or asking.stage is not Stage.MAKE:
            raise ValueError("the model loop takes only a model call at Make")
        if type(asking.cost_limit) is not int:
            raise ValueError("a model call at Make is told the cost left")
        key = (asking.work, asking.round, call.name)
        if key not in self._replies:
            attempt = _Attempt(
                self._model,
                self._launch,
                self._sleep,
                attempt_asked(call.ask),
                lambda cost: self._keep_the_send(asking, cost),
            )
            ended = attempt.run(asking.cost_limit)
            LOG.info(
                "a model's attempt at Make ended",
                work=asking.work,
                round=asking.round,
                ended=ended.value,
                cost=attempt.spent,
            )
            self._replies[key] = Reply(self._actor, ended_reply(ended), cost=attempt.spent)
        return self._replies[key]

    def _keep_the_send(self, asking: Asked, cost: int) -> None:
        name = asking.call.name
        sent = sum(
            type(entry) is ModelSent and (entry.round, entry.call_name) == (asking.round, name)
            for entry in self._record.entries(asking.work)
        )
        self._record.add(
            ModelSent(
                work=asking.work,
                stage=Stage.MAKE,
                round=asking.round,
                by=self._actor,
                at=self._clock(),
                call_name=name,
                number=sent + 1,
                cost=cost,
            )
        )


class _Attempt:
    def __init__(
        self,
        model: TalksToAModel,
        launch: LaunchActs,
        sleep: Callable[[float], None],
        asked: AttemptAsk,
        keep: Callable[[int], None],
    ) -> None:
        self._model = model
        self._launch = launch
        self._sleep = sleep
        self._asked = asked
        self._keep = keep
        self._allowed = npm_commands(asked.commands)
        self._step = 0
        self.spent = 0

    def run(self, cost_left: int) -> Ended:
        conversation = Conversation(SYSTEM, (Turn(Speaker.SDS, self._brief()),))
        for _ in range(MOST_TURNS):
            if self.spent >= cost_left:
                return Ended.NO_COST_LEFT
            said = self._model.send(conversation, most_cost=cost_left - self.spent)
            self.spent += said.cost
            self._keep(said.cost)
            if said.answer is Said.COULDNT_CHECK:
                return Ended.MODEL_COULDNT_CHECK
            action = action_from(said.text)
            if action is None:
                return Ended.MALFORMED
            if isinstance(action, Done):
                return Ended.DONE
            told = self._write(action) if isinstance(action, WriteFiles) else self._run(action)
            if told is None:
                return Ended.LAUNCH_ENDED
            turns = (Turn(Speaker.MODEL, said.text), Turn(Speaker.SDS, told))
            conversation = conversation.then(*turns)
        return Ended.NO_TURNS_LEFT

    def _brief(self) -> str:
        asked = self._asked
        commands = [" ".join(entry.lead) for entry in self._allowed.entries]
        return BRIEF.format(
            restatement=asked.restatement,
            what_would_change=asked.what_would_change,
            tasks="; ".join(asked.tasks) or "none",
            paths=", ".join(asked.may_touch) or "none",
            commands=", ".join(commands) or "none",
        )

    def _next_step(self) -> int:
        self._step += 1
        return self._step

    def _write(self, action: WriteFiles) -> str | None:
        """What to tell the model of the write, or None when the attempt ends."""
        off = next((path for path in action.paths() if path not in self._asked.may_touch), None)
        if off is not None:
            return OFF_THE_LIST.format(path=off)
        step = self._next_step()
        answer = self._until_done(
            lambda: self._launch.write_files(
                launch=self._asked.launch, step=step, files=action.files
            ),
            lambda answer: answer.answer is Write.RUNNING,
        )
        if answer.answer is Write.WRITTEN:
            return WRITTEN.format(paths=", ".join(action.paths()))
        if answer.answer is Write.PATH_REFUSED:
            return PATH_REFUSED.format(path=answer.path)
        return None

    def _run(self, action: RunCommand) -> str | None:
        """What to tell the model of the run, or None when the attempt ends."""
        checked = allowed_commands.check(self._allowed, action.command)
        if checked.result.answer is not Answer.PASSED or checked.command is None:
            return NOT_ALLOWED
        command, step = checked.command, self._next_step()
        answer = self._until_done(
            lambda: self._launch.run_in_launch(
                launch=self._asked.launch,
                step=step,
                command=command,
                time_limit_s=self._asked.time_limit_s,
            ),
            lambda answer: answer.answer is Run.RUNNING,
        )
        if answer.answer is not Run.FINISHED or answer.network is not Network.CLOSED:
            return None
        output = answer.output or ""
        cut = CUT if answer.output_cut or len(output) > MOST_OUTPUT_TO_THE_MODEL else ""
        output = SECRET_IN_OUTPUT if kinds_in(output) else output[-MOST_OUTPUT_TO_THE_MODEL:]
        if answer.timed_out:
            return TIMED_OUT.format(cut=cut, output=output)
        return FINISHED.format(code=answer.exit_code, cut=cut, output=output)

    def _until_done[A](self, ask: Callable[[], A], running: Callable[[A], bool]) -> A:
        """The landlord's answer to a step, asked again while it's running, for at most the
        command's time limit and one more wait."""
        waits = int(self._asked.time_limit_s // POLL_S) + 1
        answer = ask()
        for _ in range(waits):
            if not running(answer):
                return answer
            self._sleep(POLL_S)
            answer = ask()
        return answer
