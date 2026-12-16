"""How Make asks a module's call and reads its reply.

`answered` gives back the call while its latest try in this round has no reply. Once a reply is in,
it's read only when the module itself gave it (rule 16), and strictly, by the call's own reader
(rule 30). A reply the reader can't read, and the module's own couldn't check, are both couldn't
check: asked again under the next try's name, up to `this_round.TRIES` tries (rule 21), and after
the last, `CouldntCheckError`, with the call's own reason. A call deletes only what it names.
"""

from collections.abc import Callable
from dataclasses import dataclass

from sds.make.errors import CouldntCheckError, NotByTheModuleError
from sds.orchestrator import this_round
from sds.orchestrator.calls import EntryKey, ModuleCall
from sds.orchestrator.entries import Outcome, Replied
from sds.orchestrator.stage_contract import Given, Returned


@dataclass(frozen=True)
class Ask:
    """One of Make's calls: its name, whose reply it is for an error, its module, its ask, what it
    may act on, its line, its reason when every try couldn't check, what it may delete, and the
    replies it passes on."""

    name: str
    what: str
    module: str
    ask: str
    may_act_on: tuple[str, ...]
    line: str
    tries_used: str
    may_delete: tuple[str, ...] = ()
    passes: tuple[EntryKey, ...] = ()

    def called(self, name: str) -> Returned:
        call = ModuleCall(
            name=name,
            ask=self.ask,
            module=self.module,
            may_act_on=self.may_act_on,
            may_delete=self.may_delete,
            passes=self.passes,
        )
        return Returned(Outcome.CALL, self.line, call=call)


@dataclass(frozen=True)
class Answered[T]:
    """A call's answer, and the name of the reply it was read from, which stuck work names."""

    answer: T
    name: str


def answered[T](
    given: Given, ask: Ask, read: Callable[[Replied], T | None]
) -> Returned | Answered[T]:
    """The call to give back while its latest try has no reply, or is couldn't check with a try
    left; otherwise the latest reply's answer. `read` gives None for couldn't check."""
    tried = this_round.tries(given, ask.name)
    replied = tried.replied
    if replied is None:
        return ask.called(ask.name)
    if not this_round.by_the_module(replied):
        raise NotByTheModuleError(given.work, ask.what)
    answer = read(replied)
    if answer is not None:
        return Answered(answer, replied.call_name)
    again = tried.asked_again(its_own_couldnt_check=True)
    if again is not None:
        return ask.called(again)
    raise CouldntCheckError(given.work, ask.tries_used, ask.what)
