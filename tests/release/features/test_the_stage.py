"""Release with a feature off: a statement that needs one is refused by name before the merge, so
the default branch doesn't move; a deploy the landlord refused isn't asked again once Deploy is
off; and features that can't be read refuse the step, with nothing asked."""

import pytest

from sds.members_and_directives.on_the_record import MemberUnreadError
from sds.orchestrator.conveyor import StepKind
from sds.release.deploy import DEPLOY as DEPLOY_CALL
from sds.release.deploy import READ
from sds.release.stage import PUT, NotReleasableError
from tests.orchestrator.release_part.conftest import Reader
from tests.release.after_the_merge.deploys.conftest import REFUSED, Deploying
from tests.release.after_the_merge.migrate.conftest import Migrating
from tests.release.after_the_merge.sets.conftest import STATEMENT, Setting
from tests.release.conftest import candidate
from tests.release.features.conftest import DEPLOY, MIGRATIONS, turned_off


def test_with_each_feature_on_the_app_is_deployed():
    deploying = turned_off(Deploying())
    deploying.steps_to(READ)
    assert DEPLOY_CALL in deploying.names()


@pytest.mark.parametrize(
    ("off", "said"),
    [
        ((MIGRATIONS,), "needs Migrations, which is off for the member"),
        ((DEPLOY,), "needs Deploy, which is off for the member"),
        ((DEPLOY, MIGRATIONS), "needs Deploy and Migrations, which are off for the member"),
    ],
)
def test_a_database_to_migrate_with_a_feature_off_is_refused_and_the_branch_doesnt_move(off, said):
    migrating = turned_off(Migrating(), *off)
    migrating.to_release()
    error = migrating.raised(NotReleasableError)
    assert str(error).endswith(said)
    assert migrating.flow.module.placed == migrating.landlord.placed == []


def test_a_setting_with_deploy_off_is_refused_and_the_branch_doesnt_move():
    setting = turned_off(Setting(), DEPLOY)
    setting.to_release(candidate(statement=STATEMENT))
    refused = str(setting.raised(NotReleasableError))
    assert refused.endswith("needs Deploy, which is off for the member")
    assert setting.flow.module.placed == []


def test_a_setting_doesnt_need_migrations():
    setting = turned_off(Setting(), MIGRATIONS)
    setting.steps_to(PUT)
    assert PUT in setting.names()


def test_a_statement_whose_feature_is_turned_off_after_the_merge_changes_nothing_on_the_app():
    migrating = Migrating()
    flow = migrating.steps_to(PUT)
    assert flow.step().kind is StepKind.REPLIED
    turned_off(migrating, MIGRATIONS)
    migrating.raised(NotReleasableError)
    assert migrating.landlord.placed == []


def test_a_deploy_the_landlord_refused_isnt_asked_again_once_deploy_is_off():
    deploying = Deploying()
    deploying.answers = {DEPLOY_CALL: REFUSED}
    flow = deploying.steps_to(DEPLOY_CALL)
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.STUCK
    turned_off(deploying, DEPLOY)
    deploying.retry(DEPLOY_CALL)
    while not deploying.release_lines():
        flow.step()
    assert "nothing was deployed" in deploying.release_lines()[0].line
    assert len(deploying.landlord.placed) == 1


@pytest.mark.parametrize("at_release", [Deploying, Migrating])
def test_features_that_cant_be_read_refuse_the_step_and_ask_nothing(at_release):
    def raises(member):
        raise MemberUnreadError("the member's record couldn't be read: OSError")

    at = at_release()
    at.flow.release_parts = Reader(raises)
    flow = at.to_release()
    assert flow.step().kind is StepKind.REFUSED
    assert at.calls() == []
