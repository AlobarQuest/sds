"""HQ decision D-116: "too big" is the size limit, counted on the draft's list of what the change
may touch before any proposal version is built. Over it, the work comes to the Warden, called by a
module."""

import pytest

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import CaseForTheWarden
from sds.propose.draft import Drafted, Refusal, Refused, ToTheWarden
from sds.propose.size_limit import SIZE_LIMIT
from sds.propose.what_it_may_touch import ItemKind, WhatItMayTouch
from tests.propose.draft.conftest import LIMIT, items, read, reply

TOO_BIG = ToTheWarden(case=CaseForTheWarden.TOO_BIG, by=ActorKind.MODULE)


@pytest.mark.parametrize("count", [1, LIMIT - 1, LIMIT])
def test_up_to_the_limit_the_draft_goes_on(count):
    answer = read(reply(may_touch=items(count)))
    assert type(answer) is Drafted
    assert answer.version.may_touch.count == count


def test_over_the_limit_it_comes_to_the_warden_as_too_big_called_by_a_module():
    assert read(reply(may_touch=items(LIMIT + 1))) == TOO_BIG


@pytest.mark.parametrize(
    "unbuildable",
    [{"restatement": " "}, {"what_the_client_sees": ""}, {"follow_ups": ["a", "a"]}],
)
def test_over_the_limit_no_proposal_version_is_built(unbuildable):
    # Under the limit these parts are refused by the proposal version's own checks.
    assert read(reply(may_touch=items(LIMIT), **unbuildable)) == Refused(Refusal.NOT_A_PROPOSAL)
    assert read(reply(may_touch=items(LIMIT + 1), **unbuildable)) == TOO_BIG


def test_a_list_that_isnt_one_is_refused_and_never_counted():
    twice = items(LIMIT + 1) + items(1)
    assert read(reply(may_touch=twice)) == Refused(Refusal.NOT_A_PROPOSAL)


def test_the_limit_is_read_for_each_draft():
    text = reply(may_touch=items(5))
    assert read(text, limit=4) == TOO_BIG
    assert type(read(text, limit=5)) is Drafted


@pytest.mark.parametrize("count", [1, 2, 40])
def test_n_file_entries_count_n(count):
    files = tuple((ItemKind.FILE_PATH, f"app/page_{number}.py") for number in range(count))
    assert WhatItMayTouch(files).count == count


def test_a_list_with_a_folder_is_refused_never_counted():
    folders = [["a file path in the member", f"app/{number}/"] for number in range(LIMIT + 1)]
    assert read(reply(may_touch=folders)) == Refused(Refusal.WRONG_SHAPE)


def test_the_size_limits_meaning_names_no_folder():
    assert "folder" not in SIZE_LIMIT.meaning
