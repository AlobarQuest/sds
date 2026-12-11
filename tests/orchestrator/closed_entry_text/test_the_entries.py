"""What a `Closed` or `Cancelled` entry may hold as its text: none, or text that isn't blank, and
none before Make, where nothing was made (D-151). The text is part of what the entry is, so two
entries in the same place that say different things are a conflict."""

import pytest

from sds.orchestrator.entries import Cancelled, Closed, ConflictError, is_repeat
from sds.orchestrator.stages import Stage
from tests.orchestrator.conftest import START, Flow

BY = {Closed: Flow.warden, Cancelled: Flow.client}
IDS = [kind.__name__ for kind in BY]


def entry(kind, stage=Stage.MAKE, account: str | None = "Make had made nothing yet"):
    return kind(work="work-1", stage=stage, round=1, by=BY[kind], at=START, account=account)


@pytest.mark.parametrize("kind", BY, ids=IDS)
@pytest.mark.parametrize("account", ["", "  \n", 3, b"text"])
def test_a_text_that_is_blank_or_not_text_is_refused(kind, account):
    with pytest.raises(ValueError, match="text that isn't blank"):
        entry(kind, account=account)


@pytest.mark.parametrize("kind", BY, ids=IDS)
@pytest.mark.parametrize("stage", [Stage.INTAKE, Stage.PROPOSE, Stage.DECIDE])
def test_a_text_before_make_is_refused(kind, stage):
    with pytest.raises(ValueError, match="before Make"):
        entry(kind, stage=stage)


@pytest.mark.parametrize("kind", BY, ids=IDS)
@pytest.mark.parametrize("stage", [Stage.INTAKE, Stage.MAKE])
def test_no_text_is_taken_at_any_stage(kind, stage):
    assert entry(kind, stage=stage, account=None).account is None


@pytest.mark.parametrize("kind", BY, ids=IDS)
def test_the_same_text_is_a_repeat_and_another_is_a_conflict(kind):
    kept = [entry(kind)]
    assert is_repeat(kept, entry(kind)) is True
    with pytest.raises(ConflictError):
        is_repeat(kept, entry(kind, account="Make had made something else"))
