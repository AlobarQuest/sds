"""The record keeps a launch left at Make, and gives it back equal, on PostgreSQL and in memory. Its
body is why, in SDS's own fixed words, and it's taken only at Make."""

import pytest

from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import LaunchLeft, WhyLeft
from sds.orchestrator.stages import Stage
from sds.record.errors import UnreadableEntryError
from sds.record.rows import entry_of, row_of
from sds.record.samples import WEST, every_kind
from tests.record.launch_left.conftest import left_of


@pytest.mark.parametrize("why", list(WhyLeft))
def test_the_record_gives_back_an_equal_launch_left(either, work, why):
    left = left_of(work, why)
    either.add(left)
    (kept,) = either.entries(work)
    assert type(kept) is LaunchLeft
    assert kept == left
    assert kept.why is why


@pytest.mark.parametrize("why", list(WhyLeft))
def test_its_body_is_why_in_fixed_words_and_it_has_no_name(work, why):
    row = row_of(left_of(work, why))
    assert (row["name"], row["body"]) == ("", {"why": why.value})
    assert entry_of(row | {"number": 1}) == left_of(work, why)


def test_a_body_with_words_that_arent_why_cant_be_read(work):
    row = row_of(left_of(work)) | {"number": 1, "body": {"why": "the landlord said so"}}
    with pytest.raises(UnreadableEntryError):
        entry_of(row)


@pytest.mark.parametrize("stage", [stage for stage in Stage if stage is not Stage.MAKE])
def test_a_launch_is_left_only_at_make(work, stage):
    with pytest.raises(ValueError, match="only at Make"):
        LaunchLeft(
            work=work,
            stage=stage,
            round=1,
            by=Actor(ActorKind.INSTANCE, "i"),
            at=WEST,
            why=WhyLeft.REFUSED,
        )


@pytest.mark.parametrize("why", ["refused", None, 1])
def test_a_launch_left_says_why_as_one_of_the_two(work, why):
    with pytest.raises(ValueError, match="refused, or couldn't check"):
        left_of(work, why)


def test_the_shared_samples_hold_one_launch_left():
    (left,) = [entry for entry in every_kind("work") if type(entry) is LaunchLeft]
    assert (left.stage, left.by.kind) == (Stage.MAKE, ActorKind.INSTANCE)
