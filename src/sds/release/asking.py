"""How Release asks a module's call and reads its reply: the one asking pattern its calls share
(build quality 1).

`asked` gives back the call while its latest try in this round has no reply. Once a reply is in,
it's read only when the module itself gave it (rule 16), and strictly, by the caller's reader
(rule 30); what it acted on must be what its answer acts on (rule 25). The module's own couldn't
check is asked again under the next try's name, up to `this_round.TRIES` tries (rule 21). After the
last try, it raises `CouldntCheckError` with the call's own reason. A call may delete nothing.
"""

from collections.abc import Callable
from dataclasses import dataclass

from sds.orchestrator import this_round
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Outcome, Replied
from sds.orchestrator.stage_contract import Given, Returned
from sds.release.calls import ActedOnError, CouldntCheckError, NotByTheModuleError


@dataclass(frozen=True)
class Ask:
    """One of Release's calls: its name, whose reply it is for an error, its module, its ask, what
    it may act on, its line, and its reason when every try couldn't check."""

    name: str
    what: str
    module: str
    ask: str
    may_act_on: tuple[str, ...]
    line: str
    tries_used: str

    def called(self, name: str) -> Returned:
        call = ModuleCall(
            name=name, ask=self.ask, module=self.module, may_act_on=self.may_act_on, may_delete=()
        )
        return Returned(Outcome.CALL, self.line, call=call)


@dataclass(frozen=True)
class ReadReply[T]:
    """A reply, read: its answer, whether it's the module's own couldn't check, and what the
    answer acted on."""

    answer: T
    couldnt_check: bool
    acted_on: tuple[str, ...]


def asked[T](
    given: Given, ask: Ask, read: Callable[[object], ReadReply[T]]
) -> Returned | tuple[Replied, T]:
    """The call to give back while its latest try has no reply, or is the module's own couldn't
    check with a try left; otherwise the latest reply and its answer."""
    tried = this_round.tries(given, ask.name)
    replied = tried.replied
    if replied is None:
        return ask.called(ask.name)
    if not this_round.by_the_module(replied):
        raise NotByTheModuleError(given.work, of=ask.what)
    answer = read(replied.reply.data)
    if replied.reply.acted_on != answer.acted_on:
        raise ActedOnError(given.work, of=ask.what)
    if not answer.couldnt_check:
        return replied, answer.answer
    again = tried.asked_again(its_own_couldnt_check=True)
    if again is not None:
        return ask.called(again)
    raise CouldntCheckError(given.work, ask.tries_used, of=ask.what)
