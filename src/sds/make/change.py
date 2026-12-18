"""Make for a change: the approved proposal version names no dependency, so a model makes it
(D-163, D-164, D-169, D-170; rules 13, 22, 25, 34, 37).

In each round, Make asks the GitHub module for the default branch's head, the round's base. Then it
asks attempts, in order, each in a launch of its own (`attempt`):
- the landlord's start of a launch, through the secret store module, on the Make part's repository
  at the head, numbered so no two launches of the work's round share a number;
- the landlord's close of the launch's network, before any command runs in it (D-164);
- the model call: one whole run of the model loop in the launch (`model_loop`), asked with the
  version's restatement, what would change, Propose's tasks for it from the record, the file paths
  it may touch, the commands the member's footprint picks, and each command's time limit, the
  install's time limit setting. Its reply is passed to this module's read of how the attempt ended,
  since a stage never reads a model's words;
- when the attempt ended done, the GitHub module's write of the round's commit from the launch, on
  the head, with a message of fixed words, the work, and the round. Written gives back
  `Outcome.MADE`, resting on the write's reply; on the next run, the launch's removal, and then
  Make's done line, as for a dependency update;
- otherwise, or when the write had nothing to write, the launch's removal, and the next attempt.

Rule 37's budget is the conveyor's, counted from the record, where each send's start and cost are
kept (`sends`): before an attempt starts its launch, `Budget.refuses_a_model_call` compares the
work's model calls and cost with the budget, and past either Make's line is failed, naming why,
with no launch started; the conveyor then stops the work after Make and it's raised to the Warden
(D-150). The conveyor asks the budget again before it places each model call. Each model call is
told the cost left, which the loop holds each send to. So Make asks attempts until one is made, or
the budget stops the work. A launch left after an attempt that made nothing is said by the done
line, if one comes; otherwise the landlord's time limit removes it.

Each answer that gives the work out as stuck is a dependency update's (`launch_calls`, `stuck`).
After the Warden's retry, every call is asked again under a name that counts the retries, from the
head read, so the attempts start again at the first.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import count
from typing import Final, Protocol

from sds.instance.run_settings import MODEL_ATTEMPTS
from sds.make import launch_calls as calls
from sds.make.asking import Ask, answered
from sds.make.attempt import MODULE, READ_ASK, AttemptAsk, Ended, read_ended
from sds.make.launch_calls import Launching
from sds.make.names import CLOSE, HEAD, REMOVE, START, WRITE
from sds.make.still_running import ask_names
from sds.members_and_directives.footprint import MakePart
from sds.modules.github.round_write import HOLDS_FILES, RoundAsk
from sds.orchestrator.budget import Budget
from sds.orchestrator.calls import ModelCall
from sds.orchestrator.entries import BrokenDown, Called, Entry, Outcome, Proposed, Replied, WhyLeft
from sds.orchestrator.place import round_candidate, where_it_stands
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.this_round import after_retries, retry_count
from sds.propose.proposal_version import ProposalVersion
from sds.propose.what_it_may_touch import ItemKind

MODEL: Final = "the model's attempt in the launch"
READ: Final = "how the model's attempt ended"
MESSAGE: Final = "SDS's change for {work}, round {round}"
MODEL_LINE: Final = "the model is asked to make the change in the launch"
NO_BUDGET_LINE: Final = "no further launch is started for a model's attempt: {why}"
READ_LINE: Final = "Make's model loop is asked how the model's attempt ended"
# No two launches of a round share a number: each of the Warden's retries numbers its attempts
# after every attempt the budget allows before it, and one more: before Make held a launch to the
# budget, the attempt after the budget's last started a launch.
NUMBERS_A_RETRY: Final = MODEL_ATTEMPTS.highest + 1


class Changing(Launching, Protocol):
    """What Make for a change needs of the stage's settings: a launch's, the install's time limit,
    which is each command's, and the budget."""

    @property
    def install_time_limit_s(self) -> int: ...

    @property
    def budget(self) -> Budget: ...


@dataclass(frozen=True)
class _MadeNothing:
    """An attempt whose launch is removed, or left, with no candidate."""

    left: WhyLeft | None


def run(given: Given, approved: Proposed, part: MakePart, stage: Changing) -> Returned:
    head = answered(given, calls.head_ask(after_retries(given, HEAD)), calls.read_head)
    if isinstance(head, Returned):
        return head
    tasks = _tasks_of(given.entries, approved)
    left: WhyLeft | None = None
    for number in count(1):
        attempt = _Attempt(given, approved.version, tasks, part, stage, head.answer, number)
        ended = attempt.run(left)
        if isinstance(ended, Returned):
            return ended
        left = left or ended.left
    raise AssertionError("attempts are counted without end")


