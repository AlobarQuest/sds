"""The rotation of every client's secrets needs root, and a client on the server. Without either it
asks nothing, and it's couldn't check, never passed."""

from tests.landlord.server_kit.two_clients.conftest import SECOND


def test_a_run_that_isnt_roots_asks_nothing(every):
    code, clients, last = every.run(user=1000)
    assert (code, clients, every[SECOND].asked) == (3, {}, []) and "root" in last["reason"]


def test_no_client_on_the_server_is_couldnt_check(every):
    for place in every.clients.first.kit.root.rglob("settings-file"):
        place.unlink()
    code, clients, last = every.run()
    assert (code, clients, last["answer"]) == (3, {}, "couldn't check")
