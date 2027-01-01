"""Rule 21, for the rotation of every client's secrets: a run can be made again, under its ask's
name, and goes on from what's rotated; an instance that restarts doesn't end it; and each wait has a
limit, past which it's couldn't check."""

import pytest
from kit_lock import held
from rotate_every_client import COMMAND_LIMIT, LOOK_EVERY

from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import ROTATED
from sds.intake.wardens_ask import name_of
from sds.landlord.vendors import VendorFailed
from sds.orchestrator.entries import Retried, WhyRotate
from tests.identity_and_secrets.rotation.conftest import OLD
from tests.landlord.server_kit.two_clients.conftest import FIRST, SECOND
from tests.landlord.server_kit.two_clients.rotate_every_client.conftest import BEGAN, LAST_LOOK
from tests.members_and_directives.rotation.conftest import WARDEN as THE_WARDEN

RESTARTS = VendorFailed("Docker answered 409 to POST /containers/exec")


def works(every):
    return {name: every[name].record.works() for name in (SECOND, FIRST)}


def test_rule_21_a_run_under_the_same_name_finds_whats_rotated_and_rotates_nothing(every):
    _, first, last = every.run()
    before = {name: every[name].everything() for name in (SECOND, FIRST)}
    every.clock.sleep(3600)

    code, again, _ = every.run("--ask", last["ask"])

    assert (code, again) == (0, first)
    assert before == {name: every[name].everything() for name in (SECOND, FIRST)}


def test_rule_21_a_run_with_no_name_is_a_new_ask(every):
    every.run()
    every.clock.sleep(1)
    every.run()
    assert {len(each) for each in works(every).values()} == {2 * len(ROTATED)}


def test_rule_21_a_run_goes_on_from_where_it_stopped_once_thats_mended(every):
    instance = every[SECOND]
    change_manager = instance.flow.world.change_manager
    change_manager.healthy = Answer.FAILED
    change_manager.refuse.add(OLD.reveal())
    code, stopped, last = every.run()
    assert code == 1

    change_manager.healthy = Answer.PASSED
    change_manager.refuse.clear()
    replied = instance.flow.stands.replied
    instance.record.add(
        Retried(
            work=replied.work,
            stage=replied.stage,
            round=replied.round,
            by=THE_WARDEN,
            at=every.clock.at(),
            call_name=replied.call_name,
        )
    )
    code, clients, _ = every.run("--ask", last["ask"])

    assert code == 0 and {each["answer"] for each in clients.values()} == {"rotated"}
    assert clients[SECOND]["secrets"][0]["work"] == stopped[SECOND]["secrets"][0]["work"]
    assert {len(each) for each in works(every).values()} == {len(ROTATED)}


def test_rule_21_an_open_rotation_answers_the_ask_and_is_waited_for(every):
    instance = every[SECOND]
    instance.flow.now = BEGAN
    aged = instance.flow.report(WhyRotate.PAST_ITS_AGE).work

    code, clients, last = every.run()

    assert (code, clients[SECOND]["secrets"][0]["work"]) == (0, aged)
    assert len(instance.record.works()) == len(ROTATED)
    assert every.run("--ask", last["ask"])[1] == clients


@pytest.mark.parametrize("restarts", [RESTARTS, (137, ""), (3, "")])
@pytest.mark.parametrize("ran_first", [0, 1], ids=["at the ask", "during the wait"])
def test_rule_21_an_instance_that_restarts_is_looked_at_again(every, restarts, ran_first):
    every[SECOND].answers = [*[None] * ran_first, *[restarts] * 5]

    assert every.run()[0] == 0
    assert {len(each) for each in works(every).values()} == {len(ROTATED)}


@pytest.mark.parametrize("answers", [[], [None, *[RESTARTS] * 1000]])
def test_rule_21_a_rotation_past_the_limit_is_couldnt_check_and_nothing_starts_after(
    every, answers
):
    every[SECOND].idle, every[SECOND].answers = True, answers

    code, clients, last = every.run(limit=600)

    late, *others = clients[SECOND]["secrets"]
    assert (code, late["answer"], last["not_reached"]) == (3, "couldn't check", [FIRST])
    assert "within 10 minutes" in late["reason"] and late["work"]
    assert {each["answer"] for each in others} == {"not reached"}
    assert every.clock.seconds == 600 and works(every)[FIRST] == ()


def test_rule_21_an_instance_back_only_past_the_limit_is_asked_for_nothing(every):
    """The limit falls between two looks."""
    every[SECOND].answers = [RESTARTS] * 60

    assert every.run(limit=605)[0] == 3
    assert len(every[SECOND].asked) == 60 and every[SECOND].record.works() == ()


def takes(every, client, at_look, seconds):
    """The client's command takes that long at that look."""
    run, looks = every[client].run, []

    def runs(box, given):
        looks.append(given)
        every.clock.seconds += seconds if len(looks) == at_look else 0
        return run(box, given)

    every[client].run = runs


def test_rule_21_a_command_is_given_no_more_than_whats_left_of_the_limit(every):
    """With 15 seconds left it's given those. With 5 it isn't run: it couldn't end in them."""
    every[SECOND].idle = True
    takes(every, SECOND, 2, COMMAND_LIMIT)

    code, clients, _ = every.run(limit=COMMAND_LIMIT + 2 * LOOK_EVERY + 15)

    assert every[SECOND].given == [COMMAND_LIMIT, COMMAND_LIMIT, 15]
    assert code == 3 and clients[SECOND]["reason"].endswith("it hasn't started")


def test_rule_21_a_secret_shown_rotated_past_the_limit_is_rotated(every):
    """Docker's time limit is on each read, so a reply can come late. It's still the record's."""
    takes(every, SECOND, LAST_LOOK, 700)
    code, clients, _ = every.run(limit=600)
    assert (code, clients[SECOND]["answer"], clients[FIRST]["answer"]) == (0, "rotated", "rotated")


def test_rule_21_two_runs_never_go_at_once(every):
    root = every.clients.first.kit.root
    with held(root / "rotate-every-client.lock"):
        code, clients, last = every.run()
    assert (code, clients, last["answer"]) == (3, {}, "couldn't check")
    assert every[SECOND].asked == []


def test_rule_21_the_put_back_pass_goes_on_while_it_waits(every):
    """The kit's lock is free at each wait."""
    sleep, waits = every.clock.sleep, []

    def sleeps(seconds):
        with held(every.clients.first.kit.root / "sds-kit.lock"):
            waits.append(seconds)
        sleep(seconds)

    every.clock.sleep = sleeps
    assert every.run()[0] == 0 and waits


def test_rule_21_the_asks_name_is_when_it_was_made_and_each_line_gives_it(every):
    _, clients, last = every.run()
    assert {line["ask"] for line in (*clients.values(), last)} == {name_of(BEGAN)}
