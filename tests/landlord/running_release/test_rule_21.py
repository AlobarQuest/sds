"""Rule 21: a part never stays behind the approved release silently. It's failed once that has
lasted past its limit, over a restart too, and a send that fails is sent again."""

import json
from datetime import timedelta

import pytest

from sds.checks.release_list import INSTANCE, LANDLORD
from sds.identity_and_secrets.outbound import Reply
from tests.landlord.conftest import log_lines
from tests.landlord.running_release.conftest import (
    LANDLORDS,
    commit_of,
    entry,
    note_of,
)

COUNTED = "merges since the approved release"


def test_rule_21_a_part_behind_fails_past_its_limit_and_not_before(world):
    world.runs(LANDLORDS, 7, LANDLORD)
    assert world.beat() == ("", "")
    assert world.beat(24) == ("", "")
    assert world.beat(1)[0] == "fail"


def test_rule_21_the_limit_is_the_settings(world):
    world.restart(limit=timedelta(hours=2))
    world.runs(LANDLORDS, 7, LANDLORD)
    assert world.beat() == ("", "")
    assert world.beat(3)[0] == "fail"


def test_rule_21_a_restart_doesnt_start_the_count_again(world):
    world.runs(LANDLORDS, 7, LANDLORD)
    world.beat()
    world.restart()
    assert world.beat(23) == ("", "")
    world.restart()
    assert world.beat(2)[0] == "fail"


def test_rule_21_nor_does_another_wrong_release_or_a_container_missing_for_a_while(world):
    world.runs("client-a-instance", 7, INSTANCE)
    world.beat()
    del world.docker.others["client-a-instance"]
    assert world.beat(20) is None
    world.runs("client-a-instance", 8, INSTANCE)
    assert world.beat(5)[0] == "fail"


def test_rule_21_a_new_approved_release_starts_a_new_count(world):
    world.runs(LANDLORDS, 7, LANDLORD)
    world.beat()
    assert world.beat(25)[0] == "fail"
    world.outside.listed += entry(2)
    assert world.beat() == ("", "")
    assert set(note_of(world)["behind"]) >= {"the landlord", "client-a's instance"}
    assert world.beat(25)[0] == "fail"


@pytest.mark.parametrize("held", ["", "{}", "not json", '{"number": 0}'])
def test_rule_21_a_note_that_cant_be_used_is_said_and_never_starts_a_count_silently(
    world, capfd, held
):
    world.note.write_text(held)
    capfd.readouterr()
    assert world.beat() is None
    said = [each["reason"] for each in log_lines(capfd.readouterr()) if "answer" in each]
    assert "the running release's note isn't of its shape" in said
    assert world.note.read_text() == held


def test_rule_21_a_count_that_began_in_the_future_is_couldnt_check(world):
    world.runs(LANDLORDS, 7, LANDLORD)
    world.beat()
    assert world.beat(-1) is None


def test_rule_21_a_failure_that_isnt_taken_is_sent_again_at_the_next_pass(world):
    world.runs(LANDLORDS, 7, LANDLORD)
    world.beat()
    world.outside.answers[f"{world.address}/fail"] = Reply(500, b"")
    first = world.beat(25)
    world.outside.answers.clear()
    assert world.beat() == first and first[0] == "fail"


def test_rule_21_a_waiting_merge_raises_nothing_and_is_said_once_a_week_over_a_restart(
    world, capfd
):
    others = [(commit_of(9), ["a", "b"]), (commit_of(8), ["deploy/releases.toml", "a"])]
    lists = [(commit_of(7), ["deploy/releases.toml"])]
    world.outside.merged = [*others, *lists, *world.outside.merged]
    capfd.readouterr()
    for _ in range(6):
        world.restart()
        assert world.beat(24) == ("", "")
    assert log_lines(capfd.readouterr()) == []
    signal, body = world.beat(24)
    assert signal == "" and body.startswith("2 merges came after") and commit_of(1) in body
    [line] = log_lines(capfd.readouterr())
    assert (line["event"], line["said"]) == (COUNTED, body)
    world.restart()
    assert world.beat() == ("", "")
    assert log_lines(capfd.readouterr()) == []


def test_rule_21_the_count_waits_for_the_next_success_thats_taken_over_a_restart(world):
    world.runs(LANDLORDS, 7, LANDLORD)
    world.beat()
    signal, body = world.beat(24 * 7)
    assert signal == "fail" and "merge" not in body
    world.runs(LANDLORDS, 1, LANDLORD)
    world.restart()
    world.outside.answers[world.address] = Reply(500, b"")
    said = world.beat()[1]
    assert said.startswith("0 merges")
    world.outside.answers.clear()
    assert world.beat() == ("", said)
    assert world.beat() == ("", "")
    assert json.loads(world.note.read_bytes())["to_say"] == ""


def test_rule_21_a_count_not_sent_is_made_again_for_a_new_approved_release(world):
    world.runs(LANDLORDS, 7, LANDLORD)
    world.beat()
    assert world.beat(24 * 7)[0] == "fail"
    world.outside.listed += entry(2)
    world.outside.merged.insert(0, (commit_of(2), ["a"]))
    signal, body = world.beat()
    assert signal == "" and body.startswith(
        f"0 merges came after the approved release, {commit_of(2)}"
    )


def test_rule_21_merges_that_couldnt_be_counted_are_said_so_and_the_check_still_passes(
    world, capfd
):
    # The approved release isn't on the branch.
    world.outside.merged = [(commit_of(9), ["a"])]
    capfd.readouterr()
    signal, body = world.beat(24 * 7)
    assert signal == "" and "weren't counted: " in body
    [line] = log_lines(capfd.readouterr())
    assert (line["event"], line["said"]) == (COUNTED, body)
