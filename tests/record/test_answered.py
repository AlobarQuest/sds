"""The record keeps the client's answer to a proposal version in an `Answered` entry, under the
version's number, with the fingerprint it answered and its reason, if it has one."""

from dataclasses import replace

import pytest

from sds.orchestrator.entries import Answer, Answered, ConflictError
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.record.errors import UnreadableEntryError
from sds.record.rows import entry_of, row_of
from sds.record.samples import CLIENT, NOON, VERSION, VERSION_2
from tests.orchestrator.conftest import InMemoryRecord


def _answered(work, number=1, **changed):
    values = {
        "work": work,
        "stage": Stage.DECIDE,
        "round": 1,
        "by": CLIENT,
        "at": NOON,
        "number": number,
        "fingerprint": fingerprint(VERSION),
        "answer": Answer.APPROVE,
    }
    return Answered(**(values | changed))


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def either(request):
    if request.param == "in memory":
        return InMemoryRecord()
    return request.getfixturevalue("record")


@pytest.mark.parametrize("reason", [None, 'not now: "é", \U0001f600, and a second\nline'])
def test_its_row_holds_the_fingerprint_the_answer_and_the_reason(database, record, work, reason):
    entry = _answered(work, 3, answer=Answer.REFUSE, reason=reason)
    record.add(entry)
    [(name, body)] = database.rows(work, "name, body")
    assert name == "3"
    assert body == {
        "fingerprint": fingerprint(VERSION).sha256,
        "answer": "refuse",
        "reason": reason,
    }
    assert list(record.entries(work)) == [entry]


def test_a_different_answer_to_the_same_number_is_a_conflict(either, work):
    entry = _answered(work)
    either.add(entry)
    with pytest.raises(ConflictError):
        either.add(replace(entry, fingerprint=fingerprint(VERSION_2)))
    assert list(either.entries(work)) == [entry]


@pytest.mark.parametrize("number", [0, -1, "1", 1.0, True, None])
def test_its_number_is_a_whole_number_from_1(work, number):
    with pytest.raises(ValueError, match="number"):
        _answered(work, number)


@pytest.mark.parametrize("value", [None, "sha256:" + "a" * 64, fingerprint(VERSION).sha256])
def test_it_holds_a_fingerprint(work, value):
    with pytest.raises(ValueError, match="fingerprint"):
        _answered(work, fingerprint=value)


@pytest.mark.parametrize("value", [None, "approve", True])
def test_its_answer_is_approve_or_refuse(work, value):
    with pytest.raises(ValueError, match="approve or refuse"):
        _answered(work, answer=value)


@pytest.mark.parametrize("reason", ["", "  \n", 7])
def test_its_reason_is_text_or_none(work, reason):
    with pytest.raises(ValueError, match="reason"):
        _answered(work, reason=reason)


@pytest.mark.parametrize(
    "body",
    [
        {"fingerprint": "secret-ish", "answer": "approve", "reason": None},
        {"fingerprint": fingerprint(VERSION).sha256, "answer": "secret-ish", "reason": None},
        {"fingerprint": fingerprint(VERSION).sha256, "answer": "approve"},
        {"fingerprint": fingerprint(VERSION).sha256, "answer": "approve", "reason": 7},
    ],
)
def test_a_row_it_cant_read_is_refused_and_isnt_repeated(work, body):
    row = row_of(_answered(work)) | {"body": body, "number": 1}
    with pytest.raises(UnreadableEntryError) as refused:
        entry_of(row)
    assert "secret-ish" not in str(refused.value)
