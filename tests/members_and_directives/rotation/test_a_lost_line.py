"""Propose's line that tells the client an exposed secret is rotated (rule 24) is written on the
step after the proposal version, so a step run again after the line was lost still writes it
(rule 21)."""

import pytest

from sds.orchestrator.entries import StageLine
from sds.orchestrator.kind_of_work import THE_CLIENT_IS_TOLD, TheClientIsTold
from sds.orchestrator.stages import Stage


class LostOnce(Exception):
    pass


def test_a_lost_line_at_propose_still_tells_the_client_on_the_next_step(exposed):
    keep = exposed.record.add
    lost = []

    def add(entry):
        if type(entry) is StageLine and entry.stage is Stage.PROPOSE and not lost:
            lost.append(entry)
            raise LostOnce
        keep(entry)

    exposed.record.add = add
    with pytest.raises(LostOnce):
        exposed.run_to(Stage.DECIDE)
    exposed.run_to(Stage.DECIDE)

    told = THE_CLIENT_IS_TOLD.read(exposed.line_at(Stage.PROPOSE).facts)
    assert told is TheClientIsTold.THE_SECRET_IS_EXPOSED

