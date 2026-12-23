"""The rollback's first step: the app goes back to the commit before the merge, before anything is
written on the default branch (D-154, D-162).

What the app reports it's running decides whether SDS deploys, never where the default branch is.
The stage gives back one call a run, in this order, each asked until this round holds its reply,
under the names `revert` works out after the Warden's retries:

1. The running-commit read, at the address the footprint's Release part keeps. The merged commit
   goes on to the deploy. The commit before the merge is there already, so nothing is deployed and
   the read after the deploy confirms it. Any other commit, or couldn't check in any try, gives the
   work out as stuck on that read, and nothing is deployed.
2. The deploy ask, to the secret store module, whose landlord caller makes it (rule 18), for the
   footprint's app, at the commit before the merge. The landlord checks for itself that the commit
   is on the client's own branch. It may act on the work's member alone and delete nothing (rule
   25). Refused gives the work out as stuck on the deploy's reply, with a line that says the app is
   still running the failed release and none of the landlord's words (D-162).
3. The running-commit read after it, under a name of its own. The commit before the merge gives
   back `Outcome.HELD`, with the hold: that commit, and the name of the read's try that reported
   it. The conveyor records the `Held` entry once (rule 36), and the stage goes on. Another commit
   gives a new numbered read until the stage's time limit, and past it the work is stuck on the
   read, as it is when no try could check.
4. Once held, the health read. Failed, or couldn't check in any try, gives the work out as stuck on
   it, before anything is written on GitHub: the change may not be what broke the app.

A deploy that couldn't check is asked again up to `this_round.TRIES` tries, which is safe, since
its ask names one app and one commit; after the last it raises by name, and past the time limit
it's an alert (D-162). Each reply is read only when the module itself gave it (rule 16), and
strictly (rule 30). Nothing here gives a done line (rule 9).

Whether Deploy is on isn't asked (`Deploys.off`): house rule 3 is always on, so a release SDS
deployed is rolled back though Deploy was turned off since.
"""

from typing import Final, NamedTuple

from sds.checks.result import Answer
from sds.identity_and_secrets import deploy_call
from sds.identity_and_secrets.landlord_deploy import Deploy, DeployAnswer
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.members_and_directives.footprint import Deploys
from sds.modules.health import call as health
from sds.orchestrator.entries import Held, Outcome
from sds.orchestrator.stage_contract import Given, Hold, Returned
from sds.orchestrator.this_round import TRIES, numbered
from sds.watch_and_report.calls import Answered, Ask, CouldntCheckError, ReadReply, answered
from sds.watch_and_report.read_again import reported, running_commit_read

# Each call's name is what it asks.
RUNNING: Final = "the commit the member's app reports it runs, read before the rollback"
ROLLBACK_DEPLOY: Final = "the deploy of the member's app at the commit before the merge"
ROLLBACK_READ: Final = "the commit the member's app reports it runs, after the rollback's deploy"
ROLLBACK_HEALTH: Final = "the health of the member's app after the rollback's deploy"

# What SDS knows the app runs while it isn't known to be back on the commit before the merge, in
# fixed words that hold no commit and nothing a reply said.
STILL_RUNNING: Final = "the app is still running the failed release"
RUNS_UNKNOWN: Final = "SDS couldn't check which commit the app runs"
MAY_STILL_RUN: Final = f"{RUNS_UNKNOWN}, so it may still be running the failed release"
REPORTS_ANOTHER: Final = (
    "the app reports another commit, neither the failed release's nor the one before the merge"
)

HELD_LINE: Final = "the app reports the commit before the merge, so the change is held"
ANOTHER_COMMIT_LINE: Final = (
    "the app failed its health check after the release, and it reports a commit that isn't the "
    "merged one, so nothing was deployed: the work is stuck at Watch and report"
)
UNREAD_LINE: Final = (
    "the app failed its health check after the release, and SDS couldn't check which commit it "
    "runs, so nothing was deployed: the work is stuck at Watch and report"
)
REFUSED_LINE: Final = (
    f"the landlord refused the rollback's deploy, so {STILL_RUNNING}: "
    "the work is stuck at Watch and report"
)
NOT_BACK_LINE: Final = (
    "the rollback's deploy started, and the app hasn't reported the commit before the merge: the "
    "work is stuck at Watch and report"
)
STILL_FAILING_LINE: Final = (
    "the app runs the commit before the merge and doesn't pass its health check, so no revert is "
    "written: the work is stuck at Watch and report"
)

RUNNING_WHAT: Final = "the running-commit read before the rollback"
DEPLOY_WHAT: Final = "the rollback's deploy"
READ_WHAT: Final = "the running-commit read after the rollback's deploy"
HEALTH_WHAT: Final = "the health read after the rollback's deploy"

