"""Rule 21, the GitHub station's part: each write asked again acts once. The station asks its
writer the same thing again, and the writer's own check before it writes finds the act already
done, so nothing is written twice."""

from sds.modules.github import branch_delete_call, put_call, revert_call, round_write_call
from sds.modules.github.branch_delete_answers import BranchDelete
from sds.modules.github.revert_answers import Revert
from sds.modules.github.round_write import RoundWrite
from sds.modules.github.write_answers import Put
from tests.modules.github.branch.conftest import BASE, COMMIT, HELLO, TREE, Round
from tests.modules.github.branch_delete.conftest import Delete
from tests.modules.github.revert.conftest import Revert as RevertMade
from tests.modules.github.round_write.conftest import ASKED, blobs
from tests.modules.github.station.conftest import MEMBER, github_call, writing
from tests.modules.github.writes.conftest import Write


def test_rule_21_a_put_asked_again_is_already_there_and_not_written_again(station, github):
    Write.ready(github, Write.CANDIDATE, Write.CANDIDATE)
    Write.on_write(github, Write.ref(Write.CANDIDATE))
    Write.on_ancestry(github, Write.CANDIDATE, Write.CANDIDATE, is_ancestor=True)
    asked = writing(put_call.ask(Write.CANDIDATE, Write.VERIFIED))
    first, second = station.call(asked), station.call(asked)
    answers = [
        put_call.read_reply(reply.data, Write.CANDIDATE, Write.VERIFIED)
        for reply in (first, second)
    ]
    assert [(each.answer, each.commit) for each in answers] == [
        (Put.DONE, Write.CANDIDATE),
        (Put.ALREADY_THERE, Write.CANDIDATE),
    ]
    assert len(Write.writes(github)) == 1
    assert second.acted_on == (MEMBER,)


def test_rule_21_a_rollback_asked_again_is_already_there_and_not_written_again(station, github):
    RevertMade.ready(github)
    rollback = RevertMade.ROLLBACK
    asked = writing(revert_call.ask(rollback.work, rollback.merged, rollback.before))
    first = station.call(asked)
    RevertMade.ready(github, RevertMade.REVERT)
    RevertMade.on_revert(github)
    written = len(RevertMade.writes(github))
    second = station.call(asked)
    answers = [revert_call.read_reply(reply.data, rollback).answer for reply in (first, second)]
    assert answers == [Revert.DONE, Revert.ALREADY_THERE]
    assert len(RevertMade.writes(github)) == written


def test_rule_21_a_branch_delete_asked_again_finds_the_branch_already_gone(station, github):
    branch = Delete.BRANCH
    asked = github_call(
        branch_delete_call.ask(branch, Delete.COMMIT), may_act_on=(branch,), may_delete=(branch,)
    )
    Delete.ready(github)
    first = station.call(asked)
    Delete.ready(github, Delete.errors("NOT_FOUND"))
    second = station.call(asked)
    answers = [
        branch_delete_call.read_reply(reply.data, branch, Delete.COMMIT).answer
        for reply in (first, second)
    ]
    assert answers == [BranchDelete.DELETED, BranchDelete.ALREADY_GONE]
    assert second.deleted == ()


def test_rule_21_a_rounds_write_asked_again_is_already_there(station, github, read_out):
    Round.ready(github)
    github.on(Round.BLOBS, *blobs(b"", HELLO, b"", HELLO))
    github.on(Round.REFS, Round.created(Round.ref(COMMIT)), Round.refused(422))
    Round.on_head(github, COMMIT, TREE, BASE)
    asked = writing(round_write_call.ask(ASKED))
    first, second = station.call(asked), station.call(asked)
    answers = [round_write_call.read_reply(reply.data, ASKED) for reply in (first, second)]
    assert [each.answer for each in answers] == [RoundWrite.WRITTEN, RoundWrite.ALREADY_THERE]
    assert answers[0].commit == answers[1].commit
    assert len(Round.ref_requests(github)) == 2
