"""An Update whose release fails its health check, end to end, on a protected default branch that
takes a change only through a pull request with its checks passed (D-154, D-162), through the same
parts as `test_end_to_end_update`.

The app goes back to the commit before the merge first, whatever became of the default branch, and
the work is held once the app reports that commit. Then the revert is written on a branch of its
own, waits for the member's checks there, and reaches the default branch through a pull request. A
default branch that moved, or a check that fails on the revert, leaves the branch as it is and the
work stuck, with the app on the earlier commit.
"""

import html

from sds.orchestrator.entries import Called, Held, Made, StageLine, Stuck
from sds.orchestrator.stages import Stage
from sds.watch_and_report.revert import CHECKS, PUT, REVERT
from tests.end_to_end.conftest import APP_HOST, APP_UUID, until
from tests.end_to_end.test_end_to_end_update import approve_in_change_manager, link_to
from tests.fakes.github.conftest import HOST as GITHUB_HOST

CATCHING_UP = "The app's default branch doesn't have the rollback yet."


class RevertsChecks:
    """GitHub, whose required check on the revert commit concludes as `conclusions` say, one to
    each read of the check runs, the last kept. The revert commit is the head of the one branch
    named for a rollback."""

    def __init__(self, running, conclusions):
        self.repository = running.repository
        self.github = running.router.hosts[GITHUB_HOST]
        self.conclusions = list(conclusions)
        self.commit = None

    def __call__(self, method, url, *rest, **named):
        for branch, commit in dict(self.repository.branches).items():
            if "/revert-" in branch and self.commit is None:
                self.commit = commit
                self.repository.conclusions[commit] = self.conclusions.pop(0)
        reply = self.github(method, url, *rest, **named)
        if self.commit and f"commits/{self.commit}/check-runs" in url and self.conclusions:
            self.repository.conclusions[self.commit] = self.conclusions.pop(0)
        return reply


def fails_its_health_check(running):
    """The app passes its health check only on the commit it runs now."""
    running.app.healthy_on = running.app.commit
    return running.app.commit


def asked(running, name):
    return [entry for entry in running.entries(Called) if entry.name.startswith(name)]


def the_works_page(running):
    home = running.browser.request("GET", "/")[2]
    return html.unescape(running.browser.request("GET", link_to(home, running.work()))[2])


def the_failed_merge(running, before):
    """The commit Release deployed, once the app was put back on `before`."""
    [(_, merged), (_, after)] = running.coolify.deployed
    assert after == before != merged
    return merged


def test_the_app_goes_back_and_the_protected_default_branch_follows(start):
    running = start()
    before = fails_its_health_check(running)
    repository = running.repository
    running.router.hosts[GITHUB_HOST] = checks = RevertsChecks(running, [None, "success"])
    approve_in_change_manager(running)
    until(lambda: asked(running, PUT), "the default branch's move")
    until(lambda: list(repository.branches) == [repository.default], "SDS's branches deleted")

    merged = the_failed_merge(running, before)
    [held] = running.entries(Held)
    assert held.commit == before == running.app.commit
    assert running.entries(Stuck) == []
    assert len(asked(running, CHECKS)) == 2
    head = repository.branches[repository.default]
    assert repository.commits[head]["parents"] == [merged, checks.commit]
    assert repository.commits[checks.commit]["parents"] == [merged]
    assert repository.files_at(head) == repository.files_at(before)
    # The app went back before the revert was asked.
    entries = running.entries()
    [revert] = asked(running, REVERT)
    assert entries.index(held) < entries.index(revert)
    assert running.router.unanswered == []


def test_a_check_that_fails_on_the_revert_leaves_the_branch_and_the_work_stuck(start):
    running = start()
    before = fails_its_health_check(running)
    repository = running.repository
    running.router.hosts[GITHUB_HOST] = RevertsChecks(running, ["failure"])
    approve_in_change_manager(running)
    [stuck] = until(lambda: running.entries(Stuck), "the work stuck")

    merged = the_failed_merge(running, before)
    assert stuck.stage is Stage.WATCH_AND_REPORT
    assert stuck.call_name.startswith(CHECKS)
    assert repository.branches[repository.default] == merged
    assert running.app.commit == before
    page = the_works_page(running)
    assert before in page
    assert CATCHING_UP in page


def test_a_default_branch_that_moved_doesnt_stop_the_app_going_back(start):
    running = start()
    before = fails_its_health_check(running)
    repository, app = running.repository, running.app
    moved = []

    def someone_pushes_as_the_check_fails(method, url, *rest, **named):
        reply = app(method, url, *rest, **named)
        if reply is not None and reply.status == 503 and not moved:
            head = repository.branches[repository.default]
            tree = repository.commits[head]["tree"]
            moved.append(repository.commit(tree, [head], "someone's commit"))
            repository.branches[repository.default] = moved[0]
        return reply

    running.router.hosts[APP_HOST] = someone_pushes_as_the_check_fails
    approve_in_change_manager(running)
    [stuck] = until(lambda: running.entries(Stuck), "the work stuck")

    the_failed_merge(running, before)
    assert running.coolify.deployed[-1] == (APP_UUID, before)
    assert app.commit == before
    [held] = running.entries(Held)
    assert held.commit == before
    assert stuck.call_name.startswith(REVERT)
    assert repository.branches[repository.default] == moved[0]
    assert not [line for line in running.entries(StageLine) if line.stage is stuck.stage]
    assert len(running.entries(Made)) == 1
