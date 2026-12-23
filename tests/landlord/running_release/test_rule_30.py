"""Rule 30: the list of approved releases and GitHub's commits arrive from outside, so each is
checked before it's used. One that isn't what was asked for is couldn't check, never passed."""

import json

import pytest

from sds.checks.release_list import LANDLORD, LARGEST_LIST
from sds.identity_and_secrets.https_sender import BodyTooLarge
from sds.identity_and_secrets.outbound import Reply
from sds.landlord.approved_releases import MOST_PAGES
from tests.landlord.conftest import json_reply, log_lines
from tests.landlord.running_release.conftest import (
    COMMITS,
    LANDLORDS,
    LIST_FILE,
    RAW,
    commit_of,
    entry,
    note_of,
)


@pytest.mark.parametrize(
    ("answer", "said"),
    [
        (OSError("made-up-marker"), "OSError"),
        (BodyTooLarge("made-up-marker"), "BodyTooLarge"),
        (Reply(404, b"made-up-marker"), "404"),
        (Reply(302, b"", "https://made-up-marker.example.test/"), "302"),
        (Reply(200, b""), "has no entry"),
        (Reply(200, b"# made-up-marker\n"), "has no entry"),
        (Reply(200, b"\xff made-up-marker"), "isn't TOML"),
        (Reply(200, b"<html>made-up-marker</html>"), "isn't TOML"),
        (Reply(200, b'[made]\nup = "made-up-marker"'), "something besides"),
        (Reply(200, entry(1).replace("sha256:", "made-up-marker:").encode()), "registry digest"),
        (Reply(200, entry(1).replace(commit_of(1), "made-up-marker").encode()), "commit id"),
    ],
)
def test_rule_30_a_list_that_isnt_one_is_couldnt_check_and_its_text_is_never_said(
    world, capfd, answer, said
):
    capfd.readouterr()
    before = note_of(world)
    world.outside.answers[RAW] = answer
    assert world.beat() is None
    lines = log_lines(capfd.readouterr())
    assert lines[0]["answer"] == "couldn't check" and said in lines[0]["reason"]
    assert "made-up-marker" not in json.dumps(lines)
    assert note_of(world) == before


def test_rule_30_the_list_is_read_with_a_cap_and_no_credential(world):
    assert world.outside.caps[RAW] == LARGEST_LIST
    asked = [each for each in world.outside.sent if "github" in each.url]
    assert {each.url.split("?")[0] for each in asked} == {RAW, COMMITS}
    assert not any("authorization" in map(str.lower, each.headers) for each in asked)


def test_rule_30_a_list_with_fewer_releases_than_it_had_is_couldnt_check(world):
    world.outside.listed = entry(1) + entry(1)
    assert world.beat() == ("", "")
    world.outside.listed = entry(1)
    assert world.beat() is None
    world.outside.listed = entry(1) + entry(1)
    assert world.beat() == ("", "")


@pytest.mark.parametrize("now", [entry(2), entry(2) + entry(3)])
def test_rule_30_a_list_whose_last_release_was_replaced_starts_no_new_count(world, capfd, now):
    world.runs(LANDLORDS, 7, LANDLORD)
    world.beat()
    before = note_of(world)
    world.outside.listed = now
    capfd.readouterr()
    assert world.beat(25) is None
    assert "has lost an entry" in log_lines(capfd.readouterr())[0]["reason"]
    assert note_of(world) == before


@pytest.mark.parametrize(
    "answer",
    [
        Reply(403, b""),
        Reply(200, b"{}"),
        json_reply(200, [1]),
        json_reply(200, [{"sha": commit_of(9)}]),
        json_reply(200, [{"sha": "main", "parents": []}]),
        json_reply(200, [{"sha": commit_of(9), "parents": [{"sha": "made-up"}]}]),
        json_reply(200, [{"sha": commit_of(9), "parents": [1]}]),
        json_reply(200, [{"sha": commit_of(9), "parents": []}] * 101),
        json_reply(200, []),
        json_reply(200, [{"sha": commit_of(9), "parents": [{"sha": commit_of(9)}]}]),
        json_reply(
            200,
            [
                {"sha": commit_of(9), "parents": [{"sha": commit_of(8)}]},
                {"sha": commit_of(8), "parents": [{"sha": commit_of(9)}]},
            ],
        ),
    ],
)
def test_rule_30_commits_that_arent_githubs_contract_are_never_a_count(world, answer):
    world.outside.answers[COMMITS] = answer
    signal, body = world.beat(24 * 7)
    assert signal == "" and "weren't counted: " in body


@pytest.mark.parametrize("given", [{}, {"sha": commit_of(8), "files": []}, {"files": 1}])
def test_rule_30_a_commit_that_isnt_the_one_asked_is_never_left_out(world, given):
    world.outside.merged.insert(0, (commit_of(9), [LIST_FILE]))
    world.outside.answers[f"{COMMITS}/{commit_of(9)}"] = json_reply(200, given)
    assert "weren't counted: " in world.beat(24 * 7)[1]


def test_rule_30_the_commits_are_read_a_page_at_a_time_up_to_the_most(world):
    many = [(commit_of(1000 + each), ["a"]) for each in range(250)]
    world.outside.merged = [*many, *world.outside.merged]
    assert world.beat(24 * 7)[1].startswith("250 merges")
    world.outside.merged = [(commit_of(5000 + n), ["a"]) for n in range(100 * MOST_PAGES + 1)]
    world.outside.sent.clear()
    assert "weren't counted: " in world.beat(24 * 7)[1]
    assert sum(each.url.startswith(COMMITS) for each in world.outside.sent) == MOST_PAGES
