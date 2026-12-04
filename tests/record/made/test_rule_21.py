"""Rule 21: a retry is safe. What Make made in one round is under one fixed name, so a retry finds
the entry kept, and a different candidate in the same round is the record's conflict."""

from dataclasses import replace
from datetime import timedelta

import pytest

from sds.orchestrator.entries import ConflictError
from tests.record.made.conftest import CANDIDATE, made_of


def test_rule_21_the_same_made_again_adds_nothing_and_the_first_time_stays(either, work):
    made = made_of(work)
    either.add(made)
    either.add(replace(made, at=made.at + timedelta(days=1)))
    assert either.entries(work) == (made,)
    assert either.entries(work)[0].at == made.at


@pytest.mark.parametrize(
    "candidate",
    [
        replace(CANDIDATE, commit="f" * 40),
        replace(CANDIDATE, statement=CANDIDATE.statement[:1]),
        # The fingerprint is the same, and the entry isn't: the record keeps the order given.
        replace(CANDIDATE, statement=tuple(reversed(CANDIDATE.statement))),
    ],
)
def test_rule_21_a_second_made_in_one_round_is_a_conflict(either, work, candidate):
    made = made_of(work)
    either.add(made)
    with pytest.raises(ConflictError):
        either.add(made_of(work, candidate))
    assert either.entries(work) == (made,)


def test_rule_21_each_round_has_its_own(either, work):
    first, second = made_of(work), made_of(work, replace(CANDIDATE, commit="f" * 40), round=2)
    either.add(first)
    either.add(second)
    assert either.entries(work) == (first, second)
