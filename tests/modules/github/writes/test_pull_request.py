"""The write for a default branch that requires a pull request: the rule is read first; a branch
with no rule against a pull request that's behind it is refused with nothing sent; otherwise the
round's branch is merged through a pull request with a merge commit, and the answer gives both
trees."""

import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.write_answers import Put, Why

MERGE = "d" * 40
TREE = "e" * 40
OTHER_TREE = "f" * 40
NUMBER = 7


class Protected:
    """GitHub for a default branch that requires a pull request, refusing one that's behind it
    unless `strict` is false, with the round's branch's pull requests as `listed` gives them."""

    def __init__(self, github, write, *, strict=True, listed=()):
        self.github = github
        self.write = write
        self.repo = write.REPO
        write.on_default_branch(github, protected=True)
        protection = {
            "required_status_checks": {"strict": strict, "contexts": ["tests"]},
            "required_pull_request_reviews": {"required_approving_review_count": 0},
        }
        github.on(f"{self.repo}/branches/{write.BRANCH}/protection", protection)
        self.on_listed(*listed)
        write.on_tip(github, write.VERIFIED, write.VERIFIED)
        write.on_ancestry(github, write.CANDIDATE, write.VERIFIED, is_ancestor=False)
        write.on_ancestry(github, write.VERIFIED, write.CANDIDATE, is_ancestor=True)
        self.on_tree(MERGE, TREE)
        self.on_tree(write.CANDIDATE, TREE)

    def pull(self, state="open", merged=False, head=None):
        return {
            "number": NUMBER,
            "state": state,
            "merged_at": "2026-12-15T00:00:00Z" if merged else None,
            "merge_commit_sha": MERGE if merged else None,
            "head": {"ref": self.write.HEAD, "sha": head or self.write.CANDIDATE},
            "base": {"ref": self.write.BRANCH},
        }

    def on_listed(self, *pulls):
        query = {
            "head": f"example-owner:{self.write.HEAD}",
            "base": self.write.BRANCH,
            "state": "all",
            "per_page": 100,
        }
        self.github.on(f"{self.repo}/pulls", Reply(200, json.dumps(list(pulls)).encode()), **query)

    def on_open(self):
        opened = {"number": NUMBER, "head": {"ref": self.write.HEAD, "sha": self.write.CANDIDATE}}
        self.github.on(f"{self.repo}/pulls", Reply(201, json.dumps(opened).encode()))

    def on_merge(self, *replies):
        self.github.on(f"{self.repo}/pulls/{NUMBER}/merge", *replies)

    def on_pull(self, merged=False, head=None):
        body = {
            "number": NUMBER,
            "state": "closed" if merged else "open",
            "merged": merged,
            "head": {"sha": head or self.write.CANDIDATE},
            "merge_commit_sha": MERGE if merged else None,
        }
        self.github.on(f"{self.repo}/pulls/{NUMBER}", body)

    def on_tree(self, commit, tree):
        self.github.on(
            f"{self.repo}/commits/{commit}", {"sha": commit, "commit": {"tree": {"sha": tree}}}
        )

    def writes(self):
        return [(sent.method, sent.path) for sent in self.github.sent if sent.method != "GET"]


MERGED_REPLY = Reply(200, json.dumps({"sha": MERGE, "merged": True, "message": "ok"}).encode())


def put(writer, write):
    return writer.put_on_default_branch(write.CANDIDATE, write.VERIFIED, write.HEAD)


def test_with_no_pull_request_open_it_opens_one_and_merges_it_with_a_merge_commit(
    writer, github, write
):
    protected = Protected(github, write)
    protected.on_open()
    protected.on_merge(MERGED_REPLY)
    answer = put(writer, write)
    assert (answer.answer, answer.commit) == (Put.MERGED, MERGE)
    assert (answer.tree, answer.candidate_tree) == (TREE, TREE)
    assert protected.writes() == [
        ("POST", f"{write.REPO}/pulls"),
        ("PUT", f"{write.REPO}/pulls/{NUMBER}/merge"),
    ]
    opened, merged = [sent for sent in github.sent if sent.method != "GET"]
    assert json.loads(opened.body or b"")["head"] == write.HEAD
    assert json.loads(opened.body or b"")["base"] == write.BRANCH
    assert json.loads(merged.body or b"") == {"merge_method": "merge", "sha": write.CANDIDATE}


def test_an_open_pull_request_from_the_rounds_branch_is_merged_not_opened_again(
    writer, github, write
):
    protected = Protected(github, write)
    protected.on_listed(protected.pull())
    protected.on_merge(MERGED_REPLY)
    assert put(writer, write).answer is Put.MERGED
    assert protected.writes() == [("PUT", f"{write.REPO}/pulls/{NUMBER}/merge")]


def test_rule_21_a_pull_request_that_merged_is_merged_again_with_nothing_sent(
    writer, github, write
):
    protected = Protected(github, write)
    protected.on_listed(protected.pull(state="closed", merged=True))
    answer = put(writer, write)
    assert (answer.answer, answer.commit, answer.tree) == (Put.MERGED, MERGE, TREE)
    assert protected.writes() == []


