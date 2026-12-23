"""Release after the merge, for a member's app that deploys: read the head, set the statement's
settings, run the member's migrations on the statement's database, read the head again, deploy,
then read the commit the app runs.

Every call uses one commit, the one the write put live (`sds.release.merged`): the candidate's, the
one Verify checked, or the merge commit whose files are the candidate's (rule 27), never the commit
a done or already there reply names, which can be a later one. Below, "the candidate's commit" is
that commit. The stage gives back one call a run, in this order,
each call asked until its reply is in this round:

1. The head read, to the GitHub module. A head that's the candidate's commit goes on to the sets,
   or with none, to the deploy. Any other head gives the work out as stuck, naming the head read's
   reply, which holds the moved head, and no set or deploy is asked (D-147). It isn't a failed
   round: going round again would let a rebuild say live a change that never ran.
2. For a candidate whose statement names settings, each set, in the statement's order
   (`sds.release.sets`): a refused set gives the work out as stuck, and nothing is asked after it.
   Then, for a candidate whose statement names a database, the run of the member's migrations on it
   (`sds.release.migrations`, D-172), after the sets, so the run has the settings the new code
   needs: a refused run, or one that exits with a code other than 0, gives the work out as stuck,
   and nothing is deployed. After the last set or the run, the head is read again, under its own
   name, as in 1: the sets and the run can span steps, so the deploy is asked only while the head is
   still the candidate's commit (D-140). A candidate with neither asks no set, no run, and no second
   head read.
3. The deploy ask, to the secret store module, whose landlord caller makes it (rule 18). Started
   goes on to the read. Refused gives the work out as stuck, naming the deploy's reply, which holds
   the landlord's refusal (D-143).
4. The running-commit read, to the running-commit module, at the address the footprint keeps. The
   candidate's commit gives the done line. Another commit gives a new read under the next read's
   name, with tries of its own, so the work stays at Release, and past Release's time limit it's
   an alert (D-142, D-144).

Each reply is read only when the module itself gave it (rule 16), and strictly: one about another
commit, app, host, or path is couldn't check, raised by name (rule 30). The deploy's started acted
on the work's member alone, as a set's set does; every other answer, and each read, acted on
nothing (rule 25). Nothing may be deleted. The module's own couldn't check, which the deploy and
the running-commit read give with their call module's fixed reason, is asked again with the same
ask, up to `this_round.TRIES` tries (rule 21). That's safe for the deploy too: its ask names one
app and the candidate's commit, so asking again deploys the same commit (D-140, D-143). After the
last try, it raises `CouldntCheckError` with the call's own reason. Each try of a running-commit
read, and each new read, waits its pause before it's read (`sds.watch_and_report.read_pause`), so
a brief outage doesn't spend every try at once.

Every name takes the Warden's retries' suffix as the write's does (`this_round.after_retries`), so a
retry asks each call afresh, and no name repeats in a round. The health read and the write are
asked first again too (`sds.release.health_before`): the write answers already there for a merge
that landed, then the head is read and each setting set again, and the head is read again before
any deploy, so an older work never deploys over a newer one (D-140). Each call is asked through
`sds.release.asking`. Nothing given back holds a reply's text, the landlord's or GitHub's words, or
the app's address, outside the read's own ask (rule 23).
"""

from collections.abc import Sequence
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
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Called, Outcome, Replied, Stuck
from sds.orchestrator.stage_contract import Given, Returned
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES, after_retries
from sds.propose.setting_value import SettingValue
from sds.release.asking import Ask, ReadReply, asked
from sds.release.calls import CouldntCheckError
from sds.release.migrations import ToMigrate, the_run
from sds.release.sets import the_sets

# Each call's name is what it asks.
HEAD: Final = head_call.ASKED
HEAD_AGAIN: Final = f"{HEAD}, read again before the deploy"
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


