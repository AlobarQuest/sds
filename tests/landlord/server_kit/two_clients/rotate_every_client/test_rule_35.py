"""Rule 35, for the rotation of every client's secrets: a client whose Warden's stop is set, on the
server or in its instance, isn't asked, and the run stops there and says so."""

import pytest
from rotate_every_client import LOOK_EVERY

from sds.identity_and_secrets.inventory import ROTATED
from sds.instance.places import WARDENS_STOP_FILE
from tests.landlord.server_kit.two_clients.conftest import FIRST, SECOND

STOP = str(WARDENS_STOP_FILE)


def stop_on_the_server(every, client):
    every.person_says(client, "stop")


def in_the_instance(every, client, *held):
    """The instance's own switch holds the text given, or isn't there."""
    files = every.clients.server.boxes[f"{client}-instance"].files
    files.pop(STOP, None)
    files.update({STOP: (text, 0o400, (0, 0)) for text in held})


def test_rule_35_a_stopped_client_is_asked_for_nothing_and_the_run_stops_there(every):
    stop_on_the_server(every, SECOND)

    code, clients, last = every.run()

    assert (code, clients[SECOND]["answer"], last["not_reached"]) == (3, "couldn't check", [FIRST])
    assert "the Warden" in clients[SECOND]["reason"]
    assert every[SECOND].asked == every[FIRST].record.kept == []
    assert every.clock.seconds == 0


@pytest.mark.parametrize("held", [[b"stop\n"], []], ids=["a stop", "no switch"])
def test_rule_35_a_stop_in_the_instance_alone_starts_nothing_and_never_passes(every, held):
    in_the_instance(every, SECOND, *held)

    code, clients, last = every.run()

    assert (code, clients[SECOND]["answer"], last["not_reached"]) == (3, "couldn't check", [FIRST])
    assert "the Warden" in clients[SECOND]["reason"]
    assert every[SECOND].record.kept == every[FIRST].record.kept == []


def test_rule_35_a_stop_in_the_instance_ends_the_wait_once_the_pass_settles_it(every):
    in_the_instance(every, SECOND, b"stop\n")
    sleep = every.clock.sleep

    def sleeps(seconds):
        stop_on_the_server(every, SECOND)
        sleep(seconds)

    every.clock.sleep = sleeps
    assert every.run()[0] == 3
    assert every.clock.seconds == LOOK_EVERY and every[SECOND].record.kept == []


@pytest.mark.parametrize("at_look", [1, 2], ids=["before the ask", "during the wait"])
def test_rule_35_an_instance_replaced_during_the_run_goes_on_once_it_has_its_switch(every, at_look):
    """A new container has no switch until the put-back pass gives it the server's, here clear."""
    run, looks = every[SECOND].run, []

    def runs(box, given):
        looks.append(given)
        in_the_instance(every, SECOND, *([] if len(looks) == at_look else [b"clear\n"]))
        return run(box, given)

    every[SECOND].run = runs
    assert every.run()[0] == 0


def test_rule_35_the_next_clients_stop_is_looked_at_when_its_turn_comes(every):
    stop_on_the_server(every, FIRST)

    code, clients, _ = every.run()

    answers = [clients[name]["answer"] for name in (SECOND, FIRST)]
    assert (code, answers) == (3, ["rotated", "couldn't check"])
    assert every[FIRST].asked == []


def test_rule_35_a_stop_set_during_a_rotation_ends_the_wait(every):
    instance = every[SECOND]
    instance.idle, sleep = True, every.clock.sleep

    def sleeps(seconds):
        stop_on_the_server(every, SECOND)
        sleep(seconds)

    every.clock.sleep = sleeps
    code, clients, last = every.run()
    assert (code, clients[SECOND]["answer"]) == (3, "couldn't check")
    assert every.clock.seconds == LOOK_EVERY
    assert len(instance.record.works()) == 1

    every.clock.sleep, instance.idle = sleep, False
    every.person_says(SECOND, "clear")
    assert every.run("--ask", last["ask"])[0] == 0
    assert len(instance.record.works()) == len(ROTATED)
