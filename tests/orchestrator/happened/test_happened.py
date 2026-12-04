"""The first entry of the work a reported fact starts: where it is, and what it names."""

from dataclasses import replace

import pytest

from sds.orchestrator.stages import Stage
from tests.orchestrator.happened.conftest import FIRST


def test_its_name_is_its_works():
    assert FIRST.name == FIRST.work


@pytest.mark.parametrize(
    "wrong",
    [{"stage": Stage.PROPOSE}, {"round": 2}],
    ids=str,
)
def test_it_starts_its_work_at_intake_round_1(wrong):
    with pytest.raises(ValueError, match="Intake, round 1"):
        replace(FIRST, **wrong)


@pytest.mark.parametrize(
    "wrong",
    [{"client": ""}, {"member": " "}, {"fact": None}, {"kind": 7}],
    ids=str,
)
def test_it_names_its_client_member_fact_and_kind_of_change(wrong):
    with pytest.raises(ValueError, match="the work a fact starts names"):
        replace(FIRST, **wrong)
