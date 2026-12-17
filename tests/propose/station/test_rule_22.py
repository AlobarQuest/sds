"""Rule 22 at Propose's draft station: a model only drafts. What it's told never asks it for a kind
of change, an approval, a dependency, or a setting's value; it may only flag a case for the Warden,
and a draft that names any of them is never given to the conveyor."""

import pytest

from sds.orchestrator.entries import CaseForTheWarden
from sds.propose.draft import FLAG
from sds.propose.draft_station import SYSTEM
from sds.propose.stage import ASK
from sds.propose.what_it_may_touch import ItemKind
from tests.propose.draft.conftest import reply
from tests.propose.station.conftest import ScriptedModel, asked, replied, station


@pytest.mark.parametrize("words", ['"kind"', "kind of change", "approv", "dependency", "settings"])
def test_rule_22_the_model_is_never_asked_to_say_what_decides(words):
    assert words not in SYSTEM
    assert words not in ASK


def test_rule_22_the_model_is_told_it_may_flag_each_case_and_nothing_else():
    assert FLAG in SYSTEM
    for case in CaseForTheWarden:
        assert case.value in SYSTEM


def test_rule_22_the_model_is_told_only_the_kinds_a_request_may_touch():
    assert ItemKind.FILE_PATH.value in SYSTEM
    assert ItemKind.SECRET.value not in SYSTEM
    assert ItemKind.APP.value not in SYSTEM


@pytest.mark.parametrize(
    "named",
    [{"kind": "a-made-up-kind"}, {"approved_by": "the client"}, {"settings": []}],
    ids=["a kind of change", "an approval", "a setting's value"],
)
def test_rule_22_a_draft_that_names_what_decides_is_never_replied(named):
    model = ScriptedModel(replied(reply(**named)))
    assert station(model).call(asked()) is None
