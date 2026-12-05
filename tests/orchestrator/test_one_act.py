"""An act is built only with the kind of person its entry can be by, and a field that holds it."""

import pytest

from sds.intake.answers import Refusal
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.cancel_my_work import CancelArrival
from sds.orchestrator.close_the_work import CloseArrival
from sds.orchestrator.entries import Cancelled, Closed
from sds.orchestrator.one_act import Act


def _act(**changed):
    parts = {
        "name": "close",
        "arrival": CloseArrival,
        "entry": Closed,
        "by": ActorKind.WARDEN,
        "may": lambda _place: None,
        "ended_as": "closed",
        "cant": Refusal.CANT_CLOSE,
    }
    return Act(**parts | changed)


def test_an_act_by_the_kind_its_entry_can_be_by_is_built():
    assert _act().by is ActorKind.WARDEN


@pytest.mark.parametrize(
    "changed",
    [
        {"by": ActorKind.PERSON_AT_THE_CLIENT},
        {"entry": Cancelled, "arrival": CancelArrival},
        {"by": ActorKind.MODULE},
    ],
)
def test_an_act_by_another_kind_than_its_entry_is_refused(changed):
    with pytest.raises(ValueError, match="one kind of person"):
        _act(**changed)


def test_an_act_whose_entry_isnt_held_where_the_work_stands_is_refused():
    with pytest.raises(ValueError, match="field of where the work stands"):
        _act(ended_as="closd")
