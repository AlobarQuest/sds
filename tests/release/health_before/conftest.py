"""Work at Release for a member's app that deploys, before the merge: the health read and the write,
each call and its reply added by hand, with the call's own module and ask, so both the stage and
`failing_before_the_merge` read them as the conveyor would have kept them.

Each name is written out here, so a test doesn't read a try's or a retry's name from the code it
checks.
"""

from dataclasses import dataclass, field

from sds.checks.result import Answer
from sds.members_and_directives.footprint import ReleasePart
from sds.modules.github import put_call
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.health import call as health
from sds.modules.health.answers import HealthAnswer
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Called, Entry, Replied, Retried
from sds.orchestrator.stages import Stage
from sds.release.health_before import HEALTH
from sds.release.stage import PUT, ReleaseStage
from tests.orchestrator.conftest import START
from tests.release.after_the_merge.conftest import deploys
from tests.release.conftest import (
    BASE,
    COMMIT,
    INSTANCE,
    MEMBER,
    MODULE_ACTOR,
    WORK,
    AtRelease,
    given_on,
)

THE_PART = deploys()
HOST = THE_PART.health_host
PATH = THE_PART.health_path
WARDEN = Actor(ActorKind.WARDEN, "the Warden")

PASSED = HealthAnswer(Answer.PASSED)
FAILED = HealthAnswer(Answer.FAILED, reason=health.FAILED_READ)
COULDNT = HealthAnswer(Answer.COULDNT_CHECK, reason=health.COULDNT_READ)


def tried(name, number):
    return name if number == 1 else f"{name}, try {number}"


def retried(name, retry):
    return f"{name}, after the Warden's retry {retry}"


def health_reply(answer=PASSED, host=HOST, path=PATH, by=MODULE_ACTOR, acted_on=()):
    return Reply(by=by, data=health.reply(host, path, answer), acted_on=acted_on)


def write_reply(answer):
    """The GitHub module's reply to the write of this round's candidate, which acted on the member
    when it landed."""
    landed = answer.answer in put_call.HOLDS_A_COMMIT
    data = put_call.reply(COMMIT, BASE, answer)
    return Reply(by=MODULE_ACTOR, data=data, acted_on=(MEMBER,) if landed else ())


def health_call(name=HEALTH, host=HOST, path=PATH, module=health.MODULE):
    return ModuleCall(name=name, ask=health.ask(host, path), module=module, may_act_on=())


def write_call(name=PUT):
    return ModuleCall(
        name=name, ask=put_call.ask(COMMIT, BASE), module=GITHUB, may_act_on=(MEMBER,)
    )


@dataclass
class Before:
    """Work someone asked for and the client accepted, at Release in round 1, with `part` given,
    and Release's calls and replies after the move to Release, in order."""

    part: ReleasePart | None = THE_PART
    added: list[Entry] = field(default_factory=list)

    def call(self, call, reply=None, stood_in_for=None):
        """`call`, and its reply when there's one."""
        at = {"work": WORK, "stage": Stage.RELEASE, "round": 1, "at": START}
        self.added.append(Called(**at, by=INSTANCE, call=call, stands_in_for=stood_in_for))
        if reply is not None:
            self.added.append(
                Replied(
                    **at,
                    by=reply.by,
                    call_name=call.name,
                    reply=reply,
                    stood_in_for=stood_in_for,
                )
            )
        return self

    def health(self, answer=PASSED, name=HEALTH):
        return self.call(health_call(name), health_reply(answer))

    def write(self, answer, name=PUT):
        return self.call(write_call(name), write_reply(answer))

    def retry(self, call_name):
        """The Warden's retry of the call named `call_name`."""
        self.added.append(
            Retried(
                work=WORK,
                stage=Stage.RELEASE,
                round=1,
                by=WARDEN,
                at=START,
                call_name=call_name,
            )
        )
        return self

    def entries(self):
        return (*AtRelease().entries(), *self.added)

    def given(self):
        return given_on(self.entries(), self.part)

    def run(self):
        return ReleaseStage().run(self.given())
