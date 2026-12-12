"""`failing_before_the_merge`: from the record alone, whether the app failed the health read
Release asked last before the write that merged. True is failed by the module itself, False is
passed, and None is couldn't check, never false."""

import pytest

from sds.modules.github.files_changed_call import MODULE as GITHUB
from sds.modules.github.write_answers import Put, PutAnswer, Why
from sds.modules.health import call as health
from sds.modules.running_commit import call as running_commit
from sds.orchestrator.calls import Reply
from sds.release.failing_before import failing_before_the_merge
from sds.release.health_before import HEALTH
from sds.release.stage import PUT
from tests.release.conftest import ANSWERS, CLIENT, MODULE_ACTOR, WORK
from tests.release.health_before.conftest import (
    COULDNT,
    FAILED,
    HOST,
    PASSED,
    Before,
    health_call,
    health_reply,
    retried,
    tried,
    write_call,
    write_reply,
)

DONE = ANSWERS["done"]
ALREADY_THERE = ANSWERS["already there"]
COULDNT_WRITE = PutAnswer("made-up", Put.COULDNT_CHECK, reason="made-up")
GITHUBS_OWN = PutAnswer("made-up", Put.REFUSED, why=Why.GITHUB, reason=Why.GITHUB.value)


def read(before, round=1):
    return failing_before_the_merge(before.entries(), WORK, round)


@pytest.mark.parametrize("landed", [DONE, ALREADY_THERE], ids=["done", "already there"])
def test_a_failed_read_before_the_merge_is_true(landed):
    assert read(Before().health(FAILED).write(landed)) is True


def test_a_passed_read_before_the_merge_is_false():
    assert read(Before().health(PASSED).write(DONE)) is False


NONE = {
    "no write yet": Before().health(FAILED),
    "a write that couldn't check": Before().health(FAILED).write(COULDNT_WRITE),
    "a write GitHub refused": Before().health(FAILED).write(GITHUBS_OWN),
    "no health read before the write": Before(part=None).write(DONE),
    "a health read with no reply": Before().call(health_call()).write(DONE),
    "a person's reply": Before()
    .call(health_call(), health_reply(FAILED, by=CLIENT), stood_in_for=health.MODULE)
    .write(DONE),
    "a reply that can't be read": Before()
    .call(health_call(), Reply(by=MODULE_ACTOR, data="failed"))
    .write(DONE),
    "a reply about another host": Before()
    .call(health_call(), health_reply(FAILED, host=f"other.{HOST}"))
    .write(DONE),
    "the module couldn't check": Before().health(COULDNT).write(DONE),
}


@pytest.mark.parametrize("before", NONE.values(), ids=NONE.keys())
def test_each_case_it_cant_judge_is_none(before):
    assert read(before) is None


def test_another_rounds_record_is_none():
    assert read(Before().health(FAILED).write(DONE), round=2) is None


def test_the_reads_last_try_counts():
    before = Before().health(COULDNT).health(FAILED, name=tried(HEALTH, 2)).write(DONE)
    assert read(before) is True
    before = Before().health(FAILED).health(PASSED, name=tried(HEALTH, 2)).write(DONE)
    assert read(before) is False


def test_after_the_wardens_retry_the_read_before_the_write_that_merged_counts():
    before = (
        Before()
        .health(PASSED)
        .write(GITHUBS_OWN)
        .retry(PUT)
        .health(FAILED, name=retried(HEALTH, 1))
        .write(DONE, name=retried(PUT, 1))
    )
    assert read(before) is True


def test_a_read_after_the_merge_already_landed_never_counts():
    """The merge landed before the retry; the read the retry asked is of the app after it."""
    before = (
        Before()
        .health(PASSED)
        .write(DONE)
        .retry(PUT)
        .health(FAILED, name=retried(HEALTH, 1))
        .write(ALREADY_THERE, name=retried(PUT, 1))
    )
    assert read(before) is False


def test_a_reply_from_another_module_is_never_true():
    another = health_call(module=running_commit.MODULE)
    assert read(Before().call(another, health_reply(FAILED)).write(DONE)) is None


def test_a_persons_reply_to_the_write_is_no_merge():
    write = Reply(by=CLIENT, data=write_reply(DONE).data)
    before = Before().health(FAILED).call(write_call(), write, stood_in_for=GITHUB)
    assert read(before) is None
