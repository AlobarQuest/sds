"""Whether Release deployed this round's merged commit: Release's call to the running-commit
module comes before its done line, in the same round. A read recorded after the done line isn't a
deploy. And whether Release ever deployed one of a member's apps, from every work."""

from dataclasses import replace

import pytest

from sds.modules.running_commit import call as running_commit
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Called, Outcome, StageLine
from sds.orchestrator.place import first_entry
from sds.orchestrator.stages import Stage
from sds.record.errors import UnreadableEntryError
from sds.record.member_entries import MemberName
from sds.release.deploy import READ as RUNNING_COMMIT_READ
from sds.release.deployed import deployed_before, deployed_in_round
from tests.orchestrator.conftest import InMemoryRecord
from tests.release.after_the_merge.deploys.conftest import APP, Deploying
from tests.release.conftest import INSTANCE, START, WORK

READ = ModuleCall(name="the read", ask="made-up", module=running_commit.MODULE)
OTHER_MODULE = ModuleCall(name="the read", ask="made-up", module="another-module")


def read(round=1, stage=Stage.RELEASE, call=READ):
    return Called(work=WORK, stage=stage, round=round, by=INSTANCE, at=START, call=call)


def line(round=1, outcome=Outcome.DONE):
    at = {"work": WORK, "stage": Stage.RELEASE, "round": round, "by": INSTANCE, "at": START}
    return StageLine(**at, outcome=outcome, line="-")


def test_a_read_before_releases_done_line_is_a_deploy():
    assert deployed_in_round((read(), line()), WORK, 1) is True


NOT_A_DEPLOY = {
    "a read after the done line": (line(), read()),
    "no read": (line(),),
    "no done line": (read(),),
    "a failed line": (read(), line(outcome=Outcome.FAILED)),
    "a read in another round": (read(round=1), line(round=2)),
    "a done line in another round": (read(round=2), line(round=1)),
    "a call to another module": (read(call=OTHER_MODULE), line()),
    "a read at another stage": (read(stage=Stage.VERIFY), line()),
}


@pytest.mark.parametrize("entries", NOT_A_DEPLOY.values(), ids=NOT_A_DEPLOY.keys())
def test_anything_else_isnt_a_deploy(entries):
    assert deployed_in_round(entries, WORK, 1) is False
    assert deployed_in_round(entries, WORK, 2) is False


def test_another_works_read_isnt_this_works_deploy():
    other = Called(work="work-2", stage=Stage.RELEASE, round=1, by=INSTANCE, at=START, call=READ)
    assert deployed_in_round((other, line()), WORK, 1) is False


@pytest.fixture
def deploying():
    """Work whose Release waits on its read of the running commit, after the deploy."""
    deploying = Deploying()
    deploying.steps_to(RUNNING_COMMIT_READ)
    return deploying


def member_of(deploying):
    flow = deploying.flow
    first = first_entry(flow.work, flow.record.entries(flow.work))
    assert first is not None
    return MemberName(client=first.client, name=first.member)


def deployed(deploying, member=None, app=None):
    return deployed_before(deploying.flow.record, member or member_of(deploying), app or APP)


def test_an_app_was_deployed_once_release_is_done_with_a_deploy_of_it(deploying):
    assert deployed(deploying) is False
    while not deploying.release_lines():
        deploying.flow.step()
    assert deployed(deploying) is True


def test_another_app_or_members_deploy_isnt_this_ones(deploying):
    while not deploying.release_lines():
        deploying.flow.step()
    another = replace(member_of(deploying), name="another-member")
    assert deployed(deploying, app="another-app") is False
    assert deployed(deploying, member=another) is False


class Unreadable(InMemoryRecord):
    def entries(self, work):
        raise UnreadableEntryError("made-up-row-text")


def test_a_work_of_the_members_that_cant_be_read_counts_as_a_deploy(deploying):
    unreadable = Unreadable()
    unreadable.kept = deploying.flow.record.kept
    member = member_of(deploying)
    assert deployed_before(unreadable, member, APP) is True
    assert deployed_before(unreadable, replace(member, name="another-member"), APP) is False