def _tasks_of(entries: Sequence[Entry], approved: Proposed) -> tuple[str, ...]:
    """Propose's tasks for the approved version, from the record; none when it holds no breakdown,
    as for a version the Warden wrote, or one kept before tasks were."""
    return next(
        (
            entry.tasks
            for entry in entries
            if type(entry) is BrokenDown
            and (entry.round, entry.number) == (approved.round, approved.number)
        ),
        (),
    )


class _Attempt:
    def __init__(
        self,
        given: Given,
        version: ProposalVersion,
        tasks: tuple[str, ...],
        part: MakePart,
        stage: Changing,
        head: str,
        number: int,
    ) -> None:
        self.given = given
        self.version = version
        self.tasks = tasks
        self.part = part
        self.stage = stage
        self.head = head
        self.number = number

    def name(self, call: str) -> str:
        named = call if self.number == 1 else f"{call}, attempt {self.number}"
        return after_retries(self.given, named)

    def run(self, left: WhyLeft | None) -> Returned | _MadeNothing:
        given, part = self.given, self.part
        refused = self._refused()
        if refused is not None:
            return Returned(Outcome.FAILED, NO_BUDGET_LINE.format(why=refused))
        launch_number = retry_count(given) * NUMBERS_A_RETRY + self.number
        launch = calls.started(given, self.name(START), part, self.head, self.stage, launch_number)
        if isinstance(launch, Returned):
            return launch
        closed = calls.closed(given, self.name(CLOSE), launch, part)
        if closed is not None:
            return closed
        done = self._ended_done(launch)
        if isinstance(done, Returned):
            return done
        if done:
            made = self._made(launch, left)
            if made is not None:
                return made
        removed = calls.removed(given, self.name(REMOVE), launch, part)
        if isinstance(removed, Returned):
            return removed
        return _MadeNothing(removed[1])

    def _refused(self) -> str | None:
        """Why the budget refuses this attempt, before its launch is asked for; None once it's
        asked, or when the budget allows it."""
        given = self.given
        start = self.name(START)
        if any(
            type(entry) is Called and (entry.round, entry.name) == (given.round, start)
            for entry in given.entries
        ):
            return None
        place = where_it_stands(given.work, given.entries)
        assert place is not None
        return self.stage.budget.refuses_a_model_call(place)

    def _ended_done(self, launch: str) -> Returned | bool:
        """Whether the model's attempt ended done, or what to give back until that's read."""
        version = self.version
        asked = AttemptAsk(
            launch=launch,
            restatement=version.restatement,
            what_would_change=version.what_would_change,
            tasks=self.tasks,
            may_touch=tuple(
                path for kind, path in version.may_touch.items if kind is ItemKind.FILE_PATH
            ),
            commands=self.part.commands,
            time_limit_s=self.stage.install_time_limit_s,
        )
        replied = _reply(self.given, self.name(MODEL))
        if replied is None:
            call = ModelCall(name=self.name(MODEL), ask=asked.text())
            return Returned(Outcome.CALL, MODEL_LINE, call=call)
        read = Ask(
            name=self.name(READ),
            what=READ,
            module=MODULE,
            ask=READ_ASK,
            may_act_on=(),
            line=READ_LINE,
            tries_used=calls.tries_used("model loop", READ),
            passes=(replied.key,),
        )
        ended = answered(self.given, read, lambda reply: read_ended(reply.reply.data))
        if isinstance(ended, Returned):
            return ended
        return ended.answer is Ended.DONE

    def _made(self, launch: str, left: WhyLeft | None) -> Returned | None:
        """After an attempt that ended done: the round's write, its candidate, the launch's
        removal, and Make's done line; or None when the write had nothing to write."""
        given = self.given
        asked = RoundAsk(
            work=given.work_name(),
            round=given.round,
            launch=launch,
            base=self.head,
            message=MESSAGE.format(work=given.work, round=given.round),
        )
        replies = sum(1 for replied in given.replies() if replied.round == given.round)
        names = tuple(self.name(name) for name in ask_names(WRITE, replies + 1))
        written = calls.written(given, names, asked, self.part)
        if isinstance(written, Returned):
            return written
        if written.answer.answer not in HOLDS_FILES:
            return None
        made = round_candidate(given.entries, given.round)
        if made is None:
            return calls.made(written, self.head, self.part)
        removed = calls.removed(given, self.name(REMOVE), launch, self.part)
        if isinstance(removed, Returned):
            return removed
        said, why = removed
        line = calls.DONE.format(commit=made.commit, base=made.base, removed=said)
        return Returned(Outcome.DONE, line, left=why or left)


def _reply(given: Given, name: str) -> Replied | None:
    """The reply in this round to the stage's call named `name`, or None."""
    return next(
        (each for each in given.replies() if (each.round, each.name) == (given.round, name)),
        None,
    )
