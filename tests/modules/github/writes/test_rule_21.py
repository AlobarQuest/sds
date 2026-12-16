"""Rule 21, the GitHub writer's part: running the write again does no harm.

The write is sent at most once. An unknown outcome is settled by reading the branch, never by
sending again, and a call after the write took answers already there and sends nothing.
"""

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.write_answers import Put


@pytest.mark.parametrize("failure", [TimeoutError("timed out"), ConnectionResetError("reset")])
def test_rule_21_no_answer_is_settled_by_reading_and_never_sent_again(
    writer_failing_writes, github, write, failure
):
    write.ready(github, write.CANDIDATE)
    writer = writer_failing_writes(failure)
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.DONE
    assert answer.commit == write.CANDIDATE
    assert len(write.writes(github)) == 1
    assert write.read_after_the_write(github)


def test_rule_21_no_answer_and_a_branch_still_at_the_verified_commit_is_couldnt_check(
    writer_failing_writes, github, write
):
    write.ready(github)
    answer = writer_failing_writes(TimeoutError("timed out")).put_on_default_branch(
        write.CANDIDATE, write.VERIFIED, write.HEAD
    )
    assert answer.answer is Put.COULDNT_CHECK
    assert "TimeoutError" in answer.reason
    assert len(write.writes(github)) == 1


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_rule_21_a_server_error_after_sending_is_unknown_until_a_read_settles_it(
    writer, github, write, status
):
    write.ready(github)
    write.on_write(github, Reply(status, b""))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.COULDNT_CHECK
    assert str(status) in answer.reason
    assert len(write.writes(github)) == 1
    assert write.read_after_the_write(github)


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_rule_21_a_server_error_after_a_write_that_took_is_done(writer, github, write, status):
    write.ready(github, write.CANDIDATE)
    write.on_write(github, Reply(status, b""))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.DONE
    assert answer.commit == write.CANDIDATE
    assert len(write.writes(github)) == 1


def test_rule_21_a_second_call_after_the_write_took_is_already_there_and_sends_nothing(
    writer, github, write
):
    write.ready(github, write.CANDIDATE)
    write.on_write(github, write.ref(write.CANDIDATE))
    first = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    second = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert first.answer is Put.DONE
    assert second.answer is Put.ALREADY_THERE
    assert second.commit == write.CANDIDATE
    assert len(write.writes(github)) == 1


def test_rule_21_a_branch_already_past_the_candidate_is_already_there(writer, github, write):
    write.on_default_branch(github)
    write.on_tip(github, write.ELSEWHERE)
    write.on_ancestry(github, write.CANDIDATE, write.ELSEWHERE, is_ancestor=True)
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.ALREADY_THERE
    assert answer.commit == write.ELSEWHERE
    assert write.writes(github) == []


def test_rule_21_an_unknown_outcome_the_read_doesnt_settle_is_couldnt_check(writer, github, write):
    write.ready(github, write.ELSEWHERE)
    write.on_write(github, Reply(502, b""))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.COULDNT_CHECK
    assert len(write.writes(github)) == 1
