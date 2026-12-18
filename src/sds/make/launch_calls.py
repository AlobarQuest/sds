"""The calls both kinds of Make ask, of a launch and of the round's commit, and how each reply is
read: the default branch's head, a launch's start, its network's close, the round's write from it,
and its removal (D-141, D-163, D-164, D-165). `stage` asks them for a dependency update, and
`change` for a change, each in its own order.

Each reply is read strictly by its call's own reader, and only when the module itself gave it
(`asking`). Which answers give the work out as stuck, and each line, are `stuck`'s. A removal
refused, or couldn't check in every try, leaves the launch for the landlord's time limit (D-165).
"""

from datetime import UTC
from typing import Final, Protocol

from sds.identity_and_secrets import launch_call, launch_run_call
from sds.identity_and_secrets.landlord_launch import (
    Remove,
    RemoveAnswer,
    Start,
    StartAnswer,
    StartAsk,
)
from sds.identity_and_secrets.landlord_launch_run import Close, CloseAnswer
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.make import stuck
from sds.make.asking import Answered, Ask, answered
from sds.make.candidate import Candidate
from sds.make.errors import CouldntCheckError
from sds.make.statement import migrations_statement
from sds.make.still_running import latest
from sds.members_and_directives.footprint import MakePart
from sds.modules.github import head_call, round_write_call
from sds.modules.github.answers import CouldntCheck, Read
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.round_write import HOLDS_FILES, RoundAsk, RoundWrite, RoundWriteAnswer
from sds.orchestrator.entries import Outcome, Replied, WhyLeft
from sds.orchestrator.stage_contract import Given, Making, Returned
from sds.orchestrator.this_round import TRIES

START_WHAT: Final = "the launch's start"
CLOSE_WHAT: Final = "the launch's network close"
REMOVE_WHAT: Final = "the launch's removal"
REMOVED: Final = {Remove.REMOVED: "removed", Remove.ALREADY_GONE: "already gone"}
LEFT: Final = "left for the landlord's time limit"
DONE: Final = "Make made the candidate {commit}, on the base {base}, and the launch was {removed}"

# The round's write's answers that aren't stuck once its reply is read.
WRITTEN_OR_NOTHING: Final = HOLDS_FILES | {RoundWrite.NOTHING_TO_WRITE}


class Launching(Protocol):
    """What a launch's start names of the stage's settings: its image and limits."""

    @property
    def image(self) -> str: ...
    @property
    def cpu_millicores(self) -> int: ...
    @property
    def memory_mib(self) -> int: ...
    @property
    def launch_time_limit_s(self) -> int: ...


def tries_used(module: str, what: str) -> str:
    return f"the {module} module couldn't check {what} in any of its {TRIES} tries"


def stuck_on(line: str, on: Answered[object]) -> Returned:
    """Stuck on the reply `on` was read from."""
    return Returned(Outcome.STUCK, line, stuck_on=on.name)


def head_ask(name: str) -> Ask:
    return Ask(
        name=name,
        what=head_call.WHAT,
        module=GITHUB,
        ask=head_call.ask_no_commit(),
        may_act_on=(),
        line="the GitHub module is asked for the default branch's head",
        tries_used=tries_used("GitHub", head_call.WHAT),
    )


def read_head(replied: Replied) -> str | None:
    try:
        read = head_call.read_reply_no_commit(replied.reply.data)
    except CouldntCheck:
        # Not swallowed: a reply that can't be read is couldn't check, asked again (rule 30).
        return None
    return read.value if read.answer is Read.THE_ANSWER else None


def read_start(replied: Replied, asked: StartAsk) -> StartAnswer | None:
    answer = launch_call.read_start_reply(replied.reply.data, asked, replied.at)
    return None if answer.answer is Start.COULDNT_CHECK else answer


def in_the_launch(name: str, what: str, ask: str, part: MakePart, asked_to: str) -> Ask:
    """One of the secret store module's calls in the launch, which may act on the member."""
    return Ask(
        name=name,
        what=what,
        module=SECRET_STORE,
        ask=ask,
        may_act_on=(part.member.name,),
        line=f"the secret store module is asked to {asked_to}",
        tries_used=tries_used("secret store", what),
    )


