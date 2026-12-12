"""A proposal version with two settings' values, in a `Proposed` entry, for the record's tests."""

from dataclasses import replace

import pytest

from sds.orchestrator.entries import Proposed
from sds.orchestrator.stages import Stage
from sds.propose.setting_value import SettingValue
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from sds.record.samples import MODEL, NOON, VERSION
from tests.orchestrator.conftest import InMemoryRecord

# Distinctive, so a test can show a refusal never repeats it.
WORDS = "zz_setting_q9"
NAME = f"PAGE_SIZE_{WORDS}"

WITH_SETTINGS = replace(
    VERSION,
    may_touch=WhatItMayTouch(
        (*VERSION.may_touch.items, (ItemKind.SETTING, NAME), (ItemKind.SETTING, "THEME"))
    ),
    settings=(
        SettingValue(name="THEME", value='dark: "é", \U0001f600, \\, and a second\nline'),
        SettingValue(name=NAME, value=f"50-{WORDS}"),
    ),
)


def proposed_of(work: str, version=WITH_SETTINGS) -> Proposed:
    return Proposed(
        work=work, stage=Stage.PROPOSE, round=1, by=MODEL, at=NOON, number=1, version=version
    )


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def either(request):
    if request.param == "in memory":
        return InMemoryRecord()
    return request.getfixturevalue("record")
