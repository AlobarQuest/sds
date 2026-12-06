"""The client's not accepting a round, for the record's tests: with a reason, or with none."""

import pytest

from sds.orchestrator.entries import NotAccepted
from sds.orchestrator.stages import Stage
from sds.record.samples import CLIENT, WEST
from tests.orchestrator.conftest import InMemoryRecord

REASON = '  not what we asked: "é", \U0001f600, \\, and a second\nline\n'


def not_accepted_of(work: str, reason: str | None = REASON, round: int = 1) -> NotAccepted:
    return NotAccepted(
        work=work, stage=Stage.RELEASE, round=round, by=CLIENT, at=WEST, reason=reason
    )


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def either(request):
    if request.param == "in memory":
        return InMemoryRecord()
    return request.getfixturevalue("record")