def after_the_merge(
    given: Given,
    part: Deploys,
    member: str,
    commit: str,
    settings: Sequence[SettingValue],
    to_migrate: ToMigrate | None = None,
) -> Returned:
    """What Release gives back after the merge for an app that deploys. `commit` is the
    candidate's, `settings` the statement's, each with its approved value, and `to_migrate` the
    statement's database with the member's migration command, or None when it names none."""
    moved = _head_moved(given, HEAD, commit)
    if moved is not None:
        return moved
    before = _before_the_deploy(given, part, member, commit, settings, to_migrate)
    if before is not None:
        return before
    deploy = asked(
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
        read = asked(
            given,
            _running_commit(given, part, number),
            lambda reply: _read_running(given, reply, part),
        )
        if isinstance(read, Returned):
            return read
        if read[1] == commit:
            return Returned(Outcome.DONE, f"the candidate's commit {commit} {RUNNING}")
        number += 1


def began(given: Given) -> bool:
    """Whether a set, a run, or the deploy may have acted on the app in this round, under any of the
    Warden's retries: one was asked, and isn't known to have been refused. Release's calls to the
    secret store module are those three. One that was refused acted on nothing, and is what the work
    was stuck on."""
    here = [
        entry
        for entry in given.entries
        if (entry.stage, entry.round) == (Stage.RELEASE, given.round)
    ]
    stuck_on = {entry.call_name for entry in here if isinstance(entry, Stuck)}
    refused = {
        entry.call_name
        for entry in here
        if isinstance(entry, Replied) and not entry.reply.acted_on and entry.call_name in stuck_on
    }
    return any(
        isinstance(entry, Called)
        and isinstance(entry.call, ModuleCall)
        and entry.call.module == SECRET_STORE
        and entry.name not in refused
        for entry in here
    )


def _before_the_deploy(
    given: Given,
    part: Deploys,
    member: str,
    commit: str,
    settings: Sequence[SettingValue],
    to_migrate: ToMigrate | None,
) -> Returned | None:
    """The sets, the run, and the head read again after them, when there are any; None once each
    is done and the head is still `commit`."""
    if not settings and to_migrate is None:
        return None
    unset = the_sets(given, part, member, settings) if settings else None
    if unset is not None:
        return unset
    unrun = None if to_migrate is None else the_run(given, part, member, commit, to_migrate)
    if unrun is not None:
        return unrun
    return _head_moved(given, HEAD_AGAIN, commit)


def _head_moved(given: Given, name: str, commit: str) -> Returned | None:
    """The head read named `name`'s call, or stuck when the head isn't `commit`; None when it is."""
    head = asked(given, _head(given, name, commit), lambda reply: _read_head(given, reply, commit))
    if isinstance(head, Returned):
        return head
    replied, head_commit = head
    if head_commit != commit:
        return Returned(Outcome.STUCK, HEAD_MOVED_LINE, stuck_on=replied.call_name)
    return None


def _head(given: Given, name: str, commit: str) -> Ask:
    return Ask(
        name=after_retries(given, name),
        what=head_call.WHAT,
        module=GITHUB,
        ask=head_call.ask(commit),
        may_act_on=(),
        line="the GitHub module is asked for the default branch's head",
        tries_used=HEAD_TRIES_USED,
    )


def _deploy(given: Given, part: Deploys, member: str, commit: str) -> Ask:
    return Ask(
        name=after_retries(given, DEPLOY),
        what=DEPLOY_WHAT,
        module=SECRET_STORE,
        ask=deploy_call.ask(part.app, commit),
        may_act_on=(member,),
        line="the secret store module is asked to deploy the app at the candidate's commit",
        tries_used=DEPLOY_TRIES_USED,
    )


def _running_commit(given: Given, part: Deploys, number: int) -> Ask:
    """Read `number`: the first keeps the read's name, and each later one counts."""
    name = after_retries(given, READ)
    return Ask(
        name=name if number == 1 else f"{name}, read {number}",
        what=READ_WHAT,
        module=running_commit.MODULE,
        ask=running_commit.ask(part.running_commit_host, part.running_commit_path),
        may_act_on=(),
        line="the running-commit module is asked for the commit the member's app runs",
        tries_used=READ_TRIES_USED,
    )


def _read_head(given: Given, data: object, commit: str) -> ReadReply[str | None]:
    try:
        answer = head_call.read_reply(data, commit)
    except CouldntCheck as unread:
        # Not swallowed: raised again by name, with the read's fixed reason.
        raise CouldntCheckError(given.work, str(unread), of=head_call.WHAT) from None
    return ReadReply(answer.value, answer.answer is Read.COULDNT_CHECK, ())


def _read_deploy(
    given: Given, data: object, part: Deploys, member: str, commit: str
) -> ReadReply[Deploy]:
    answer = deploy_call.read_reply(data, part.app, commit)
    couldnt_check = answer.answer is Deploy.COULDNT_CHECK
    if couldnt_check and answer.reason != deploy_call.COULDNT_DEPLOY:
        # The reply itself can't be read: its reason is the call module's, in fixed words.
        raise CouldntCheckError(given.work, answer.reason, of=DEPLOY_WHAT)
    started = answer.answer is Deploy.STARTED
    return ReadReply(answer.answer, couldnt_check, (member,) if started else ())


def _read_running(given: Given, data: object, part: Deploys) -> ReadReply[str | None]:
    answer = running_commit.read_reply(data, part.running_commit_host, part.running_commit_path)
    couldnt_check = answer.answer is Report.COULDNT_CHECK
    if couldnt_check and answer.reason != running_commit.COULDNT_READ:
        # The reply itself can't be read: its reason is the call module's, in fixed words.
        raise CouldntCheckError(given.work, answer.reason, of=READ_WHAT)
    return ReadReply(answer.commit, couldnt_check, ())
