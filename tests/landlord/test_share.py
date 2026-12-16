"""A client's share of the server (D-155): a start that would take the client's standing launches
past the share its list gives answers 503, logged, and starts nothing."""

from sds.identity_and_secrets.landlord_launch import START_PATH
from tests.landlord.conftest import log_lines, start_body, started


def test_a_start_past_the_clients_share_is_couldnt_check(landlord, docker, capfd):
    for number in (1, 2, 3, 4):
        started(landlord, number=number)
    capfd.readouterr()
    assert landlord.ask(START_PATH, start_body(number=5)) == (503, b"")
    assert len([name for name in docker.containers_ if name.startswith("launch-")]) == 4
    [line] = log_lines(capfd.readouterr())
    assert line["reason"] == "the start would pass the client's share of the server"


def test_memory_counts_against_the_share_as_cpu_does(landlord):
    assert landlord.ask(START_PATH, start_body(memory_mib=8193))[0] == 503


def test_another_clients_launches_dont_count_against_the_share(landlord):
    started(landlord, cpu_millicores=4000)
    other = start_body(repository="b-web", cpu_millicores=4000)
    assert landlord.ask(START_PATH, other, client="client-b")[0] == 200


def test_a_client_with_no_share_listed_starts_no_launch(landlord, docker):
    text = landlord.paths["clients"].read_text()
    landlord.paths["clients"].write_text(text.split("[clients.client-a.share]")[0])
    assert landlord.ask(START_PATH, start_body()) == (503, b"")
    assert docker.containers_ == {}
