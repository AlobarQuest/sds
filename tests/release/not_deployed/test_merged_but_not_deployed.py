"""A closed work's record says it was merged but not deployed when the Warden closed it at Release,
a reply to Release's write in that round put the candidate on the default branch, and Release has
no done line in the round (HQ decisions D-143, D-145, D-147)."""

import pytest

from sds.modules.github.write_answers import Why
from sds.orchestrator.entries import Moved, Outcome, StageLine
from sds.orchestrator.kind_of_work import Door
from sds.orchestrator.stages import Stage
from sds.orchestrator.this_round import TRIES, try_name
from sds.release.stage import PUT
from tests.orchestrator.conftest import START
from tests.release.conftest import ANSWERS, INSTANCE, WORK, AtRelease, first_entry, put_reply
from tests.release.not_deployed.conftest import closed, done_line, read, retried

MERGED = ("done", "already there")
REFUSED = [f"refused: {why.name}" for why in Why]


@pytest.mark.parametrize("answer", MERGED)
def test_a_merge_then_a_close_at_release_is_merged_but_not_deployed(answer):
    entries = AtRelease().reply(put_reply(ANSWERS[answer])).entries()
    assert read(closed(entries)) is True


@pytest.mark.parametrize("answer", MERGED)
def test_a_merge_answered_under_the_retried_name_counts(answer):
    entries = retried(ANSWERS[f"refused: {Why.GITHUB.name}"], ANSWERS[answer])
    assert read(closed(entries)) is True


def test_a_merge_before_the_wardens_retry_counts_with_no_reply_after_it():
    entries = retried(ANSWERS["done"], None, stuck=False)
    assert read(closed(entries)) is True


def test_a_merge_before_the_wardens_retry_counts_with_a_merge_after_it():
    entries = retried(ANSWERS["done"], ANSWERS["already there"], stuck=False)
    assert read(closed(entries)) is True


def test_a_close_with_no_reply_to_the_write_is_not():
    assert read(closed(AtRelease().entries())) is False


@pytest.mark.parametrize("answer", REFUSED)
def test_a_close_after_a_refused_merge_is_not(answer):
    entries = AtRelease().reply(put_reply(ANSWERS[answer])).entries()
    assert read(closed(entries)) is False


def test_a_refusal_after_the_wardens_retry_is_not():
    refused = ANSWERS[f"refused: {Why.GITHUB.name}"]
    assert read(closed(retried(refused, refused))) is False


def test_a_done_line_at_release_in_the_round_is_not():
    entries = AtRelease().reply(put_reply(ANSWERS["done"])).entries()
    assert read(closed((*entries, done_line()))) is False


def test_a_close_at_propose_is_not():
    at = {"work": WORK, "round": 1, "by": INSTANCE, "at": START}
    entries = (
        first_entry(Door.SOMEONE_ASKED),
        Moved(stage=Stage.INTAKE, **at),
        Moved(stage=Stage.PROPOSE, **at),
    )
    assert read(closed(entries, stage=Stage.PROPOSE)) is False


def test_a_work_not_closed_is_not():
    entries = AtRelease().reply(put_reply(ANSWERS["done"])).entries()
    assert read(entries) is False


def test_the_modules_own_couldnt_check_is_couldnt_check():
    entries = AtRelease().reply(put_reply(ANSWERS["couldn't check"])).entries()
    assert read(closed(entries)) is None


def test_the_modules_couldnt_check_in_every_try_is_couldnt_check():
    at_release = AtRelease()
    for number in range(1, TRIES + 1):
        at_release.reply(put_reply(ANSWERS["couldn't check"]), name=try_name(PUT, number))
    assert read(closed(at_release.entries())) is None


def test_a_merge_in_a_later_try_after_couldnt_check_counts():
    at_release = AtRelease().reply(put_reply(ANSWERS["couldn't check"]))
    at_release.reply(put_reply(ANSWERS["done"]), name=try_name(PUT, 2))
    assert read(closed(at_release.entries())) is True


def test_a_merge_then_a_close_at_release_moved_on_to_watch_and_report_is_still_merged():
    """The close moves the work to Watch and report, which deletes its branch and finishes (D-148).
    The record still says merged but not deployed."""
    entries = closed(AtRelease().reply(put_reply(ANSWERS["done"])).entries())
    at = {"work": WORK, "round": 1, "by": INSTANCE, "at": START}
    moved_on = (
        *entries,
        Moved(stage=Stage.WATCH_AND_REPORT, **at),
        StageLine(
            stage=Stage.WATCH_AND_REPORT, **at, outcome=Outcome.DONE, line="the branch was deleted"
        ),
    )
    assert read(moved_on) is True
