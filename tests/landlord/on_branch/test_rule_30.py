"""Rule 30, the branch check's part: the hosting's branch for an app and GitHub's compare are each
checked before they're used. A reply not of its contract raises `VendorFailed`, which the asks
answer as couldn't check, never as on the branch, and no reason holds the vendor's text."""

import json

import pytest

from sds.identity_and_secrets.outbound import NoAnswer, Reply
from sds.landlord.clients import Repository
from sds.landlord.coolify import Coolify
from sds.landlord.members_code import GitHubCode
from sds.landlord.vendors import AppBranch, VendorFailed
from tests.landlord.conftest import (
    COMMIT,
    OTHER_COMMIT,
    FakeSender,
    FakeTokens,
    Placed,
    json_reply,
    outbound,
)

MARKER = "zz-vendor-marker"
REPOSITORY = Repository("made-up-owner/a-web", 101)


def coolify(sender):
    return Coolify("coolify.example.test", Placed("made-up-coolify-token"), outbound(sender))


def application(**changed):
    given = {"uuid": "appuuida1", "git_repository": "made-up-owner/a-web", "git_branch": "main"}
    return json_reply(200, given | changed)


def test_rule_30_the_hostings_branch_is_read_from_the_one_application():
    sender = FakeSender(application())
    assert coolify(sender).app_branch("appuuida1") == AppBranch("made-up-owner/a-web", "main")
    [sent] = sender.sent
    assert (sent.method, sent.url) == (
        "GET",
        "https://coolify.example.test/api/v1/applications/appuuida1",
    )


@pytest.mark.parametrize(
    "reply",
    [
        application(git_branch=None),
        application(git_branch=""),
        application(git_branch=f"{MARKER}..main"),
        application(git_branch=f"{MARKER} main"),
        application(git_branch=7),
        application(git_repository=f"https://github.com/{MARKER}"),
        application(git_repository=None),
        json_reply(500, {"message": MARKER}),
        Reply(200, f"not json {MARKER}".encode()),
    ],
)
def test_rule_30_a_branch_reply_not_of_its_contract_fails(reply):
    with pytest.raises(VendorFailed) as failed:
        coolify(FakeSender(reply)).app_branch("appuuida1")
    assert MARKER not in str(failed.value)


def compare_reply(**changed):
    body = {"status": "behind", "merge_base_commit": {"sha": COMMIT}} | changed
    return Reply(200, json.dumps(body).encode())


@pytest.mark.parametrize(
    "reply",
    [
        compare_reply(status=MARKER),
        compare_reply(status=None),
        compare_reply(status=[MARKER]),
        compare_reply(merge_base_commit={"sha": OTHER_COMMIT}),
        compare_reply(status="identical", merge_base_commit={"sha": OTHER_COMMIT}),
        compare_reply(merge_base_commit=None),
        Reply(404, json.dumps({"message": MARKER}).encode()),
        Reply(500, json.dumps({"message": MARKER}).encode()),
        Reply(200, f"not json {MARKER}".encode()),
        Reply(200, json.dumps([MARKER]).encode()),
        NoAnswer(MARKER),
    ],
)
def test_rule_30_a_compare_not_of_its_contract_is_never_on_the_branch(reply):
    code = GitHubCode(FakeTokens(), outbound(FakeSender(reply)))
    with pytest.raises(VendorFailed) as failed:
        code.is_on_branch(REPOSITORY, "main", COMMIT)
    assert MARKER not in str(failed.value)


def test_rule_30_a_token_github_wont_give_is_never_on_the_branch():
    code = GitHubCode(FakeTokens(failing=True), outbound(FakeSender()))
    with pytest.raises(VendorFailed):
        code.is_on_branch(REPOSITORY, "main", COMMIT)