DEPLOY_TRIES_USED: Final = (
    f"the secret store module couldn't check the rollback's deploy in any of its {TRIES} tries"
)
HEALTH_TRIES_USED: Final = (
    f"the health module couldn't check the read after the rollback's deploy in any of its {TRIES} "
    "tries"
)


class Rollback(NamedTuple):
    """What the app goes back from and to: the member, the `merged` commit, and the commit
    `before` the merge."""

    member: str
    merged: str
    before: str


class BackNames(NamedTuple):
    """The names of the four calls in this round."""

    running: str
    deploy: str
    read: str
    health: str


def app_back(given: Given, part: Deploys, rollback: Rollback, names: BackNames) -> Returned | Hold:
    """The call to give back until the app is back, or the work held or stuck; then, once the hold
    is in the record and the app passed its health check, the hold."""
    running = answered(
        given,
        _reading(part, names.running, RUNNING_WHAT, UNREAD_LINE),
        lambda data: reported(given, data, part, RUNNING_WHAT),
    )
    if isinstance(running, Returned):
        return running
    if running.answer not in (rollback.merged, rollback.before):
        return Returned(Outcome.STUCK, ANOTHER_COMMIT_LINE, stuck_on=running.name)
    if running.answer == rollback.merged:
        deployed = _deployed(given, part, rollback, names.deploy)
        if deployed is not None:
            return deployed
    read = _reports_it(given, part, rollback.before, names.read)
    if isinstance(read, Returned):
        return read
    hold = Hold(read.name, rollback.before)
    if not is_held(given):
        return Returned(Outcome.HELD, HELD_LINE, held=hold)
    healthy = answered(
        given, _health(part, names.health), lambda data: _read_health(given, data, part)
    )
    if isinstance(healthy, Returned):
        return healthy
    if healthy.answer is Answer.FAILED:
        return Returned(Outcome.STUCK, STILL_FAILING_LINE, stuck_on=healthy.name)
    return hold


def is_held(given: Given) -> bool:
    """Whether the record holds this round's hold."""
    return any(
        isinstance(entry, Held) and (entry.stage, entry.round) == (given.stage, given.round)
        for entry in given.entries
    )


def _deployed(given: Given, part: Deploys, rollback: Rollback, name: str) -> Returned | None:
    """The deploy's call until it has its answer, or stuck when it's refused; None once started."""
    member, commit = rollback.member, rollback.before
    deploy = answered(
        given,
        Ask(
            name=name,
            what=DEPLOY_WHAT,
            module=SECRET_STORE,
            ask=deploy_call.ask(part.app, commit),
            may_act_on=(member,),
            may_delete=(),
            line="the secret store module is asked to deploy the app at the commit before the "
            "merge",
            tries_used=DEPLOY_TRIES_USED,
        ),
        lambda data: _read_deploy(given, data, part, member, commit),
    )
    if isinstance(deploy, Returned):
        return deploy
    if deploy.answer.answer is Deploy.REFUSED:
        return Returned(Outcome.STUCK, REFUSED_LINE, stuck_on=deploy.name)
    return None


def _reports_it(
    given: Given, part: Deploys, before: str, name: str
) -> Returned | Answered[str | None]:
    """The read that reported `before`; until one does, the next read's call, or stuck past the
    stage's time limit."""
    number = 1
    while True:
        read = answered(
            given,
            _reading(part, numbered(name, number), READ_WHAT, NOT_BACK_LINE),
            lambda data: reported(given, data, part, READ_WHAT),
        )
        if isinstance(read, Returned) or read.answer == before:
            return read
        if given.past_limit and not given.asked(numbered(name, number + 1)):
            return Returned(Outcome.STUCK, NOT_BACK_LINE, stuck_on=read.name)
        number += 1


def _reading(part: Deploys, name: str, what: str, stuck_line: str) -> Ask:
    line = "the running-commit module is asked for the commit the member's app runs"
    return running_commit_read(part, name, what, line, stuck_line=stuck_line)


def _health(part: Deploys, name: str) -> Ask:
    return Ask(
        name=name,
        what=HEALTH_WHAT,
        module=health.MODULE,
        ask=health.ask(part.health_host, part.health_path),
        may_act_on=(),
        may_delete=(),
        line="the health module is asked whether the app answers its health check once it's back",
        tries_used=HEALTH_TRIES_USED,
        stuck_line=STILL_FAILING_LINE,
    )


def _read_health(given: Given, data: object, part: Deploys) -> ReadReply[Answer]:
    answer = health.read_reply(data, part.health_host, part.health_path)
    couldnt_check = answer.answer is Answer.COULDNT_CHECK
    if couldnt_check and answer.reason != health.COULDNT_READ:
        # The reply itself can't be read: its reason is the call module's, in fixed words.
        raise CouldntCheckError(given.work, answer.reason, HEALTH_WHAT)
    return ReadReply(answer.answer, couldnt_check)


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
