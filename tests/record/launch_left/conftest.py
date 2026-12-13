"""A launch left at Make, for the record's tests."""

import pytest

from sds.orchestrator.entries import LaunchLeft, WhyLeft
from sds.orchestrator.stages import Stage
from sds.record.samples import INSTANCE, WEST
from tests.orchestrator.conftest import InMemoryRecord


def left_of(work: str, why: WhyLeft = WhyLeft.REFUSED, round: int = 1) -> LaunchLeft:
    return LaunchLeft(work=work, stage=Stage.MAKE, round=round, by=INSTANCE, at=WEST, why=why)


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def either(request):
    if request.param == "in memory":
        return InMemoryRecord()
    return request.getfixturevalue("record")
