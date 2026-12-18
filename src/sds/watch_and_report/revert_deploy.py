"""The revert's deploy and its check, once the rollback wrote the revert commit (D-154).

The revert commit is the one the rollback's reply names, done or already there, read from the
record on every step (rule 21). The stage gives back one call a run, in this order, each asked
until this round holds its reply, under the names `Names` holds (`revert`'s, after the Warden's
retries):

1. The head read, to the GitHub module. A head that's the revert commit goes on to the deploy. Any
   other head gives the work out as stuck on the head read's reply, and no deploy is asked: as at
   Release, a deploy is asked only while the default branch's head is that commit, so an older work
   never puts its commit back over a newer one (D-140, D-147).
2. The deploy ask, to the secret store module, whose landlord caller makes it (rule 18), for the
   app the footprint's Release part names, at the revert commit. It may act on the work's member
   alone and delete nothing (rule 25). Started goes on to the read. Refused gives the work out as
   stuck on the deploy's reply, with a line that says the app is still running the failed release
   and none of the landlord's words (D-162): the revert is on the default branch, and wasn't
   deployed, so nothing is held.
3. The running-commit read, at the address the footprint's Release part keeps, under a name of its
   own. The revert commit gives back `Outcome.HELD`, with the hold: the revert commit and the name
   of the read's try that reported it. The conveyor records the `Held` entry, and the work waits
   held at Watch and report until the Warden lifts the hold (rule 36). Another commit gives a new
   numbered read, so the work stays at Watch and report, and past its limit it's an alert (rule
   21). The conveyor treats it as it treats the merged commit's reads (`read_again.is_a_read`):
   it's never placed before the set wait from the work's arrival here, which is over by now, and
   one still out when the work ended isn't asked again (D-152).

Each reply is read only when the module itself gave it (rule 16), and strictly (rule 30). The
module's own couldn't check is asked again up to `this_round.TRIES` tries, then raised by name
with the call's own reason. Each try of the running-commit read waits its pause before it's read
(`read_pause`). No ending here gives a done line (rule 9), and nothing asks Release or
Make again (rule 36). After the Warden's retry of stuck work, the head read and the deploy are
asked again under new names, and the read after them too (D-158).
"""

from typing import Final, NamedTuple

from sds.identity_and_secrets import deploy_call
from sds.identity_and_secrets.landlord_deploy import Deploy, DeployAnswer
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.members_and_directives.footprint import Deploys
from sds.modules.github import head_call
from sds.modules.github.answers import CouldntCheck, Read
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stage_contract import Given, Hold, Returned
from sds.orchestrator.this_round import TRIES
from sds.watch_and_report.calls import Ask, CouldntCheckError, ReadReply, answered
from sds.watch_and_report.read_again import numbered, reported, running_commit_read

# Each call's name is what it asks.
REVERT_HEAD: Final = "the default branch's head, read before the revert's deploy"
REVERT_DEPLOY: Final = "the deploy of the member's app at the revert commit"
REVERT_READ: Final = "the commit the member's app reports it runs, after the revert's deploy"

HELD_LINE: Final = "the app reports the revert commit, so the change is held"
MOVED_LINE: Final = (
    "the revert commit is written, and the default branch's head isn't it, so the revert wasn't "
    "deployed, and the app is still running the failed release: the work is stuck at Watch and "
    "report"
)
REFUSED_LINE: Final = (
    "the landlord refused the revert's deploy, so the app is still running the failed release: "
    "the work is stuck at Watch and report"
)

DEPLOY_WHAT: Final = "the revert's deploy"
READ_WHAT: Final = "the running-commit read after the revert's deploy"

HEAD_TRIES_USED: Final = (
    f"the GitHub module couldn't check the head read before the revert's deploy in any of its "
    f"{TRIES} tries"
)
DEPLOY_TRIES_USED: Final = (
    f"the secret store module couldn't check the revert's deploy in any of its {TRIES} tries"
)


class Names(NamedTuple):
    """The names of the revert's head read, its deploy, and its first running-commit read, in this
    round."""

    head: str
    deploy: str
    read: str


def revert_deployed(
    given: Given, part: Deploys, member: str, commit: str, names: Names
) -> Returned:
    """The call to give back until the app reports the revert commit `commit`, and then the hold. A
    head that isn't `commit`, and a refused deploy, give the work out as stuck on that reply."""
    head = answered(given, _head(names.head, commit), lambda data: _read_head(given, data, commit))
    if isinstance(head, Returned):
        return head
    if head.answer != commit:
        return Returned(Outcome.STUCK, MOVED_LINE, stuck_on=head.name)
    deploy = answered(
        given,
        _deploy(names.deploy, part, member, commit),
        lambda data: _read_deploy(given, data, part, member, commit),
    )
    if isinstance(deploy, Returned):
        return deploy
    if deploy.answer.answer is Deploy.REFUSED:
        return Returned(Outcome.STUCK, REFUSED_LINE, stuck_on=deploy.name)
    number = 1
    while True:
        read = answered(
            given,
            _read(part, names.read, number),
            lambda data: reported(given, data, part, READ_WHAT),
        )
        if isinstance(read, Returned):
            return read
        if read.answer == commit:
            return Returned(Outcome.HELD, HELD_LINE, held=Hold(read.name, commit))
        number += 1


def _head(name: str, commit: str) -> Ask:
    return Ask(
        name=name,
        what=head_call.WHAT,
        module=GITHUB,
        ask=head_call.ask(commit),
        may_act_on=(),
        may_delete=(),
        line="the GitHub module is asked for the default branch's head before the revert's deploy",
        tries_used=HEAD_TRIES_USED,
    )


def _deploy(name: str, part: Deploys, member: str, commit: str) -> Ask:
    return Ask(
        name=name,
        what=DEPLOY_WHAT,
        module=SECRET_STORE,
        ask=deploy_call.ask(part.app, commit),
        may_act_on=(member,),
        may_delete=(),
        line="the secret store module is asked to deploy the app at the revert commit",
        tries_used=DEPLOY_TRIES_USED,
    )


def _read(part: Deploys, name: str, number: int) -> Ask:
    return running_commit_read(
        part,
        numbered(name, number),
        READ_WHAT,
        "the running-commit module is asked for the commit the member's app runs after the "
        "revert's deploy",
    )


def _read_head(given: Given, data: object, commit: str) -> ReadReply[str | None]:
    try:
        answer = head_call.read_reply(data, commit)
    except CouldntCheck as unread:
        # Not swallowed: raised again by name, with the read's fixed reason.
        raise CouldntCheckError(given.work, str(unread), head_call.WHAT) from None
    return ReadReply(answer.value, answer.answer is Read.COULDNT_CHECK)


def _read_deploy(
    given: Given, data: object, part: Deploys, member: str, commit: str
) -> ReadReply[DeployAnswer]:
    answer = deploy_call.read_reply(data, part.app, commit)
    couldnt_check = answer.answer is Deploy.COULDNT_CHECK
    if couldnt_check and answer.reason != deploy_call.COULDNT_DEPLOY:
        # The reply itself can't be read: its reason is the call module's, in fixed words.
        raise CouldntCheckError(given.work, answer.reason, DEPLOY_WHAT)
    started = answer.answer is Deploy.STARTED
    return ReadReply(answer, couldnt_check, (member,) if started else ())
