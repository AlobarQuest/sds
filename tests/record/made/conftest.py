"""What Make made, for the record's tests: a candidate with a commit, a base, and a statement."""

import pytest

from sds.make.candidate import Candidate
from sds.orchestrator.entries import Made
from sds.orchestrator.stages import Stage
from sds.propose.what_it_may_touch import ItemKind
from sds.record.samples import MODULE, WEST
from tests.orchestrator.conftest import InMemoryRecord

CANDIDATE = Candidate(
    commit="c0ffee" + "0" * 34,
    base="ba5e" + "1" * 36,
    statement=(
        (ItemKind.SETTING, 'PAGE_SIZE: "é", \U0001f600, \\, and a second\nline'),
        (ItemKind.DATABASE, "app"),
    ),
)


def made_of(work: str, candidate: Candidate = CANDIDATE, round: int = 1) -> Made:
    return Made(work=work, stage=Stage.MAKE, round=round, by=MODULE, at=WEST, candidate=candidate)


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def either(request):
    if request.param == "in memory":
        return InMemoryRecord()
    return request.getfixturevalue("record")
