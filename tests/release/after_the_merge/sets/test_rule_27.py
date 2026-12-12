"""Rule 27 for a statement of settings: Release sets exactly the values the approved proposal
version holds for the settings the statement names, by name, in the statement's order, and nothing
else. A setting with no approved value raises before any set, and nothing blank is ever sent."""

import pytest

from sds.orchestrator.entries import Outcome
from sds.release.stage import NO_VALUE, NO_VERSION, BrokenGuaranteeError
from tests.release.after_the_merge.conftest import run_with
from tests.release.after_the_merge.deploys.conftest import APP, READ, THE_PART
from tests.release.after_the_merge.sets.conftest import (
    FIRST,
    SECOND,
    STATEMENT,
    UNNAMED,
    VALUES,
    Approved,
    Setting,
    approved_version,
    headed,
    stating,
)
from tests.release.conftest import WORK, candidate

WITHOUT_SECOND = approved_version({FIRST: VALUES[FIRST], UNNAMED: VALUES[UNNAMED]})


def test_rule_27_release_sets_the_approved_values_of_the_statements_settings_and_nothing_else():
    setting = Setting()
    setting.steps_to(READ)
    assert setting.sets_placed() == [(APP, FIRST, VALUES[FIRST]), (APP, SECOND, VALUES[SECOND])]
    assert all(UNNAMED not in placed.call.ask for placed in setting.landlord.placed)


def test_rule_27_after_the_sets_and_the_deploy_the_app_running_the_candidate_is_done():
    setting = Setting()
    flow = setting.steps_to(READ)
    flow.step()
    flow.step()
    [line] = setting.release_lines()
    assert line.outcome is Outcome.DONE


@pytest.mark.parametrize("at", [stating, headed], ids=["before the write", "after the merge"])
def test_rule_27_a_statement_setting_with_no_approved_value_raises_before_any_set(at):
    with pytest.raises(BrokenGuaranteeError) as raised:
        run_with(at(version=WITHOUT_SECOND), THE_PART)
    assert str(raised.value) == f"{WORK}: {NO_VALUE}"


def test_rule_27_with_no_approved_version_stored_it_raises_before_any_call():
    at = Approved(made=candidate(statement=STATEMENT), version=None)
    with pytest.raises(BrokenGuaranteeError) as raised:
        run_with(at, THE_PART)
    assert str(raised.value) == f"{WORK}: {NO_VERSION}"
