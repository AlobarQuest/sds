"""The revert's deploy and its check, once the rollback wrote the revert commit (D-154).

The revert commit is the one the rollback's reply names, done or already there, read from the
record on every step (rule 21). The stage gives back one call a run, in this order, each asked
until this round holds its reply:

1. The head read, to the GitHub module. A head that's the revert commit goes on to the deploy. Any
   other head raises `RevertHeadMovedError`, and no deploy is asked: as at Release, a deploy is
   asked only while the default branch's head is that commit, so an older work never puts its
   commit back over a newer one (D-140).
2. The deploy ask, to the secret store module, whose landlord caller makes it (rule 18), for the
   app the footprint's Release part names, at the revert commit. It may act on the work's member
   alone and delete nothing (rule 25). Started goes on to the read. Refused raises
   `RevertDeployRefusedError`: the revert is on the default branch, and wasn't deployed.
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
with the call's own reason. No ending here gives a done line (rule 9), and nothing asks Release or
Make again (rule 36). Stuck work at Watch and report isn't built yet.
"""

from typing import Final

from sds.identity_and_secrets import deploy_call
from sds.identity_and_secrets.landlord_deploy import Deploy, DeployAnswer
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.members_and_directives.footprint import Deploys
from sds.modules.github import head_call
from sds.modules.github.answers import CouldntCheck, Read
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.orchestrator.entries import Outcome
from sds.orchestrator.stage_contract import Given, Hold, Returned
from sds.orchestrator.this_round import TRIES, tries
from sds.watch_and_report.calls import Ask, CouldntCheckError, ReadReply, asked
from sds.watch_and_report.read_again import numbered, reported, running_commit_read

# Each call's name is what it asks.
REVERT_HEAD: Final = "the default branch's head, read before the revert's deploy"
REVERT_DEPLOY: Final = "the deploy of the member's app at the revert commit"
REVERT_READ: Final = "the commit the member's app reports it runs, after the revert's deploy"

HELD_LINE: Final = "the app reports the revert commit, so the change is held"

DEPLOY_WHAT: Final = "the revert's deploy"
READ_WHAT: Final = "the running-commit read after the revert's deploy"

HEAD_TRIES_USED: Final = (
    f"the GitHub module couldn't check the head read before the revert's deploy in any of its "
    f"{TRIES} tries"
)
DEPLOY_TRIES_USED: Final = (
    f"the secret store module couldn't check the revert's deploy in any of its {TRIES} tries"
)


def revert_deployed(given: Given, part: Deploys, member: str, commit: str) -> Returned:
    """The call to give back until the app reports the revert commit `commit`, and then the hold.
    Every other answer that ends it raises by name."""
    head = asked(given, _head(commit), lambda data: _read_head(given, data, commit))
    if isinstance(head, Returned):
        return head
    if head != commit:
        raise RevertHeadMovedError(given.work, given.round, commit, head)
    deploy = asked(
        given,
        _deploy(part, member, commit),
        lambda data: _read_deploy(given, data, part, member, commit),
    )
    if isinstance(deploy, Returned):
        return deploy
    if deploy.answer is Deploy.REFUSED:
        assert deploy.refusal is not None
        raise RevertDeployRefusedError(given.work, given.round, commit, deploy.refusal)
    number = 1
    while True:
        ask = _read(part, number)
        read = asked(given, ask, lambda data: reported(given, data, part, READ_WHAT))
        if isinstance(read, Returned):
            return read
        if read == commit:
            return _held(given, ask.name, commit)
        number += 1


def _held(given: Given, name: str, commit: str) -> Returned:
    """The hold on the read named `name`, by its try whose reply reported the revert commit."""
    replied = tries(given, name).replied
    assert replied is not None
    return Returned(Outcome.HELD, HELD_LINE, held=Hold(replied.name, commit))


def _head(commit: str) -> Ask:
    return Ask(
        name=REVERT_HEAD,
        what=head_call.WHAT,
        module=GITHUB,
        ask=head_call.ask(commit),
        may_act_on=(),
        may_delete=(),
        line="the GitHub module is asked for the default branch's head before the revert's deploy",
        tries_used=HEAD_TRIES_USED,
    )


def _deploy(part: Deploys, member: str, commit: str) -> Ask:
    return Ask(
        name=REVERT_DEPLOY,
        what=DEPLOY_WHAT,
        module=SECRET_STORE,
        ask=deploy_call.ask(part.app, commit),
        may_act_on=(member,),
        may_delete=(),
        line="the secret store module is asked to deploy the app at the revert commit",
        tries_used=DEPLOY_TRIES_USED,
    )


def _read(part: Deploys, number: int) -> Ask:
    return running_commit_read(
        part,
        numbered(REVERT_READ, number),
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


class RevertHeadMovedError(Exception):
    """The revert commit is written, and the default branch's head isn't it, so no deploy was
    asked. `head` is the head the GitHub module read."""

    def __init__(self, work: str, round: int, commit: str, head: str | None) -> None:
        self.work = work
        self.round = round
        self.commit = commit
        self.head = head
        super().__init__(
            f"{work}: the app failed its health check after the release in round {round}, and the "
            f"default branch's head is {head}, not the revert commit {commit}, so nothing was "
            "deployed; stuck work at Watch and report isn't built yet"
        )


class RevertDeployRefusedError(Exception):
    """The landlord refused the revert's deploy. `refusal` is the landlord's reason, as the reply
    holds it."""

    def __init__(self, work: str, round: int, commit: str, refusal: Refusal) -> None:
        self.work = work
        self.round = round
        self.commit = commit
        self.refusal = refusal
        super().__init__(
            f"{work}: the app failed its health check after the release in round {round}, and the "
            f"revert commit {commit} is on the default branch, but the landlord refused its "
            f"deploy ({refusal.value}), so it wasn't deployed; stuck work at Watch and report "
            "isn't built yet"
        )
