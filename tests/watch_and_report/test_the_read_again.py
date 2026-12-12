"""D-149: for an app Release deployed, Watch and report reads the running commit again at the
address the footprint keeps. The merged commit passes; another commit keeps the work at Watch and
report with a new numbered read; work Release didn't deploy has no read."""

import pytest

from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_deleter import asked_to_delete
from sds.modules.running_commit import call as running_commit
from sds.orchestrator.entries import Outcome
from sds.watch_and_report.calls import NoReleasePartError, NothingMergedError
from sds.watch_and_report.read_again import READ
from tests.watch_and_report.conftest import (
    COMMIT,
    DEPLOYS,
    DOESNT_DEPLOY,
    HOST,
    OTHER,
    PATH,
    AtWatch,
    branch,
    called,
    candidate,
    delete_reply,
    station,
)

DELETE = asked_to_delete(branch(1), COMMIT)


def deployed():
    return AtWatch(deployed=True, part=DEPLOYS)


def test_deployed_work_whose_app_reports_the_merged_commit_gets_a_done_line_naming_it():
    calls, returned = deployed().answer(station(reads=[COMMIT]))

    read = calls[-2]
    assert read.name == READ
    assert read.module == running_commit.MODULE
    assert read.ask == running_commit.ask(HOST, PATH)
    assert read.may_act_on == ()
    assert read.may_delete == ()
    assert returned.outcome is Outcome.DONE
    assert f"the app still reports the merged commit {COMMIT}" in returned.line


def test_another_commit_gives_no_line_and_a_new_numbered_read():
    calls, returned = deployed().answer(station(reads=[OTHER]), steps=2)

    assert [call.name for call in calls][-1] == READ
    assert called(returned).name == f"{READ}, read 2"


def test_the_merged_commit_on_a_later_read_gives_the_done_line():
    calls, returned = deployed().answer(station(reads=[OTHER, OTHER, COMMIT]))

    assert [call.name for call in calls][1:-1] == [READ, f"{READ}, read 2", f"{READ}, read 3"]
    assert returned.outcome is Outcome.DONE


@pytest.mark.parametrize(
    "at",
    [
        AtWatch(part=DOESNT_DEPLOY),
        AtWatch(),
        AtWatch(released=None),
        AtWatch(released=Outcome.FAILED, deployed=True, part=DEPLOYS),
    ],
    ids=["doesn't deploy", "no part", "didn't release", "release failed"],
)
def test_work_release_didnt_deploy_has_no_read(at):
    calls, returned = at.answer(station())

    assert all(call.module != running_commit.MODULE for call in calls)
    assert returned.outcome is Outcome.DONE
    assert "reports" not in returned.line


@pytest.mark.parametrize("part", [None, DOESNT_DEPLOY], ids=["none", "doesn't deploy"])
def test_deployed_work_with_no_part_that_deploys_is_refused_by_name(part):
    at = AtWatch(deployed=True, part=part)
    at.reply(DELETE, delete_reply(branch(1), COMMIT, BranchDelete.DELETED))

    at.raised(NoReleasePartError)


def test_deployed_work_whose_round_made_no_commit_is_refused_by_name():
    at = AtWatch(made=[candidate(), None], deployed=True, part=DEPLOYS)
    at.reply(DELETE, delete_reply(branch(1), COMMIT, BranchDelete.DELETED))

    at.raised(NothingMergedError)
