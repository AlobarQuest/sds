"""Whether Release deployed this round's merged commit: Release's call to the running-commit
module comes before its done line, in the same round. A read recorded after the done line isn't a
deploy."""

import pytest

from sds.modules.running_commit import call as running_commit
from sds.orchestrator.calls import ModuleCall
from sds.orchestrator.entries import Called, Outcome, StageLine
from sds.orchestrator.stages import Stage
from sds.release.deployed import deployed_in_round
from tests.release.conftest import INSTANCE, START, WORK

READ = ModuleCall(name="the read", ask="made-up", module=running_commit.MODULE)
OTHER_MODULE = ModuleCall(name="the read", ask="made-up", module="another-module")


def read(round=1, stage=Stage.RELEASE, call=READ):
    return Called(work=WORK, stage=stage, round=round, by=INSTANCE, at=START, call=call)


def line(round=1, outcome=Outcome.DONE):
    at = {"work": WORK, "stage": Stage.RELEASE, "round": round, "by": INSTANCE, "at": START}
    return StageLine(**at, outcome=outcome, line="-")


def test_a_read_before_releases_done_line_is_a_deploy():
    assert deployed_in_round((read(), line()), WORK, 1) is True


NOT_A_DEPLOY = {
    "a read after the done line": (line(), read()),
    "no read": (line(),),
    "no done line": (read(),),
    "a failed line": (read(), line(outcome=Outcome.FAILED)),
    "a read in another round": (read(round=1), line(round=2)),
    "a done line in another round": (read(round=2), line(round=1)),
    "a call to another module": (read(call=OTHER_MODULE), line()),
    "a read at another stage": (read(stage=Stage.VERIFY), line()),
}


@pytest.mark.parametrize("entries", NOT_A_DEPLOY.values(), ids=NOT_A_DEPLOY.keys())
def test_anything_else_isnt_a_deploy(entries):
    assert deployed_in_round(entries, WORK, 1) is False
    assert deployed_in_round(entries, WORK, 2) is False


def test_another_works_read_isnt_this_works_deploy():
    other = Called(work="work-2", stage=Stage.RELEASE, round=1, by=INSTANCE, at=START, call=READ)
    assert deployed_in_round((other, line()), WORK, 1) is False
