"""Rule 25: a module acts only on what its piece of work names. Each call of the rollback's asked
again after the Warden's retry names the same work, member, commits, and branch as the first, and
deletes nothing."""

import pytest

from sds.watch_and_report.app_back import ROLLBACK_DEPLOY, RUNNING
from sds.watch_and_report.revert import PUT, REVERT
from tests.watch_and_report.conftest import (
    COMMIT,
    MEMBER,
    called,
    deploy_due,
    put_due,
    read_reply,
    revert_due,
)
from tests.watch_and_report.stuck.conftest import (
    after_retry,
    refused_deploy,
    refused_put,
    refused_revert,
    retry,
)


@pytest.mark.parametrize(
    ("due", "refused", "name"),
    [(revert_due, refused_revert, REVERT), (put_due, refused_put, PUT)],
    ids=["revert", "put"],
)
def test_rule_25_a_write_asked_again_names_the_same_work_member_and_commits(due, refused, name):
    first = called(due().run())

    again = called(retry(refused(), name).run())

    assert again.name == after_retry(name, 1)
    assert (again.module, again.ask) == (first.module, first.ask)
    assert (again.may_act_on, again.may_delete) == ((MEMBER,), ())


def test_rule_25_a_deploy_asked_again_names_the_same_app_and_commit():
    first = called(deploy_due().run())

    at = retry(refused_deploy(), ROLLBACK_DEPLOY)
    again = called(at.takes(after_retry(RUNNING, 1), read_reply(COMMIT)).run())

    assert again.name == after_retry(ROLLBACK_DEPLOY, 1)
    assert (again.ask, again.may_act_on, again.may_delete) == (first.ask, (MEMBER,), ())
