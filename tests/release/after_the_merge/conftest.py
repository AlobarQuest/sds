"""Work at Release whose write landed, with the member's footprint Release part: given to the stage
by hand, or read on the conveyor by a reader joined to it. On the conveyor, the health module's
station answers passed for the address asked, so an app that deploys goes on to the write."""

from dataclasses import replace

import pytest

from sds.checks.result import Answer
from sds.members_and_directives.footprint import Deploys, DoesntDeploy
from sds.members_and_directives.people import Client, Member
from sds.modules.health import call as health
from sds.modules.health.answers import HealthAnswer
from sds.orchestrator.calls import Reply
from sds.release.stage import ReleaseStage
from tests.orchestrator.conftest import ScriptedStation
from tests.orchestrator.release_part.conftest import Reader, ReadingFlow
from tests.release.conftest import (
    ANSWERS,
    MEMBER,
    MODULE_ACTOR,
    OTHER_MEMBER,
    THE_CLIENT,
    THE_MEMBER,
    AtRelease,
    Releasing,
    put_reply,
)

ANOTHER_MEMBER = Member(OTHER_MEMBER, THE_CLIENT)
ANOTHER_CLIENTS_MEMBER = Member(MEMBER, Client("client-2", "made-up identification"))


def deploys(member=THE_MEMBER):
    return Deploys(
        member=member,
        app="app-a-web",
        running_commit_host="app-a.example.com",
        running_commit_path="/version",
        health_host="app-a.example.com",
        health_path="/health",
    )


def doesnt_deploy(member=THE_MEMBER):
    return DoesntDeploy(member)


def run_with(at, part):
    """Release's stage, run on `at`'s given with `part` passed in."""
    return ReleaseStage().run(replace(at.given(), release_part=part))


def landed(name):
    """Work at Release whose write's one try replied `name`, done or already there."""
    return AtRelease().reply(put_reply(ANSWERS[name]))


def gives(member, part):
    """A reader's answer, whatever member it's asked about."""
    return lambda asked: (member, part)


def healthy(placed):
    """The health module's passed, for the address the call asked."""
    host, path = health.asked(placed.call.ask)
    return Reply(by=MODULE_ACTOR, data=health.reply(host, path, HealthAnswer(Answer.PASSED)))


class AfterTheMerge(Releasing):
    """`Releasing`, with a footprint reader joined, the health module's station, and Watch and
    report's own stage."""

    def __init__(self, part=None):
        super().__init__(ReadingFlow())
        self.flow.join_watch_and_report()
        self.reader = Reader(gives(THE_MEMBER, part or doesnt_deploy()))
        self.flow.release_parts = self.reader
        self.health = ScriptedStation(MODULE_ACTOR)
        self.health.script = healthy
        self.flow.modules[health.MODULE] = self.health


@pytest.fixture
def after_the_merge():
    """Work someone asked for, on the conveyor, whose member's app doesn't deploy."""
    return AfterTheMerge()
