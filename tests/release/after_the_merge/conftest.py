"""Work at Release whose write landed, with the member's footprint Release part: given to the stage
by hand, or read on the conveyor by a reader joined to it."""

from dataclasses import replace

import pytest

from sds.members_and_directives.footprint import Deploys, DoesntDeploy
from sds.members_and_directives.people import Client, Member
from sds.orchestrator.stages import Stage
from sds.release.stage import ReleaseStage
from tests.orchestrator.release_part.conftest import Reader, ReadingFlow
from tests.release.conftest import ANSWERS, MEMBER, OTHER_MEMBER, AtRelease, Releasing, put_reply

THE_CLIENT = Client("client-1", "made-up identification")
THE_MEMBER = Member(MEMBER, THE_CLIENT)
ANOTHER_MEMBER = Member(OTHER_MEMBER, THE_CLIENT)
ANOTHER_CLIENTS_MEMBER = Member(MEMBER, Client("client-2", "made-up identification"))


def deploys(member=THE_MEMBER):
    return Deploys(
        member=member,
        app="app-a-web",
        running_commit_host="app-a.example.com",
        running_commit_path="/version",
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


class AfterTheMerge(Releasing):
    """`Releasing`, with a footprint reader joined, and Watch and report left out, since it isn't
    built."""

    def __init__(self, part=None):
        super().__init__(ReadingFlow())
        del self.flow.stages[Stage.WATCH_AND_REPORT]
        self.reader = Reader(gives(THE_MEMBER, part or doesnt_deploy()))
        self.flow.release_parts = self.reader


@pytest.fixture
def after_the_merge():
    """Work someone asked for, on the conveyor, whose member's app doesn't deploy."""
    return AfterTheMerge()
