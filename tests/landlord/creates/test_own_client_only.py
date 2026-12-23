"""One client's creates and damaged records hold up that client alone. A create waits for its own
client's lock before the one all creates share, and asks Coolify with that one given up. A damaged
record in `created/` is couldn't check for the client its file's name gives, and for everyone when
it gives none."""

import json
import threading

import pytest

from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.identity_and_secrets.landlord_launch import START_PATH
from sds.landlord.create_asks import SETTLE
from sds.landlord.created import read_records
from tests.landlord.conftest import COMMIT, LIST, log_lines, start_body
from tests.landlord.creates.conftest import ASKS, app_body, database_body
from tests.landlord.isolation.conftest import answered_soon, start_for_b

DAMAGED = [b"", b"made up, not JSON", b"\xff", b"{}", b'{"client": "client-a", "kind": "app"}']


def bs_create(creating, resource="b-new-app"):
    """The status of client-b's create of an app named `resource`."""
    asked = app_body(
        resource=resource,
        repository="b-web",
        network="client-b-apps",
        domains=["web-b.example.test"],
    )
    return creating.ask(ASKS["app"][0], asked, client="client-b")[0]


def deploy(creating, client):
    app = {"client-a": "a-web-app", "client-b": "b-web-app"}[client]
    return creating.ask(DEPLOY_PATH, {"resource": app, "commit": COMMIT}, client=client)[0]


class Waited:
    """A lock that says when something starts to wait for it."""

    def __init__(self, lock):
        self.lock, self.waiting = lock, threading.Event()

    def __enter__(self):
        self.waiting.set()
        self.lock.acquire()

    def __exit__(self, *_):
        self.lock.release()


def test_one_clients_create_waiting_for_its_own_lock_never_holds_up_anothers(creating):
    own = Waited(threading.Lock())
    creating.launches._locks["client client-a"] = own
    given = []
    waiting = threading.Thread(
        target=lambda: given.append(creating.ask(ASKS["app"][0], app_body())[0]), daemon=True
    )
    with own.lock:
        waiting.start()
        assert own.waiting.wait(5)
        assert answered_soon(lambda: bs_create(creating)) == 200
        assert given == []
    waiting.join(5)
    assert given == [200]


def test_one_clients_create_slow_in_coolify_never_holds_up_anothers_work(creating):
    make, asking, release = creating.hosting._create, threading.Event(), threading.Event()

    def slow(kind, new, *given):
        if new.name == "a-new-app":
            asking.set()
            release.wait(30)
        return make(kind, new, *given)

    creating.hosting._create = slow
    given = []
    waiting = threading.Thread(
        target=lambda: given.append(creating.ask(ASKS["app"][0], app_body())[0]), daemon=True
    )
    waiting.start()
    try:
        assert asking.wait(5)
        assert answered_soon(lambda: bs_create(creating)) == 200
        assert answered_soon(lambda: start_for_b(creating)) == 200
        # The name it's creating is held meanwhile.
        assert answered_soon(lambda: bs_create(creating, resource="a-new-app")) == 403
        assert given == []
    finally:
        release.set()
    waiting.join(5)
    assert given == [200]


@pytest.fixture
def created(creating, tmp_path):
    """client-a's created app's record's file."""
    assert creating.ask(ASKS["app"][0], app_body())[0] == 200
    [path] = (tmp_path / "state" / "created").iterdir()
    return path


def damage(path, data):
    """Puts `data` in the file, or a folder in its place, which can't be read, for None."""
    if data is None:
        path.unlink()
        path.mkdir()
    else:
        path.write_bytes(data)


@pytest.mark.parametrize("data", [*DAMAGED, None])
def test_a_damaged_record_is_couldnt_check_for_its_own_client_alone(creating, created, capfd, data):
    damage(created, data)
    capfd.readouterr()
    assert deploy(creating, "client-a") == 503
    [line] = log_lines(capfd.readouterr())
    assert "the landlord's record of a-new-app, for client-a, " in line["reason"]
    assert creating.ask(ASKS["database"][0], database_body()) == (503, b"")
    assert creating.ask(START_PATH, start_body()) == (503, b"")
    assert deploy(creating, "client-b") == 202
    assert start_for_b(creating) == 200
    assert bs_create(creating) == 200
    status, reply = creating.ask("/health/ready", None, method="GET", credential="")
    assert (status, json.loads(reply)["list"]) == (503, "couldn't check")


def test_a_damaged_records_name_is_still_held(creating, created):
    damage(created, b"")
    assert bs_create(creating, resource="a-new-app") == 403
    assert len(creating.hosting.created) == 1


@pytest.mark.parametrize("data", DAMAGED)
def test_a_damaged_record_whose_client_isnt_known_is_couldnt_check_for_all(creating, created, data):
    older = created.with_name("a-new-app.json")
    created.rename(older)
    assert deploy(creating, "client-b") == 202
    damage(older, data)
    assert deploy(creating, "client-a") == deploy(creating, "client-b") == 503
    assert bs_create(creating) == 503
    assert start_for_b(creating) == 503


@pytest.mark.parametrize("name", ["client-b.a-new-app", "client-a.Not-A-Name", "Not-A.a-new-app"])
def test_a_record_whose_file_is_named_for_another_is_couldnt_check_for_all(creating, created, name):
    created.rename(created.with_name(f"{name}.json"))
    assert deploy(creating, "client-a") == deploy(creating, "client-b") == 503


def test_two_records_of_one_name_are_couldnt_check_for_all(creating, created):
    created.with_name("client-b.a-new-app.json").write_bytes(created.read_bytes())
    assert deploy(creating, "client-a") == deploy(creating, "client-b") == 503


def test_an_older_record_named_without_its_client_is_finished_under_its_own_name(
    creating, tmp_path
):
    creating.hosting.failing_creates = True
    creating.ask(ASKS["app"][0], app_body())
    folder = tmp_path / "state" / "created"
    (folder / "client-a.a-new-app.json").rename(folder / "a-new-app.json")
    creating.hosting.failing_creates = False
    creating.hosting.losing_replies = True
    creating.launches.now.move(SETTLE.total_seconds() + 1)
    # Its record is removed, since it never was made, and written again as a new one is.
    assert creating.ask(ASKS["app"][0], app_body()) == (503, b"")
    [path] = folder.iterdir()
    path.rename(folder / "a-new-app.json")
    assert creating.ask(ASKS["app"][0], app_body())[0] == 200
    assert [each.name for each in folder.iterdir()] == ["a-new-app.json"]
    assert read_records(creating.launches.journal).whole["a-new-app"]["uuid"] == "madeapp1"


def test_a_changed_list_beside_a_damaged_record_is_couldnt_check_for_all(creating, created):
    text = creating.paths["clients"].read_text()
    damage(created, b"")
    assert deploy(creating, "client-b") == 202
    # The damaged record could hold this uuid.
    changed = text.replace('b-web-app = "appuuidb1"', 'b-web-app = "madeapp1"')
    creating.paths["clients"].write_text(changed)
    assert deploy(creating, "client-b") == 503
    creating.paths["clients"].write_text(text)
    assert deploy(creating, "client-b") == 202


def test_a_bad_list_beside_a_damaged_record_leaves_the_last_good_one_in_use(creating, created):
    damage(created, b"")
    creating.paths["clients"].write_text("not toml [")
    assert (deploy(creating, "client-a"), deploy(creating, "client-b")) == (503, 202)
    creating.paths["clients"].write_text(LIST.replace("appuuidb1", "appuuida1"))
    assert (deploy(creating, "client-a"), deploy(creating, "client-b")) == (503, 202)
