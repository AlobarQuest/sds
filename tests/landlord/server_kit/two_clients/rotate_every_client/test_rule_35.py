"""Rule 35, for the rotation of every client's secrets: a client whose Warden's stop is set, on the
server or in its instance, isn't asked, and the run stops there and says so."""

import pytest

from sds.identity_and_secrets.inventory import ROTATED
from sds.instance.places import WARDENS_STOP_FILE
from tests.landlord.server_kit.two_clients.conftest import FIRST, SECOND

STOP = str(WARDENS_STOP_FILE)


def stop_in_the_instance_alone(every, client):
    every.clients.server.boxes[f"{client}-instance"].files[STOP] = (b"stop\n", 0o400, (0, 0))


def stop_on_the_server(every, client):
    every.person_says(client, "stop")


BOTH = pytest.mark.parametrize("stops", [stop_on_the_server, stop_in_the_instance_alone])


@BOTH
def test_rule_35_a_stopped_client_is_asked_for_nothing_and_the_run_stops_there(every, stops):
    stops(every, SECOND)

    code, clients, last = every.run()

    assert (code, clients[SECOND]["answer"], last["not_reached"]) == (3, "couldn't check", [FIRST])
    assert "the Warden" in clients[SECOND]["reason"]
    assert every[SECOND].record.kept == every[FIRST].record.kept == []
    assert every.clock.seconds == 0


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
    assert len(instance.record.works()) == 1

    every.clock.sleep, instance.idle = sleep, False
    every.person_says(SECOND, "clear")
    assert every.run("--ask", last["ask"])[0] == 0
    assert len(instance.record.works()) == len(ROTATED)
