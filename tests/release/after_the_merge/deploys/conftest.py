"""Work at Release whose write landed, for a member's app that deploys: the head read, the deploy,
and the running-commit read, each replied to by hand on `AtRelease`, or by a station of its own on
the conveyor.

Each name is written out here, so a test doesn't read a later read's name, or a retry's, from the
code it checks. A station answers each call by its name: `answers` holds the answer for a name, or
None for no reply, and every other name gets the answer that goes on.
"""

from sds.identity_and_secrets import deploy_call
from sds.identity_and_secrets.landlord_deploy import Deploy, DeployAnswer
from sds.identity_and_secrets.landlord_replies import MODULE as SECRET_STORE
from sds.identity_and_secrets.landlord_replies import Refusal
from sds.modules.github import head_call, put_call
from sds.modules.github.answers import GitHubAnswer, Read
from sds.modules.running_commit import call as running_commit
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from sds.orchestrator.calls import Reply
from sds.orchestrator.entries import Retried, StageLine, Stuck
from sds.orchestrator.stages import Stage
from sds.release.deploy import DEPLOY, HEAD, READ
from sds.release.stage import PUT
from tests.release.after_the_merge.conftest import AfterTheMerge, deploys
from tests.release.conftest import (
    ANSWERS,
    COMMIT,
    MARKER,
    MEMBER,
    MODULE_ACTOR,
    TIP,
    AtRelease,
    put_reply,
)

THE_PART = deploys()
APP = THE_PART.app
HOST = THE_PART.running_commit_host
PATH = THE_PART.running_commit_path

HEADS = {
    "the candidate's": GitHubAnswer(HEAD, Read.THE_ANSWER, COMMIT),
    "another": GitHubAnswer(HEAD, Read.THE_ANSWER, TIP),
    "couldn't check": GitHubAnswer(HEAD, Read.COULDNT_CHECK, reason=MARKER),
}
REFUSED = DeployAnswer(Deploy.REFUSED, refusal=Refusal.NOT_ON_THE_LIST)
COULDNT_DEPLOY = DeployAnswer(Deploy.COULDNT_CHECK, reason=MARKER)
COULDNT_READ = RunningCommitAnswer(Report.COULDNT_CHECK, reason=MARKER)


def reported(commit=COMMIT):
    return RunningCommitAnswer(Report.REPORTED, commit=commit)


def read_name(number, retry=None):
    """The name of read `number`, after the Warden's retry `retry`."""
    name = READ if retry is None else f"{READ}, after the Warden's retry {retry}"
    return name if number == 1 else f"{name}, read {number}"


def retried(name, retry):
    return f"{name}, after the Warden's retry {retry}"


def tried(name, number):
    return name if number == 1 else f"{name}, try {number}"


def head_reply(answer=HEADS["the candidate's"], asked=COMMIT, acted_on=(), by=MODULE_ACTOR):
    return Reply(by=by, data=head_call.reply(asked, answer), acted_on=acted_on)


def deploy_reply(answer=None, app=APP, commit=COMMIT, acted_on=None, by=MODULE_ACTOR):
    """The deploy's reply about `app` and `commit`, started unless `answer` says otherwise, which
    acted on the member for started unless `acted_on` says otherwise."""
    if answer is None:
        answer = DeployAnswer(Deploy.STARTED, resource=app, commit=commit)
    if acted_on is None:
        acted_on = (MEMBER,) if answer.answer is Deploy.STARTED else ()
    return Reply(by=by, data=deploy_call.reply(app, commit, answer), acted_on=acted_on)


def running_reply(answer=None, host=HOST, path=PATH, acted_on=(), by=MODULE_ACTOR):
    answer = reported() if answer is None else answer
    return Reply(by=by, data=running_commit.reply(host, path, answer), acted_on=acted_on)


def merged():
    """Work at Release whose write's one try replied done."""
    return AtRelease().reply(put_reply(ANSWERS["done"]))


def headed():
    """`merged`, with the head read replying the candidate's commit."""
    return merged().reply(head_reply(), name=HEAD)


def started():
    """`headed`, with the deploy replying started."""
    return headed().reply(deploy_reply(), name=DEPLOY)


class Station:
    """A module's station that answers with `answer`, and keeps each call placed."""

    def __init__(self, answer):
        self.answer = answer
        self.placed = []

    def call(self, placed):
        self.placed.append(placed)
        return self.answer(placed)


class Deploying(AfterTheMerge):
    """On the conveyor, an app that deploys: the GitHub module's station answers the write done,
    then already there, and the head read the candidate's commit; the secret store module's,
    started; and the running-commit module's, the candidate's commit, unless `answers` holds
    another answer, or None, for a call's name."""

    def __init__(self):
        super().__init__(THE_PART)
        self.answers = {}
        self.flow.module.script = self.github
        self.landlord = Station(self.deploy)
        self.app = Station(self.read)
        self.flow.modules[SECRET_STORE] = self.landlord
        self.flow.modules[running_commit.MODULE] = self.app
        self.at_release = False

    def github(self, placed):
        name = placed.call.name
        if name.startswith(PUT):
            made, verified = put_call.asked(placed.call.ask)
            landed = ANSWERS["done"] if name == PUT else ANSWERS["already there"]
            answer = self.answers.get(name, landed)
            return None if answer is None else put_reply(answer, made, verified)
        answer = self.answers.get(name, HEADS["the candidate's"])
        return None if answer is None else head_reply(answer, head_call.asked(placed.call.ask))

    def deploy(self, placed):
        app, commit = deploy_call.asked(placed.call.ask)
        default = DeployAnswer(Deploy.STARTED, resource=app, commit=commit)
        answer = self.answers.get(placed.call.name, default)
        return None if answer is None else deploy_reply(answer, app, commit)

    def read(self, placed):
        host, path = running_commit.asked(placed.call.ask)
        answer = self.answers.get(placed.call.name, reported())
        return None if answer is None else running_reply(answer, host, path)

    def steps_to(self, name):
        """Step, a call then its reply, until the call named `name` is placed: from the start,
        the first time."""
        if not self.at_release:
            self.to_release()
            self.at_release = True
        flow = self.flow
        for _ in range(40):
            if any(called.call.name == name for called in self.calls()):
                return flow
            flow.step()
        raise AssertionError("the call was never placed")

    def retry(self, call_name):
        """The Warden's retry of the call named `call_name`, added to the record by hand."""
        flow = self.flow
        flow.record.add(
            Retried(
                work=flow.work,
                stage=Stage.RELEASE,
                round=1,
                by=flow.warden,
                at=flow.now,
                call_name=call_name,
            )
        )

    def names(self):
        return [called.call.name for called in self.calls()]

    def release_lines(self):
        return [line for line in self.flow.of(StageLine) if line.stage is Stage.RELEASE]

    def stuck(self):
        return self.flow.of(Stuck)
