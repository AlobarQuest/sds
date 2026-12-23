"""`stands`: how far the rollback got, read from the kept replies alone, for the Warden's close, the
branches' deletes, and the wait of the member's other work. A step asked whose reply is missing,
couldn't check, or can't be read, or that a person gave, isn't known either way, and never counts as
done. `check_its_place` refuses a stuck call that
isn't the rollback's by name."""

import pytest

from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.orchestrator.calls import Reply
from sds.watch_and_report.app_back import ROLLBACK_DEPLOY, RUNNING
from sds.watch_and_report.revert import (
    CHECKS,
    PUT,
    REVERT,
    Stands,
    UnplacedStuckError,
    check_its_place,
    rollback_asked,
    stands,
)
from tests.watch_and_report.conftest import (
    COMMIT,
    MODULE_ACTOR,
    NOT_DEPLOYED,
    OTHER,
    PUT_MERGED,
    REVERT_COMMIT,
    back_due,
    called,
    checks_due,
    deploy_due,
    deploy_reply,
    followed,
    put_due,
    put_reply,
    rollback_due,
)
from tests.watch_and_report.stuck.conftest import (
    STUCK,
    WARDEN,
    after_retry,
    another_commit,
    each_try,
    failed_check,
    refused_deploy,
    refused_put,
    refused_revert,
    retry,
)

SO_FAR = {
    "nothing asked": (rollback_due, Stands(None, False, None, False)),
    "runs the merged commit": (deploy_due, Stands(COMMIT, False, None, False)),
    "runs another commit": (another_commit, Stands(OTHER, False, None, False)),
    "deploy refused": (refused_deploy, Stands(COMMIT, False, None, False)),
    "deploy started": (back_due, Stands(COMMIT, True, None, False)),
    "revert refused": (refused_revert, Stands(COMMIT, True, None, False)),
    "revert written": (checks_due, Stands(COMMIT, True, REVERT_COMMIT, False)),
    "check failed": (failed_check, Stands(COMMIT, True, REVERT_COMMIT, False)),
    "put refused": (refused_put, Stands(COMMIT, True, REVERT_COMMIT, False)),
    "followed": (followed, Stands(COMMIT, True, REVERT_COMMIT, True)),
    "followed by a merge": (
        lambda: put_due().takes(PUT, put_reply(PUT_MERGED)),
        Stands(COMMIT, True, REVERT_COMMIT, True),
    ),
}


@pytest.mark.parametrize(("due", "expected"), SO_FAR.values(), ids=SO_FAR.keys())
def test_it_says_how_far_the_rollback_got(due, expected):
    assert stands(due().given()) == expected


def test_a_merge_of_other_files_isnt_followed():
    due, _, _ = STUCK["merged with other files"]

    said = stands(due().given())
    assert (said.followed, said.other_files) == (False, True)


def test_a_persons_reply_and_an_unreadable_one_dont_say():
    by_the_warden = put_due()
    ask = called(by_the_warden.run()).ask
    by_the_warden.reply(PUT, put_reply(by=WARDEN), stood_in_for=GITHUB, ask=ask)
    unread = put_due().takes(PUT, Reply(by=MODULE_ACTOR, data="done"))

    assert stands(by_the_warden.given()).followed is None
    assert stands(unread.given()).followed is None


@pytest.mark.parametrize("way", ["put unread", "the deploy unread"])
def test_couldnt_check_in_every_try_isnt_known(way):
    if way == "put unread":
        assert stands(STUCK[way][0]().given()).followed is None
    else:
        at = each_try(deploy_due(), ROLLBACK_DEPLOY, deploy_reply(NOT_DEPLOYED))
        assert stands(at.given()).deployed is None


def test_after_a_retry_it_reads_the_retried_steps_new_names():
    at = retry(refused_put(), PUT)
    assert stands(at.given()) == Stands(COMMIT, True, REVERT_COMMIT, False)

    at.takes(after_retry(PUT, 1), put_reply())

    assert stands(at.given()).followed


def test_the_rollback_is_asked_once_what_the_app_runs_is_asked():
    assert not rollback_asked(rollback_due().given())
    assert rollback_asked(deploy_due().given())


@pytest.mark.parametrize("way", STUCK)
def test_every_way_to_stuck_has_its_place(way):
    due, _, name = STUCK[way]

    check_its_place(due().given(), name)


@pytest.mark.parametrize("name", [RUNNING, ROLLBACK_DEPLOY, REVERT, CHECKS, PUT])
def test_a_retried_call_has_its_place(name):
    check_its_place(rollback_due().given(), after_retry(name, 2) + ", try 3")


@pytest.mark.parametrize("name", ["made-up call", f"{PUT}, try 2, try 2", f"{PUT}, try 9"])
def test_a_call_that_isnt_the_rollbacks_raises_by_name(name):
    with pytest.raises(
        UnplacedStuckError,
        match="^work-1: the call the work is stuck on has no place in the rollback's chain$",
    ):
        check_its_place(rollback_due().given(), name)
