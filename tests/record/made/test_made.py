"""The record keeps what Make made, and gives it back equal, on PostgreSQL and in memory."""

from dataclasses import replace

import pytest

from sds.make.candidate import Candidate
from sds.orchestrator.entries import MADE, Made
from sds.propose.what_it_may_touch import ItemKind
from sds.record.rows import entry_of, row_of
from sds.record.samples import every_kind
from tests.record.made.conftest import CANDIDATE, made_of

CANDIDATES = [
    CANDIDATE,
    replace(CANDIDATE, statement=()),
    Candidate(statement=((ItemKind.DATABASE, "app"),)),
]


@pytest.mark.parametrize("candidate", CANDIDATES)
def test_the_record_gives_back_an_equal_made(either, work, candidate):
    made = made_of(work, candidate)
    either.add(made)
    (kept,) = either.entries(work)
    assert type(kept) is Made
    assert kept == made
    assert kept.candidate.fingerprint() == candidate.fingerprint()


def test_its_body_is_the_candidates_content_and_its_name_is_the_fixed_one(work):
    row = row_of(made_of(work))
    assert row["name"] == MADE
    assert row["body"] == CANDIDATE.content()
    assert entry_of(row | {"number": 1}) == made_of(work)


def test_the_shared_samples_hold_one_made():
    (made,) = [entry for entry in every_kind("work") if type(entry) is Made]
    assert made.name == MADE