def test_a_merged_pull_request_with_another_head_isnt_taken_as_the_candidates_merge(
    writer, github, write
):
    protected = Protected(github, write)
    protected.on_listed(protected.pull(state="closed", merged=True, head="c" * 40))
    protected.on_open()
    protected.on_merge(MERGED_REPLY)
    assert put(writer, write).answer is Put.MERGED
    assert protected.writes() == [
        ("POST", f"{write.REPO}/pulls"),
        ("PUT", f"{write.REPO}/pulls/{NUMBER}/merge"),
    ]


def test_the_merge_commits_tree_is_given_as_github_reads_it(writer, github, write):
    protected = Protected(github, write)
    protected.on_listed(protected.pull())
    protected.on_merge(MERGED_REPLY)
    protected.on_tree(MERGE, OTHER_TREE)
    answer = put(writer, write)
    assert (answer.tree, answer.candidate_tree) == (OTHER_TREE, TREE)


def test_a_branch_with_no_rule_against_a_pull_request_behind_it_is_refused_with_nothing_sent(
    writer, github, write
):
    protected = Protected(github, write, strict=False)
    answer = put(writer, write)
    assert (answer.answer, answer.why) == (Put.REFUSED, Why.NO_BEHIND_RULE)
    assert protected.writes() == []


def test_a_protection_that_cant_be_read_is_couldnt_check_with_nothing_sent(writer, github, write):
    protected = Protected(github, write)
    github.on(f"{write.REPO}/branches/{write.BRANCH}/protection", Reply(404, b"{}"))
    assert put(writer, write).answer is Put.COULDNT_CHECK
    assert protected.writes() == []


def test_a_default_branch_off_the_verified_commit_is_refused_as_moved_before_any_write(
    writer, github, write
):
    protected = Protected(github, write)
    write.on_tip(github, write.ELSEWHERE)
    write.on_ancestry(github, write.CANDIDATE, write.ELSEWHERE, is_ancestor=False)
    answer = put(writer, write)
    assert (answer.answer, answer.why) == (Put.REFUSED, Why.BRANCH_MOVED)
    assert protected.writes() == []


@pytest.mark.parametrize("status", [405, 409])
def test_a_refused_merge_with_the_default_branch_moved_is_refused_as_moved(
    writer, github, write, status
):
    protected = Protected(github, write)
    protected.on_listed(protected.pull())
    write.on_tip(github, write.VERIFIED, write.ELSEWHERE)
    protected.on_merge(Reply(status, b'{"message": "Base branch was modified"}'))
    protected.on_pull()
    answer = put(writer, write)
    assert (answer.answer, answer.why, answer.githubs_reason) == (
        Put.REFUSED,
        Why.BRANCH_MOVED,
        None,
    )


def test_a_refused_merge_with_the_rounds_branch_moved_is_refused_as_moved(writer, github, write):
    protected = Protected(github, write)
    protected.on_listed(protected.pull())
    protected.on_merge(Reply(409, b'{"message": "Head branch was modified"}'))
    protected.on_pull(head=write.ELSEWHERE)
    assert put(writer, write).why is Why.BRANCH_MOVED


def test_any_other_refused_merge_is_githubs_own_with_its_reason(writer, github, write):
    protected = Protected(github, write)
    protected.on_listed(protected.pull())
    protected.on_merge(Reply(405, b'{"message": "Merge commits are not allowed"}'))
    protected.on_pull()
    answer = put(writer, write)
    assert (answer.answer, answer.why) == (Put.REFUSED, Why.GITHUB)
    assert answer.githubs_reason == "Merge commits are not allowed"


def test_a_merge_with_no_answer_is_settled_by_reading_the_pull_request(
    writer_failing_writes, github, write
):
    protected = Protected(github, write)
    protected.on_listed(protected.pull())
    protected.on_merge(MERGED_REPLY)
    protected.on_pull(merged=True)
    answer = writer_failing_writes(TimeoutError("timed out")).put_on_default_branch(
        write.CANDIDATE, write.VERIFIED, write.HEAD
    )
    assert (answer.answer, answer.commit) == (Put.MERGED, MERGE)


def test_a_merge_with_no_answer_and_no_merge_read_is_couldnt_check(
    writer_failing_writes, github, write
):
    protected = Protected(github, write)
    protected.on_listed(protected.pull())
    protected.on_pull()
    answer = writer_failing_writes(TimeoutError("timed out")).put_on_default_branch(
        write.CANDIDATE, write.VERIFIED, write.HEAD
    )
    assert answer.answer is Put.COULDNT_CHECK
    assert "wasn't sent again" in answer.reason


def test_rule_23_no_reason_holds_the_token(writer, github, write, made):
    protected = Protected(github, write)
    protected.on_listed(protected.pull())
    protected.on_merge(Reply(405, json.dumps({"message": f"bad {made.TOKEN}"}).encode()))
    protected.on_pull()
    answer = put(writer, write)
    assert made.TOKEN not in answer.reason
    assert answer.githubs_reason is None
