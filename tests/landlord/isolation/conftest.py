"""What the isolation tests share: a launch for each of two clients, an ask with a time limit, and a
container one client's image labels as the landlord's own."""

import threading
from contextlib import contextmanager

from sds.identity_and_secrets.landlord_launch import START_PATH
from sds.landlord.vendors import NewContainer, VendorFailed
from tests.landlord.conftest import PINNED_IMAGE, start_body

# How long the second client's ask may take while the first client's launch misbehaves.
SOON_S = 5


def start_for_b(landlord, **changed):
    """The status of client-b's start with `changed`."""
    asked = start_body(repository="b-web", **changed)
    return landlord.ask(START_PATH, asked, client="client-b")[0]


def answered_soon(act):
    """What `act` gives, which it must within `SOON_S` seconds."""
    given = []
    thread = threading.Thread(target=lambda: given.append(act()), daemon=True)
    thread.start()
    thread.join(SOON_S)
    assert given, "not answered while the other client's launch misbehaved"
    return given[0]


def labelled_as_the_landlords(docker, name, labels):
    """A container named `name` that the landlord didn't make, with `labels`, as an image's own
    `LABEL` lines give a container."""
    docker.create_container(name, NewContainer(PINNED_IMAGE, ("x",), labels, "bridge", 1, 1, "/"))


def failing_to_remove(docker, *names):
    """Docker, failing to remove each container in `names` and no other."""
    remove = docker.remove_container

    def remove_container(name):
        if name in names:
            raise VendorFailed("Docker answered 500 to DELETE /containers")
        remove(name)

    docker.remove_container = remove_container


@contextmanager
def held(lock):
    """`lock`, held by another thread, as an ask still going on holds it."""
    taken, release = threading.Event(), threading.Event()

    def hold():
        with lock:
            taken.set()
            release.wait(30)

    thread = threading.Thread(target=hold, daemon=True)
    thread.start()
    assert taken.wait(5)
    try:
        yield
    finally:
        release.set()
        thread.join(5)
