"""Rule 21: a deploy that began is finished, whichever feature is turned off meanwhile, so a step
run again never says nothing was deployed when something was, and never leaves an app half
changed. An app that hasn't been deployed yet doesn't wait at Release for a health read that can't
pass before its first deploy."""

from dataclasses import replace

import pytest

from sds.modules.health import call as health
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Outcome
from sds.orchestrator.this_round import TRIES
from sds.release.calls import CouldntCheckError
from sds.release.deploy import DEPLOY as DEPLOY_CALL
from sds.release.deploy import READ, RUNNING
from sds.release.health_before import HEALTH
from sds.release.stage import PUT
from tests.release.after_the_merge.deploys.conftest import Deploying
from tests.release.after_the_merge.migrate.conftest import RUN_FIRST, Migrating
from tests.release.conftest import COMMIT
from tests.release.features.conftest import DEPLOY, MIGRATIONS, turned_off
from tests.release.health_before.conftest import COULDNT, THE_PART, Before, tried


@pytest.mark.parametrize("asked", [DEPLOY_CALL, READ])
def test_rule_21_a_deploy_that_began_is_finished_with_deploy_turned_off_since(asked):
    deploying = Deploying()
    flow = deploying.steps_to(asked)
    turned_off(deploying, DEPLOY, MIGRATIONS)
    deploying.steps_to(READ)
    assert flow.step().kind is StepKind.REPLIED
    assert flow.step().kind is StepKind.RAN
    [line] = deploying.release_lines()
    assert (line.outcome, line.line) == (Outcome.DONE, f"the candidate's commit {COMMIT} {RUNNING}")


def test_rule_21_a_run_of_migrations_that_began_goes_on_to_its_deploy():
    migrating = Migrating()
    migrating.steps_to(RUN_FIRST)
    turned_off(migrating, MIGRATIONS)
    migrating.steps_to(DEPLOY_CALL)
    assert len(migrating.runs_placed()) == 1


def _unread(part):
    before = Before(part=part)
    for number in range(1, TRIES + 1):
        before.health(COULDNT, name=tried(HEALTH, number))
    return before


def test_rule_21_an_app_not_deployed_yet_goes_on_past_a_health_read_that_couldnt_check():
    returned = _unread(replace(THE_PART, not_deployed_yet=True)).run()
    assert returned.call is not None and returned.call.name == PUT
    with pytest.raises(CouldntCheckError):
        _unread(THE_PART).run()


def test_rule_21_an_app_not_deployed_yet_is_still_asked_its_health_first():
    returned = Before(part=replace(THE_PART, not_deployed_yet=True)).run()
    assert returned.call is not None
    assert (returned.call.name, returned.call.ask) == (
        HEALTH,
        health.ask(THE_PART.health_host, THE_PART.health_path),
    )
