"""Rule 25: a module acts only on what its piece of work names, and a step that deletes says what it
will delete before it does. Watch and report asks to delete only the round branches this work's
`Made` entries name, each call naming its branch and SDS's commit. The health read names only the
health address, and acts on and deletes nothing. The rollback's
deploy names the footprint's app and the commit before the merge; its revert names the work, its two
commits, and the branch it's written on; and the default branch's move names the revert and the
merged commit. Each acts on the work's member alone and deletes nothing. Only the delete of the
revert's own branch deletes, and it's named first."""

import pytest

from sds.identity_and_secrets import deploy_call
from sds.make.candidate import Candidate
from sds.modules.github import branch_delete_call, put_call, revert_call
from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.branch_deleter import asked_to_delete
from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.revert_writer import Rollback
from sds.modules.health import call as health
from sds.orchestrator.entries import Made, Outcome
from sds.orchestrator.stages import Stage
from sds.propose.what_it_may_touch import ItemKind
from sds.watch_and_report.app_back import ROLLBACK_DEPLOY
from sds.watch_and_report.calls import ActedOnError
from sds.watch_and_report.health_after import HEALTH
from sds.watch_and_report.revert import PUT, REVERT
from tests.orchestrator.conftest import START
from tests.watch_and_report.conftest import (
    BASE,
    COMMIT,
    DEPLOYS,
    EARLIER_BASE,
    EARLIER_COMMIT,
    HEAD,
    MEMBER,
    MODULE_ACTOR,
    OTHER,
    OTHER_WORK,
    PASSED,
    REVERT_COMMIT,
    WORK,
    AtWatch,
    back_due,
    branch,
    called,
    candidate,
    checks_due,
    delete_reply,
    deploy_due,
    deploy_reply,
    followed,
    health_again_due,
    health_due,
    health_reply,
    put_due,
    put_reply,
    revert_due,
    revert_reply,
    rollback_due,
    station,
    the_reverts_branch,
)


def test_rule_25_each_delete_names_the_branch_and_the_commit_before_it_is_asked():
    call = called(AtWatch().run())

    assert call.name == asked_to_delete(branch(1), COMMIT)
    assert call.ask == branch_delete_call.ask(branch(1), COMMIT)
    assert call.module == GITHUB
    assert call.may_act_on == (branch(1),)
    assert call.may_delete == (branch(1),)


def test_rule_25_a_work_with_rounds_1_and_2_asks_both_in_round_order():
    at = AtWatch(made=[candidate(EARLIER_COMMIT, EARLIER_BASE), candidate()])

    calls, returned = at.answer(station())

    assert [call.ask for call in calls] == [
        branch_delete_call.ask(branch(1), EARLIER_COMMIT),
        branch_delete_call.ask(branch(2), COMMIT),
    ]
    assert returned.outcome is Outcome.DONE


def test_rule_25_no_branch_outside_this_works_made_entries_is_ever_asked():
    """Another work's `Made`, a round where Make made nothing, and a candidate with no commit name
    no branch of this work."""
    from_another_work = Made(
        work=OTHER_WORK,
        stage=Stage.MAKE,
        round=1,
        by=MODULE_ACTOR,
        at=START,
        candidate=candidate(OTHER, HEAD),
    )
    no_commit = Candidate(statement=((ItemKind.SETTING, "PAGE_SIZE"),))
    at = AtWatch(made=[None, no_commit, candidate()], extra=[from_another_work])

    calls, returned = at.answer(station())

    assert [call.may_delete for call in calls] == [(branch(3),)]
    assert returned.outcome is Outcome.DONE


def test_rule_25_a_deleted_reply_that_deleted_nothing_is_refused():
    at = AtWatch()
    name = asked_to_delete(branch(1), COMMIT)
    at.reply(name, delete_reply(branch(1), COMMIT, BranchDelete.DELETED, deleted=()))

    at.raised(ActedOnError)


def test_rule_25_a_left_reply_that_deleted_the_branch_is_refused():
    at = AtWatch()
    name = asked_to_delete(branch(1), COMMIT)
    reply = delete_reply(
        branch(1), COMMIT, BranchDelete.LEFT, head=HEAD, acted_on=(branch(1),), deleted=(branch(1),)
    )
    at.reply(name, reply)

    at.raised(ActedOnError)


def test_rule_25_the_health_read_names_only_the_health_address_and_acts_on_nothing():
    call = called(health_due().run())

    assert call.module == health.MODULE
    assert health.asked(call.ask) == (DEPLOYS.health_host, DEPLOYS.health_path)
    assert (call.may_act_on, call.may_delete) == ((), ())


def test_rule_25_a_health_reply_that_acted_on_anything_is_refused():
    at = health_due().reply(HEALTH, health_reply(PASSED, acted_on=(branch(1),)))

    at.raised(ActedOnError)


def test_rule_25_the_rollbacks_deploy_acts_only_on_the_member_and_deletes_nothing():
    call = called(deploy_due().run())

    assert deploy_call.asked(call.ask) == (DEPLOYS.app, BASE)
    assert (call.may_act_on, call.may_delete) == ((MEMBER,), ())


def test_rule_25_the_revert_names_its_branch_and_acts_only_on_the_member():
    call = called(revert_due().run())

    assert call.module == GITHUB
    assert revert_call.asked(call.ask) == Rollback(WORK, COMMIT, BASE, the_reverts_branch())
    assert (call.may_act_on, call.may_delete) == ((MEMBER,), ())


def test_rule_25_the_move_of_the_default_branch_names_the_revert_and_the_merged_commit():
    call = called(put_due().run())

    assert put_call.asked(call.ask) == (REVERT_COMMIT, COMMIT)
    assert (call.may_act_on, call.may_delete) == ((MEMBER,), ())


@pytest.mark.parametrize("due", [rollback_due, back_due, health_again_due, checks_due])
def test_rule_25_a_read_of_the_rollbacks_acts_on_nothing(due):
    call = called(due().run())

    assert (call.may_act_on, call.may_delete) == ((), ())


def test_rule_25_the_reverts_branch_is_named_before_its_deleted():
    call = called(followed().run())

    assert call.name == asked_to_delete(the_reverts_branch(), REVERT_COMMIT)
    assert call.may_act_on == call.may_delete == (the_reverts_branch(),)


@pytest.mark.parametrize(
    ("due", "name", "reply"),
    [
        (deploy_due, ROLLBACK_DEPLOY, deploy_reply(acted_on=(MEMBER, branch(1)))),
        (revert_due, REVERT, revert_reply(acted_on=(branch(1),))),
        (revert_due, REVERT, revert_reply(deleted=(MEMBER,))),
        (put_due, PUT, put_reply(acted_on=(branch(1),))),
    ],
    ids=["deploy", "revert", "revert that deleted", "put"],
)
def test_rule_25_a_reply_that_acted_on_anything_but_the_member_is_refused(due, name, reply):
    due().reply(name, reply).raised(ActedOnError)