def closed(given: Given, name: str, launch: str, part: MakePart) -> Returned | None:
    """What to give back until the launch's network is closed; then None."""

    def read(replied: Replied) -> CloseAnswer | None:
        answer = launch_run_call.read_close_reply(replied.reply.data, launch)
        return None if answer.answer is Close.COULDNT_CHECK else answer

    ask = launch_run_call.close_ask(launch)
    close = in_the_launch(name, CLOSE_WHAT, ask, part, "close the launch's network")
    closed = answered(given, close, read)
    if isinstance(closed, Returned):
        return closed
    if closed.answer.answer is Close.CLOSED:
        return None
    return stuck_on(stuck.CLOSE_STUCK[closed.answer.answer], closed)


def written(
    given: Given, names: tuple[str, ...], asked: RoundAsk, part: MakePart
) -> Returned | Answered[RoundWriteAnswer]:
    """The round's write's answer once it holds the round's commit or has nothing to write, or what
    to give back until then."""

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
            tries_used=tries_used("GitHub", round_write_call.WHAT),
        )
        for name in names
    )
    written = latest(given, asks, read, lambda answer: answer.answer is RoundWrite.RUNNING)
    if isinstance(written, Returned) or written.answer.answer in WRITTEN_OR_NOTHING:
        return written
    return stuck_on(stuck.WRITE_STUCK[written.answer.answer], written)


def made(written: Answered[RoundWriteAnswer], head: str, part: MakePart) -> Returned:
    """`MADE`, with the round's commit on `head` and the statement its files give (`statement`)."""
    paths = (each.path for each in written.answer.files or ())
    statement = migrations_statement(part, paths)
    candidate = Candidate(commit=written.answer.commit, base=head, statement=statement)
    return Returned(
        Outcome.MADE,
        f"the round's commit {candidate.commit} is written",
        made=Making(reply=written.name, candidate=candidate),
    )


def removed(
    given: Given, name: str, launch: str, part: MakePart
) -> Returned | tuple[str, WhyLeft | None]:
    """The launch's removal, given back until its reply is in; then what became of the launch, and
    why it was left, if it was. A removal refused, or couldn't check in every try, leaves the launch
    for the landlord's time limit (D-165)."""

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
        tries_used=tries_used("secret store", REMOVE_WHAT),
        may_delete=(launch,),
    )
    try:
        removed = answered(given, remove, read)
    except CouldntCheckError:
        # Not swallowed: a removal that couldn't check in any try leaves the launch, which Make's
        # line says and the record's `LaunchLeft` holds, so the alarm raises it (D-165).
        return LEFT, WhyLeft.COULDNT_CHECK
    if isinstance(removed, Returned):
        return removed
    if removed.answer.answer is Remove.REFUSED:
        return LEFT, WhyLeft.REFUSED
    return REMOVED[removed.answer.answer], None


def launch_work(given: Given) -> str:
    """The work as a launch's start names it: its id and the time its first entry was added, in
    UTC. The Warden can delete a work's rows (rule 28), and a work can then arrive under the same
    id; the landlord never starts an ended launch again, and names a launch by the work, round, and
    number it's asked for, so the time keeps the new work's launches apart from the old one's. The
    same work gives the same each time, so asking again names the same launch (rule 21)."""
    return f"{given.work}@{given.entries[0].at.astimezone(UTC).isoformat()}"


def started(
    given: Given, name: str, part: MakePart, head: str, launching: Launching, number: int
) -> Returned | str:
    """The launch's name once it's started, or what to give back until then."""
    asked = StartAsk(
        work=launch_work(given),
        round=given.round,
        number=number,
        image=launching.image,
        repository=part.repository,
        commit=head,
        cpu_millicores=launching.cpu_millicores,
        memory_mib=launching.memory_mib,
        time_limit_s=launching.launch_time_limit_s,
    )
    ask = Ask(
        name=name,
        what=START_WHAT,
        module=SECRET_STORE,
        ask=launch_call.start_ask(asked),
        may_act_on=(part.member.name,),
        line="the secret store module is asked to start a launch at the head",
        tries_used=tries_used("secret store", START_WHAT),
    )
    started = answered(given, ask, lambda replied: read_start(replied, asked))
    if isinstance(started, Returned):
        return started
    if started.answer.launch is None:
        return stuck_on(stuck.START_STUCK[started.answer.answer], started)
    return started.answer.launch
