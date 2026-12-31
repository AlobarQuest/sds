"""Rule 30, for the rotation of every client's secrets: what an instance answers is checked before
it's used. One that lacks the command, or that says anything outside the contract, is couldn't
check, never rotated, and it's said at once."""

import json

import pytest

from sds.identity_and_secrets.inventory import ROTATED
from tests.landlord.server_kit.two_clients.conftest import FIRST, SECOND

GOOD = {
    "client": SECOND,
    "secret": ROTATED[0],
    "work": "a made-up work",
    "stands": "rotated",
    "why": "",
    "rotates": list(ROTATED),
}


def line(**changed):
    return 0, json.dumps(GOOD | changed)


@pytest.mark.parametrize(
    "answer",
    [
        (127, "a made-up word the instance said"),
        (126, "a made-up word the instance said"),
        (2, "a made-up word the instance said"),
        (0, ""),
        (0, "a made-up word the instance said"),
        line(stands="done"),
        line(client=FIRST),
        line(secret=ROTATED[1]),
        line(rotates=[ROTATED[0]]),
        line(rotates=[*ROTATED, "another"]),
        line(more="a key"),
    ],
)
def test_rule_30_an_answer_outside_the_contract_is_couldnt_check(every, answer):
    every[SECOND].answers = [answer]

    code, clients, last = every.run()

    assert (code, clients[SECOND]["answer"]) == (3, "couldn't check")
    assert (last["not_reached"], every.clock.seconds) == ([FIRST], 0)
    assert "a made-up word" not in every.said


def test_rule_30_a_line_that_docker_gives_after_the_contracts_isnt_read(every):
    code, said = line()
    every[SECOND].answers = [(code, f"{said}\na made-up warning")]
    assert every.run()[1][SECOND]["secrets"][0]["answer"] == "rotated"


def test_rule_30_another_rotation_shown_during_the_wait_is_couldnt_check(every):
    every[SECOND].answers = [None, line()]
    code, clients, _ = every.run()
    assert (code, clients[SECOND]["answer"]) == (3, "couldn't check")


@pytest.mark.parametrize("name", ["a made-up name", "2027-01-01T00:00:00+00:00"])
def test_rule_30_a_name_no_run_gave_is_refused_before_anything_is_asked(every, name):
    code, clients, _ = every.run("--ask", name)
    assert (code, clients, every[SECOND].asked) == (1, {}, [])
    assert name not in every.said


def test_rule_30_a_run_that_names_no_warden_is_refused(every):
    code, clients, _ = every.run("--by", " ")
    assert (code, clients, every[SECOND].asked) == (1, {}, [])


def test_a_run_that_isnt_roots_asks_nothing(every):
    code, clients, last = every.run(user=1000)
    assert (code, clients, every[SECOND].asked) == (3, {}, []) and "root" in last["reason"]


def test_no_client_on_the_server_is_couldnt_check(every):
    for place in every.clients.first.kit.root.rglob("settings-file"):
        place.unlink()
    code, clients, last = every.run()
    assert (code, clients, last["answer"]) == (3, {}, "couldn't check")
