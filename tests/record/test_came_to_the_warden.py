"""The record keeps the entry that says a request came to the Warden, and reads back only one at
Propose with one of the three cases."""

from dataclasses import replace

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import CameToTheWarden, CaseForTheWarden, ConflictError
from sds.orchestrator.stages import Stage
from sds.record.errors import SecretInEntryError, UnreadableEntryError
from sds.record.rows import entry_of, is_same_entry, row_of
from sds.record.samples import MODEL, MODULE, NOON
from sds.record.secret_samples import SECRET_SAMPLES
from tests.orchestrator.conftest import InMemoryRecord


def _came(work, case=CaseForTheWarden.TOO_BIG, by=MODEL):
    return CameToTheWarden(work=work, stage=Stage.PROPOSE, round=1, by=by, at=NOON, case=case)


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def either(request):
    if request.param == "in memory":
        return InMemoryRecord()
    return request.getfixturevalue("record")


@pytest.mark.parametrize("by", [MODEL, MODULE])
@pytest.mark.parametrize("case", CaseForTheWarden)
def test_each_case_by_either_caller_comes_back_whole(work, case, by):
    entry = _came(work, case, by)
    assert is_same_entry(entry_of(row_of(entry) | {"number": 1}), entry)


def test_its_row_holds_the_case_and_nothing_more(work):
    assert row_of(_came(work))["body"] == {"case": "too big"}


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.PROPOSE])
def test_a_row_at_another_stage_cant_be_read(work, stage):
    row = row_of(_came(work)) | {"stage": stage.value, "number": 1}
    with pytest.raises(UnreadableEntryError):
        entry_of(row)


def test_a_row_with_a_case_that_isnt_one_of_three_cant_be_read_and_isnt_repeated(work):
    row = row_of(_came(work)) | {"body": {"case": "a secret-ish case"}, "number": 1}
    with pytest.raises(UnreadableEntryError) as refused:
        entry_of(row)
    assert "secret-ish" not in str(refused.value)


def test_the_same_entry_again_adds_nothing(either, work):
    entry = _came(work)
    either.add(entry)
    either.add(replace(entry, at=NOON.replace(hour=13)))
    assert list(either.entries(work)) == [entry]


@pytest.mark.parametrize(
    "other", [{"case": CaseForTheWarden.NOT_OFFERED}, {"by": MODULE}], ids=["case", "caller"]
)
def test_another_in_the_same_place_is_a_conflict(either, work, other):
    entry = _came(work)
    either.add(entry)
    with pytest.raises(ConflictError):
        either.add(replace(entry, **other))
    assert list(either.entries(work)) == [entry]


@pytest.mark.parametrize(
    ("kind", "value"), SECRET_SAMPLES, ids=[kind for kind, _ in SECRET_SAMPLES]
)
def test_a_caller_named_with_a_secrets_shape_is_refused_and_not_repeated(either, work, kind, value):
    """The caller's name goes into the Warden's alert, so the record keeps none with a secret's
    shape (rule 23)."""
    with pytest.raises(SecretInEntryError) as refused:
        either.add(_came(work, by=Actor(ActorKind.MODEL, f"model {value}")))
    assert kind in str(refused.value)
    assert value not in str(refused.value)
    assert list(either.entries(work)) == []
