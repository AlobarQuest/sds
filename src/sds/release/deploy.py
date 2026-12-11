"""Release after the merge, for a member's app that deploys: read the head, deploy, then read the
commit the app runs.

Every call uses one commit, the candidate's, the one Verify checked (rule 27), never the commit the
write's reply names, which can be a later one. The stage gives back one call a run, in this order,
each call asked until its reply is in this round:

1. The head read, to the GitHub module. A head that's the candidate's commit goes on to the deploy.
   Any other head gives the work out as stuck, naming the head read's reply, which holds the moved
   head, and no deploy is asked (D-147). It isn't a failed round: going round again would let a
   rebuild say live a change that never ran.
2. The deploy ask, to the secret store module, whose landlord caller makes it (rule 18). Started
   goes on to the read. Refused gives the work out as stuck, naming the deploy's reply, which holds
   the landlord's refusal (D-143).
3. The running-commit read, to the running-commit module, at the address the footprint keeps. The
   candidate's commit gives the done line. Another commit gives a new read under the next read's
   name, with tries of its own, so the work stays at Release, and past Release's time limit it's
   an alert (D-142, D-144).

Each reply is read only when the module itself gave it (rule 16), and strictly: one about another
commit, app, host, or path is couldn't check, raised by name (rule 30). The deploy's started acted
on the work's member alone; every other answer, and each read, acted on nothing (rule 25). Nothing
may be deleted. The module's own couldn't check, which the deploy and the running-commit read give
with their call module's fixed reason, is asked again with the same ask, up to `this_round.TRIES`
tries (rule 21). That's safe for the deploy too: its ask names one app and the candidate's commit,
so asking again deploys the same commit (D-140, D-143). After the last try, it raises
`CouldntCheckError` with the call's own reason.

Every name takes the Warden's retries' suffix as the write's does (`calls.after_retries`), so a
retry asks each call afresh, and no name repeats in a round. The write is asked first again too: it
answers already there for a merge that landed, and the head is read again before any deploy, so an
older work never deploys over a newer one (D-140). Nothing given back holds a reply's text, the
landlord's or GitHub's words, or the app's address, outside the read's own ask (rule 23).
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from sds.identity_and_secrets import deploy_call
from sds.identity_and_secrets.landlord_deploy import Deploy
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.members_and_directives.footprint import Deploys
from sds.modules.github import head_call
from sds.modules.github.answers import CouldntCheck, Read
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.running_commit import call as running_commit
from sds.modules.running_commit.answers import Report
from sds.orchestrator import this_round
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Outcome, Replied
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.this_round import TRIES
from sds.release.calls import (
    ActedOnError,
    CouldntCheckError,
    NotByTheModuleError,
    after_retries,
)

# Each call's name is what it asks.
HEAD: Final = head_call.ASKED
DEPLOY: Final = "the deploy of the member's app at the candidate's commit"
READ: Final = "the commit the member's app reports it runs"

DEPLOY_WHAT: Final = "the deploy"
READ_WHAT: Final = "the running-commit read"

HEAD_MOVED_LINE: Final = (
    "the default branch's head isn't the candidate's commit, so the work is stuck at Release "
    "and no deploy was asked"
)
REFUSED_LINE: Final = "the landlord refused the deploy, so the work is stuck at Release"
RUNNING: Final = "is on the default branch, and the app reports it running"
HEAD_TRIES_USED: Final = (
    f"the GitHub module couldn't check the head read in any of its {TRIES} tries"
)
DEPLOY_TRIES_USED: Final = (
    f"the secret store module couldn't check the deploy in any of its {TRIES} tries"
)
READ_TRIES_USED: Final = (
    f"the running-commit module couldn't check the read in any of its {TRIES} tries"
)


@dataclass(frozen=True)
class _Ask:
    """One of the calls: its name, whose reply it is for an error, its module, its ask, what it may
    act on, its line, and its reason when every try couldn't check."""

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
class _ReadReply[T]:
    """A reply, read: its answer, whether it's the module's own couldn't check, and what the
    answer acted on."""

    answer: T
    couldnt_check: bool
    acted_on: tuple[str, ...]


