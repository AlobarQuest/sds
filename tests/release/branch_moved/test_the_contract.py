"""The stage contract accepts Release's failed line for a moved default branch, as the stage really
gives it back."""

from sds.modules.github.write_answers import Why
from sds.orchestrator.stage_contract import contract_problems
from tests.release.conftest import ANSWERS, AtRelease, put_reply


def test_the_failed_line_meets_the_stage_contract():
    at = AtRelease().reply(put_reply(ANSWERS[f"refused: {Why.BRANCH_MOVED.name}"]))
    given = at.given()
    assert contract_problems(given, at.run()) == ()
