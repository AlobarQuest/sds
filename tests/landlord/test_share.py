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


STANDING = """
[clients.client-a.standing.landlord]
cpu_millicores = 500
memory_mib = 256

[clients.client-a.standing.client-a-record]
cpu_millicores = 1000
memory_mib = 6144
"""


def test_sdss_own_containers_count_against_the_share_of_the_client_they_stand_for(landlord):
    path = landlord.paths["clients"]
    path.write_text(path.read_text() + STANDING)
    # The share is 4000 millicores and 8192 MiB, and SDS's own containers take 1500 and 6400.
    assert landlord.ask(START_PATH, start_body(cpu_millicores=2501, memory_mib=1024))[0] == 503
    assert landlord.ask(START_PATH, start_body(cpu_millicores=1000, memory_mib=1793))[0] == 503
    other = start_body(repository="b-web", cpu_millicores=4000)
    assert landlord.ask(START_PATH, other, client="client-b")[0] == 200
    assert landlord.ask(START_PATH, start_body(cpu_millicores=2500, memory_mib=1792))[0] == 200
