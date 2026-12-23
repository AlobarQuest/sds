"""What Watch and report's calls share: one call asked until this round holds its reply, and the
errors a reply to one of them raises. `answered` also gives the name of the reply it read, which
stuck work names.

A call is given back while its latest try has no reply. A reply is read only when the module itself
gave it (rule 16), and strictly (rule 30). It must have acted on and deleted exactly what its answer
did (rule 25). The module's own couldn't check is asked again with the same ask, up to
`this_round.TRIES` tries (rule 21). After the last try, `CouldntCheckError` is raised with the
call's own reason, or, for an ask that holds a `stuck_line`, the work is given out as stuck on that
try's reply, so the Warden may retry it. Each error names the work and whose reply it is, never the
reply's text (rule 23).
"""

from collections.abc import Callable
from dataclasses import dataclass

from sds.orchestrator import this_round
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Outcome
from sds.orchestrator.says_why import WorkSaysWhyError
from sds.orchestrator.stage_contract import Given, Returned


@dataclass(frozen=True)
class Ask:
    """One call: its name, whose reply it is for an error, its module, its ask, what it may act on
    and delete, its line, its reason when every try couldn't check, and,
    where the work is then stuck, the line that says so."""

    name: str
    what: str
    module: str
    ask: str
    may_act_on: tuple[str, ...]
    may_delete: tuple[str, ...]
    line: str
    tries_used: str
    stuck_line: str | None = None

    def called(self, name: str) -> Returned:
        call = ModuleCall(
            name=name,
            ask=self.ask,
            module=self.module,
            may_act_on=self.may_act_on,
            may_delete=self.may_delete,
        )
        return Returned(Outcome.CALL, self.line, call=call)


@dataclass(frozen=True)
class ReadReply[T]:
    """A reply, read: its answer, whether it's the module's own couldn't check, and what the answer
    acted on and deleted."""

    answer: T
    couldnt_check: bool
    acted_on: tuple[str, ...] = ()
    deleted: tuple[str, ...] = ()


@dataclass(frozen=True)
class Answered[T]:
    """A call's answer, and the name of the reply it was read from: the latest try's."""

    answer: T
    name: str


def asked[T](given: Given, ask: Ask, read: Callable[[object], ReadReply[T]]) -> Returned | T:
    """The call to give back while its latest try has no reply, or is the module's own couldn't
    check with a try left; otherwise the latest reply's answer."""
    found = answered(given, ask, read)
    return found if isinstance(found, Returned) else found.answer


def answered[T](
    given: Given, ask: Ask, read: Callable[[object], ReadReply[T]]
) -> Returned | Answered[T]:
    """As `asked`, with the name of the reply the answer was read from, for a stage that names it,
    as stuck work does."""
    tried = this_round.tries(given, ask.name)
    replied = tried.replied
    if replied is None:
        return ask.called(ask.name)
    if not this_round.by_the_module(replied):
        raise NotByTheModuleError(given.work, ask.what)
    answer = read(replied.reply.data)
    if (replied.reply.acted_on, replied.reply.deleted) != (answer.acted_on, answer.deleted):
        raise ActedOnError(given.work, ask.what)
    if not answer.couldnt_check:
        return Answered(answer.answer, replied.call_name)
    again = tried.asked_again(its_own_couldnt_check=True)
    if again is not None:
        return ask.called(again)
    if ask.stuck_line is not None:
        return Returned(Outcome.STUCK, ask.stuck_line, stuck_on=replied.call_name)
    raise CouldntCheckError(given.work, ask.tries_used, ask.what)


class NotByTheModuleError(WorkSaysWhyError):
    """A person, or anyone but the module itself, replied to Watch and report's call (rule 16)."""

    def __init__(self, work: str, of: str) -> None:
        super().__init__(
            work,
            f"{of}'s reply isn't by its module itself, and SDS doesn't take a person's word for "
            "what it says",
        )


class CouldntCheckError(WorkSaysWhyError):
    """A reply to Watch and report's call can't be read, or is about something it didn't ask, or
    the module couldn't check the call in any of its tries. `case` is fixed words: the read's own
    reason, or the tries used."""

    def __init__(self, work: str, case: str, of: str) -> None:
        super().__init__(work, f"Watch and report couldn't check {of}'s reply, because {case}")


class ActedOnError(WorkSaysWhyError):
    """A reply to Watch and report's call acted on or deleted something other than what its answer
    did (rule 25)."""

    def __init__(self, work: str, of: str) -> None:
        super().__init__(
            work, f"{of}'s reply acted on or deleted something other than what its answer did"
        )


class NoReleasePartError(WorkSaysWhyError):
    """Release deployed the work's app, and Watch and report was given no footprint Release part
    that keeps the address of the running-commit read: the conveyor reads it, and the stage never
    does."""

    def __init__(self, work: str) -> None:
        super().__init__(
            work, "Watch and report was given no footprint Release part for an app that deploys"
        )


class NothingMergedError(WorkSaysWhyError):
    """Release's done line after a deploy is in this round, and the record holds no commit this
    round made, so there's no merged commit to read for."""

    def __init__(self, work: str) -> None:
        super().__init__(work, "Release deployed, and this round made no commit")
