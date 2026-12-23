"""The GitHub station over the GitHub tests' fake GitHub, with a stand-in for the secret store
module's landlord caller, and the calls a test asks it. Nothing here is real.

The stand-in gives a made-up token for the one repository, as `github_token` gives it, and reads a
launch's files out, as `read_out` does. Every request the station sends goes through the real guard,
the real readers and writers, and their real permits, to the fake GitHub.
"""

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta

import pytest

from sds.identity_and_secrets.landlord import GitHubToken, GitHubTokenAnswer
from sds.identity_and_secrets.values import SecretValue
from sds.modules.github.branch_writer import revert_branch
from sds.modules.github.files_changed_call import MODULE
from sds.modules.github.repository_token import RepositoryToken
from sds.modules.github.station import GitHubStation
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.calls import Asked, Call, ModuleCall
from sds.orchestrator.stages import Stage
from sds.orchestrator.work_name import work_name
from tests.modules.github.conftest import MADE_UP_TOKEN, TIMEOUT
from tests.modules.github.revert.conftest import Revert
from tests.modules.github.round_write.conftest import StandInReadOut, read

ACTOR = Actor(ActorKind.MODULE, "GitHub module")
MEMBER = "example-member"
RESOURCE = "example-app-repository"
NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)
A_TOKEN = GitHubTokenAnswer(
    GitHubToken.A_TOKEN,
    token=SecretValue(MADE_UP_TOKEN),
    repository="example-owner/example-app",
    expires_at=NOW + timedelta(hours=1),
)
# The work as the conveyor gives it: its id, and its name outside the record.
WORK = "work-1"
WORK_NAME = work_name(WORK, NOW)


class TheWorksRevert(Revert):
    """A rollback on the branch the station's own work names for its round."""

    BRANCH = revert_branch(WORK_NAME, 1)
    ROLLBACK = replace(Revert.ROLLBACK, branch=BRANCH)
    READ_BRANCH = f"{Revert.REPO}/git/ref/heads/{BRANCH}"


NO_TOKEN = GitHubTokenAnswer(GitHubToken.COULDNT_CHECK, reason="the landlord gave no answer")


@dataclass
class StandInTokens:
    """Stands where the landlord caller's `github_token` stands: gives `answer`, keeps each ask."""

    answer: GitHubTokenAnswer = A_TOKEN
    asked: list[tuple[str, str, datetime]] = field(default_factory=list)

    def github_token(self, resource: str, expected: str, now: datetime) -> GitHubTokenAnswer:
        self.asked.append((resource, expected, now))
        return self.answer


def asking(call: Call) -> Asked:
    return Asked(work=WORK, stage=Stage.RELEASE, round=1, call=call, work_name=WORK_NAME)


def github_call(
    ask: str, *, may_act_on: tuple[str, ...] = (), may_delete: tuple[str, ...] = ()
) -> Asked:
    """A call to the GitHub module with `ask`, naming what it may act on and delete."""
    return asking(
        ModuleCall(
            name="github-1", ask=ask, module=MODULE, may_act_on=may_act_on, may_delete=may_delete
        )
    )


def writing(ask: str) -> Asked:
    """A write's call, which may act on the member."""
    return github_call(ask, may_act_on=(MEMBER,))


@pytest.fixture
def tokens():
    return StandInTokens()


@pytest.fixture
def read_out():
    return StandInReadOut([read()])


@pytest.fixture
def the_repository(repository, tokens):
    return RepositoryToken(MEMBER, repository, RESOURCE, tokens, clock=lambda: NOW)


@pytest.fixture
def station(outbound, the_repository, read_out):
    return GitHubStation(ACTOR, outbound, the_repository, read_out, timeout=TIMEOUT)