def after_the_merge(given: Given, part: Deploys, member: str, commit: str) -> Returned:
    """What Release gives back after the merge for an app that deploys. `commit` is the
    candidate's."""
    head = _asked(given, _head(given, commit), lambda reply: _read_head(given, reply, commit))
    if isinstance(head, Returned):
        return head
    replied, head_commit = head
    if head_commit != commit:
        return Returned(Outcome.STUCK, HEAD_MOVED_LINE, stuck_on=replied.call_name)
    deploy = _asked(
        given,
        _deploy(given, part, member, commit),
        lambda reply: _read_deploy(given, reply, part, member, commit),
    )
    if isinstance(deploy, Returned):
        return deploy
    replied, answer = deploy
    if answer is Deploy.REFUSED:
        return Returned(Outcome.STUCK, REFUSED_LINE, stuck_on=replied.call_name)
    number = 1
    while True:
        read = _asked(
            given,
            _running_commit(given, part, number),
            lambda reply: _read_running(given, reply, part),
        )
        if isinstance(read, Returned):
            return read
        if read[1] == commit:
            return Returned(Outcome.DONE, f"the candidate's commit {commit} {RUNNING}")
        number += 1


def _asked[T](
    given: Given, ask: _Ask, read: Callable[[object], _ReadReply[T]]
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


def _head(given: Given, commit: str) -> _Ask:
    return _Ask(
        name=after_retries(given, HEAD),
        what=head_call.WHAT,
        module=GITHUB,
        ask=head_call.ask(commit),
        may_act_on=(),
        line="the GitHub module is asked for the default branch's head",
        tries_used=HEAD_TRIES_USED,
    )


def _deploy(given: Given, part: Deploys, member: str, commit: str) -> _Ask:
    return _Ask(
        name=after_retries(given, DEPLOY),
        what=DEPLOY_WHAT,
        module=SECRET_STORE,
        ask=deploy_call.ask(part.app, commit),
        may_act_on=(member,),
        line="the secret store module is asked to deploy the app at the candidate's commit",
        tries_used=DEPLOY_TRIES_USED,
    )


def _running_commit(given: Given, part: Deploys, number: int) -> _Ask:
    """Read `number`: the first keeps the read's name, and each later one counts."""
    name = after_retries(given, READ)
    return _Ask(
        name=name if number == 1 else f"{name}, read {number}",
        what=READ_WHAT,
        module=running_commit.MODULE,
        ask=running_commit.ask(part.running_commit_host, part.running_commit_path),
        may_act_on=(),
        line="the running-commit module is asked for the commit the member's app runs",
        tries_used=READ_TRIES_USED,
    )


def _read_head(given: Given, data: object, commit: str) -> _ReadReply[str | None]:
    try:
        answer = head_call.read_reply(data, commit)
    except CouldntCheck as unread:
        # Not swallowed: raised again by name, with the read's fixed reason.
        raise CouldntCheckError(given.work, str(unread), of=head_call.WHAT) from None
    return _ReadReply(answer.value, answer.answer is Read.COULDNT_CHECK, ())


def _read_deploy(
    given: Given, data: object, part: Deploys, member: str, commit: str
) -> _ReadReply[Deploy]:
    answer = deploy_call.read_reply(data, part.app, commit)
    couldnt_check = answer.answer is Deploy.COULDNT_CHECK
    if couldnt_check and answer.reason != deploy_call.COULDNT_DEPLOY:
        # The reply itself can't be read: its reason is the call module's, in fixed words.
        raise CouldntCheckError(given.work, answer.reason, of=DEPLOY_WHAT)
    started = answer.answer is Deploy.STARTED
    return _ReadReply(answer.answer, couldnt_check, (member,) if started else ())


def _read_running(given: Given, data: object, part: Deploys) -> _ReadReply[str | None]:
    answer = running_commit.read_reply(data, part.running_commit_host, part.running_commit_path)
    couldnt_check = answer.answer is Report.COULDNT_CHECK
    if couldnt_check and answer.reason != running_commit.COULDNT_READ:
        # The reply itself can't be read: its reason is the call module's, in fixed words.
        raise CouldntCheckError(given.work, answer.reason, of=READ_WHAT)
    return _ReadReply(answer.commit, couldnt_check, ())
