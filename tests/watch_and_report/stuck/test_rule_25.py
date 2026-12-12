"""Rule 25: a module acts only on what its piece of work names. The rollback asked again after the
Warden's retry names the same work, member, and merged commit as the first, and deletes nothing;
nothing else is asked before it."""

from sds.modules.github import revert_call
from sds.watch_and_report.revert import REVERT
from tests.watch_and_report.conftest import BASE, COMMIT, MEMBER, WORK, called, revert_due
from tests.watch_and_report.stuck.conftest import after_retry, refused_revert, retry


def test_rule_25_the_rollback_asked_again_names_the_same_work_member_and_merged_commit():
    first = called(revert_due().run())

    again = called(retry(refused_revert(), REVERT).run())

    assert again.name == after_retry(REVERT, 1)
    assert again.ask == first.ask == revert_call.ask(WORK, COMMIT, BASE)
    assert (again.module, again.may_act_on, again.may_delete) == (
        first.module,
        (MEMBER,),
        (),
    )
