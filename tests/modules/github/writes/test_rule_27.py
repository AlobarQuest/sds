"""Rule 27, the GitHub writer's part: what lands on the default branch is the candidate itself.

The write sets the branch's ref to the candidate's commit, fast-forward only, so what lands is the
commit Verify checked, matched by its fingerprint (its SHA). It refuses, and sends nothing that
changes the branch, when the default branch isn't at the commit Verify saw or the candidate isn't
built on it.
"""

import json

from sds.modules.github.write_answers import Put, Why


def test_rule_27_the_write_sets_the_branch_to_the_candidate_itself_fast_forward_only(
    writer, github, write
):
    write.ready(github)
    write.on_write(github, write.ref(write.CANDIDATE))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.DONE
    assert answer.commit == write.CANDIDATE
    [sent] = write.writes(github)
    assert (sent.method, sent.path) == ("PATCH", write.WRITE_REF)
    assert json.loads(sent.body) == {"sha": write.CANDIDATE, "force": False}


def test_rule_27_a_moved_default_branch_is_refused_and_nothing_is_written(writer, github, write):
    write.on_default_branch(github)
    write.on_tip(github, write.ELSEWHERE)
    write.on_ancestry(github, write.CANDIDATE, write.ELSEWHERE, is_ancestor=False)
    # Were the moved branch not refused, GitHub here would take the write.
    write.on_ancestry(github, write.VERIFIED, write.CANDIDATE, is_ancestor=True)
    write.on_ancestry(github, write.ELSEWHERE, write.CANDIDATE, is_ancestor=True)
    write.on_write(github, write.ref(write.CANDIDATE))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.REFUSED
    assert answer.why is Why.BRANCH_MOVED
    assert write.writes(github) == []


def test_rule_27_a_candidate_not_built_on_the_verified_commit_is_refused_and_nothing_is_written(
    writer, github, write
):
    write.on_default_branch(github)
    write.on_tip(github, write.VERIFIED)
    write.on_ancestry(github, write.CANDIDATE, write.VERIFIED, is_ancestor=False)
    write.on_ancestry(github, write.VERIFIED, write.CANDIDATE, is_ancestor=False)
    write.on_write(github, write.ref(write.CANDIDATE))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.REFUSED
    assert answer.why is Why.CANDIDATE
    assert write.writes(github) == []


def test_rule_27_a_reply_naming_another_commit_is_never_done(writer, github, write):
    write.ready(github)
    write.on_write(github, write.ref(write.ELSEWHERE))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.COULDNT_CHECK
    assert len(write.writes(github)) == 1


def test_rule_27_a_branch_that_moved_while_the_write_was_sent_is_refused(writer, github, write):
    write.ready(github, write.ELSEWHERE)
    write.on_ancestry(github, write.CANDIDATE, write.ELSEWHERE, is_ancestor=False)
    write.on_write(github, write.refused(422))
    answer = writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert answer.answer is Put.REFUSED
    assert answer.why is Why.BRANCH_MOVED
    assert len(write.writes(github)) == 1


def test_rule_27_the_write_never_merges_a_pull_request(writer, github, write):
    write.ready(github)
    write.on_write(github, write.ref(write.CANDIDATE))
    writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)
    assert not any("/pulls" in path or "/merges" in path for _, path in write.methods(github))
