"""Docker's events, over a real Unix socket against a fake of its Engine API: what's asked, each
container that starts, given as it does, and Docker failing. And the hold of a move's networks over
that stream."""

import json
import threading
import time
from functools import partial
from urllib.parse import parse_qs, urlsplit

import pytest

from sds.checks.result import Answer
from sds.landlord.docker import API
from sds.landlord.docker_events import started_containers
from sds.landlord.hold_moves import MoveHolder
from sds.landlord.vendors import VendorFailed
from tests.landlord.moves.conftest import (
    APP,
    NEW,
    OURS,
    STORE,
    app_container,
    move_record,
    resource,
)


def event(container):
    actor = {"ID": container, "Attributes": {"name": "made-up"}}
    return json.dumps({"Type": "container", "Action": "start", "Actor": actor}).encode() + b"\n"


def test_only_container_starts_are_asked_for_from_now_until_the_end(docker_api):
    docker_api.replies.append((200, event(NEW) + event(STORE)))
    before = int(time.time())
    with started_containers(docker_api.path, 30) as started:
        assert list(started) == [NEW, STORE]
    [(method, asked, _)] = docker_api.asked
    given = {key: value for key, [value] in parse_qs(urlsplit(asked).query).items()}
    assert (method, urlsplit(asked).path) == ("GET", f"{API}/events")
    assert json.loads(given["filters"]) == {"type": ["container"], "event": ["start"]}
    assert before <= int(given["since"]) <= time.time()
    assert int(given["until"]) - int(given["since"]) == 30


def test_each_start_is_given_as_it_happens_and_not_at_the_end(docker_api):
    go_on = threading.Event()

    def pieces():
        yield event(NEW)
        assert go_on.wait(10)
        yield event(STORE)

    docker_api.replies.append((200, pieces()))
    with started_containers(docker_api.path, 30) as started:
        assert next(started) == NEW
        go_on.set()
        assert list(started) == [STORE]


@pytest.mark.parametrize(
    "reply",
    [(500, b"made-up docker text"), (200, b"made-up docker text\n"), (200, b'{"Actor": 1}\n')],
)
def test_what_isnt_an_event_is_vendor_failed_without_dockers_text(docker_api, reply):
    docker_api.replies.append(reply)
    with (
        pytest.raises(VendorFailed) as raised,
        started_containers(docker_api.path, 30) as started,
    ):
        list(started)
    assert "made-up" not in str(raised.value)


def test_no_socket_is_vendor_failed(socket_path):
    with pytest.raises(VendorFailed), started_containers(socket_path, 30):
        pass


def test_a_stream_that_goes_on_past_its_end_is_given_up(docker_api, monkeypatch):
    docker_api.replies.append((200, event(NEW) * 2))
    clock = iter([0.0, 1.0, 41.0])
    monkeypatch.setattr("sds.landlord.docker_events.time.monotonic", lambda: next(clock))
    with (
        pytest.raises(VendorFailed, match="past their end"),
        started_containers(docker_api.path, 30) as started,
    ):
        list(started)


def test_one_that_starts_while_the_landlord_looks_is_held(world, docker_api, monkeypatch):
    """The look has listed the app's containers already, so only a stream opened before it has the
    new one."""
    started, look = threading.Event(), world.docker.containers
    streams_open = []

    def looks(label):
        streams_open.append(len(docker_api.asked))
        listed = look(label)
        world.runs(app_container())
        started.set()
        return listed

    def pieces():
        assert started.wait(10)
        yield event(NEW)

    monkeypatch.setattr(world.docker, "containers", looks)
    docker_api.replies.append((200, pieces()))
    world.place(move_record("moved", resources=[resource("app", APP)]))
    served, starts = world.running.served, partial(started_containers, docker_api.path)
    holder = MoveHolder(world.state, served.clients, served.launches, starts)
    holder.hold_on_schedule()
    assert streams_open == [1]
    assert holder.look().answer is Answer.PASSED
    assert world.on(NEW) == {OURS}
