"""The instance's entry point, `sds-instance`, serving its web application beside its runner: from
good settings, the build's commit, and Change Manager's credential, it builds the wiring and the
application from it, and hands both to what serves them; it refuses to start, in one JSON log line
with exit code 2, without a commit or the credential; and the runner and the server stop together.

The record is this run's own PostgreSQL test database, and Bitwarden is a fake SDK."""

import json
import logging
import socket
import threading
import time

import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url
from structlog.testing import capture_logs

from sds.identity_and_secrets.inventory import CHANGE_MANAGER_CREDENTIAL
from sds.identity_and_secrets.rotation_call import Step
from sds.identity_and_secrets.values import SecretValue
from sds.instance.acting import NotTheRunnerError
from sds.instance.build_commit import COMMIT_FIELD
from sds.instance.outside_settings import (
    CHANGE_MANAGER_CREDENTIAL_SECRET,
    RECORD_DATABASE,
    RECORD_HOST,
    RECORD_PORT,
    RECORD_ROLE,
)
from sds.instance.run import COULDNT_CHECK, Start, main
from sds.instance.runner_health import RunnerState
from sds.instance.serving import (
    GRACEFUL_SHUTDOWN,
    PORT,
    STOPPED_ALONE,
    server_config,
    together,
)
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.instance.wardens_stop import CLEAR
from sds.instance.web.client_paths import ANSWERS, RECORD, REQUESTS
from sds.instance.web.wardens_paths import CLOSES, LIFTS, RETRIES
from sds.instance.web.wire import CREDENTIAL_HEADER
from sds.modules.alert_hub.alert import Alert
from sds.modules.alert_hub.answers import Send
from sds.orchestrator.entries import Moved, WhyRotate
from sds.orchestrator.stages import Stage
from sds.record.engine import open_engine
from sds.record.postgres_record import PostgresRecord
from sds.record.runner_lock import RunnerLock
from tests.identity_and_secrets.rotation.conftest import NEW, OLD
from tests.identity_and_secrets.rotation.conftest import client as client
from tests.identity_and_secrets.rotation.conftest import world as world
from tests.instance.conftest import INSTANCE
from tests.instance.run.conftest import MADE_UP_CREDENTIAL, START, MadeUpBitwarden
from tests.members_and_directives.rotation.conftest import RotationFlow
from tests.record.conftest import database, server

__all__ = ["database", "server"]

BUILT_COMMIT = "c3" * 20
PATHS = [("post", ANSWERS), ("post", REQUESTS), ("get", RECORD)] + [
    ("post", path) for path in (CLOSES, RETRIES, LIFTS)
]


class Served:
    """Stands where the server and the runner stand: keeps what it's handed, and gives `code`."""

    def __init__(self, code=0):
        self.code = code
        self.handed = []
        self.runner = self.beats = None

    def __call__(self, parts):
        self.runner, self.beats = parts.runner, parts.beats
        self.handed.append((parts.runner.wired, parts.application))
        return self.code


def never_sent(method, url, headers, body, timeout, largest_body=None):
    pytest.fail("the start sent a request")


@pytest.fixture
def started(tmp_path, values, database, capsys):
    """`starting` on this run's record, migrated and in service."""
    return starting(tmp_path, values, database.in_service(), capsys)


def starting(tmp_path, values, database, capsys):
    """Runs `main` on settings naming `database`, and gives its exit code, what it handed to
    `serve`, and its log lines."""
    url = make_url(database.address("running"))
    record = {
        RECORD_HOST.name: f'"{url.host}"',
        RECORD_PORT.name: str(url.port or 5432),
        RECORD_DATABASE.name: f'"{url.database}"',
        RECORD_ROLE.name: f'"{url.username}"',
    }
    path = tmp_path / "configuration.toml"
    path.write_text("".join(f"{name} = {value}\n" for name, value in (values | record).items()))
    commit_file = tmp_path / "commit"
    commit_file.write_text(f"{BUILT_COMMIT}\n")
    stop_file = tmp_path / "wardens-stop"
    stop_file.write_text(f"{CLEAR}\n")
    bitwarden = MadeUpBitwarden(read_the_instances_settings(path), tmp_path)

    def start(code=0):
        served = Served(code)
        returned = main(
            ["--settings", str(path)],
            start=Start(
                commit_file=commit_file,
                token_file=bitwarden.token,
                sdk=lambda api, identity: bitwarden.sdk,
                sender=never_sent,
                stop_file=stop_file,
                landlord_credential_file=tmp_path / "landlord-credential",
                heartbeat_file=start.heartbeat_file,
            ),
            serve=served,
        )
        start.runner, start.beats = served.runner, served.beats
        lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
        return returned, served.handed, lines

    start.runner = start.beats = None
    start.commit_file = commit_file
    start.heartbeat_file = tmp_path / "heartbeat-address"
    start.bitwarden = bitwarden
    start.settings_file = path
    return start


def test_the_start_hands_the_wiring_and_its_application_naming_the_commit(started):
    code, [(wired, application)], logged = started()
    assert code == 0
    assert [line["event"] for line in logged] == ["the instance started"]
    assert logged[0]["commit"] == BUILT_COMMIT
    live = TestClient(application).get("/health/live").json()
    assert live == {"status": "live", "build": BUILT_COMMIT, COMMIT_FIELD: BUILT_COMMIT}
    assert wired.instance == "made-up-instance"


def test_the_runners_parts_dont_act_before_it_holds_the_records_lock(started):
    """`never_sent` fails the test on any request, and the SDK counts what it's asked."""
    _code, [(wired, _application)], _logged = started()
    asked = list(started.bitwarden.sdk.calls)
    entry = Moved(work="work-a", stage=Stage.INTAKE, round=1, by=INSTANCE, at=START)
    with pytest.raises(NotTheRunnerError):
        wired.orchestrator.record.add(entry)
    alert = Alert(key="k", severity="critical", status="firing", title="t", message="m")
    assert wired.sender.send(alert).answer is Send.COULDNT_SEND
    assert started.bitwarden.sdk.calls == asked


def another_is_waited_for(health):
    end = time.monotonic() + 10
    while health.look().runner is not RunnerState.WAITS and time.monotonic() < end:
        time.sleep(0.01)
    return health.look().runner is RunnerState.WAITS


def test_every_line_after_the_settings_are_read_names_the_instance(started):
    """The runner's thread's lines too, and none names the client's own login or host."""
    ending = threading.Event()
    _code, _handed, [begun] = started()
    ending.set()
    running = threading.Thread(target=started.runner.run, args=(ending,))
    running.start()
    running.join(10)
    _code, _handed, logged = started()
    names = {line.get("instance") for line in (begun, *logged)}
    assert len(logged) > 1
    assert names == {"made-up-instance"}


def test_with_no_address_placed_the_instance_starts_and_says_the_heartbeat_isnt_set_up(started):
    """`never_sent` fails the test on any request."""
    ending = threading.Event()
    ending.set()
    code, [(_wired, application)], _logged = started()
    assert code == 0
    started.beats.run(ending)
    _code, _handed, logged = started()
    [said] = [line for line in logged if line["event"] == "no heartbeat is sent: its address"]
    assert said["answer"] == "not set up"
    assert TestClient(application).get("/health/ready").json()["heartbeat"] == "not set up"


def test_the_application_is_ready_while_another_runner_holds_the_records_lock(started, database):
    """A rolling deploy: the new container turns healthy while the old one still acts."""
    engine = open_engine(database.address("running"))
    another = RunnerLock(engine)
    assert another.take() is True
    ending = threading.Event()
    try:
        _code, [(_wired, application)], _logged = started()
        with capture_logs() as logs:
            waiting = threading.Thread(target=started.runner.run, args=(ending,))
            waiting.start()
            assert another_is_waited_for(started.runner.wired.health)
            response = TestClient(application).get("/health/ready")
            assert (response.status_code, response.json()["status"]) == (200, "ready")
            assert response.json()["runner"] == RunnerState.WAITS.value
            ending.set()
            waiting.join(20)
        assert not waiting.is_alive()
    finally:
        ending.set()
        another.release()
        engine.dispose()
    events = [log["event"] for log in logs]
    assert "the runner ended before it held the record's lock" in events
    assert "a pass ran" not in events


def test_what_serve_returns_is_the_exit_code(started):
    code, _handed, _logged = started(code=STOPPED_ALONE)
    assert code == STOPPED_ALONE


def test_the_application_reads_the_record_as_the_running_part(started):
    _code, [(_wired, application)], _logged = started()
    response = TestClient(application).get("/health/ready")
    # The record is read, and is this build's: only the runner's first pass is waited for.
    assert response.json()["status"] == "couldn't check"
    assert response.json()["reason"] == RunnerState.FIRST.value


@pytest.mark.parametrize(("method", "path"), PATHS)
def test_each_of_the_instances_paths_is_served_behind_the_credential(started, method, path):
    _code, [(_wired, application)], _logged = started()
    client = TestClient(application)
    without = getattr(client, method)(path)
    assert without.status_code == 403
    opened = getattr(client, method)(path, headers={CREDENTIAL_HEADER: MADE_UP_CREDENTIAL})
    assert opened.status_code not in (403, 404)


def test_the_wiring_holds_the_one_credential_the_paths_check(started):
    _code, [(wired, _application)], _logged = started()
    assert wired.credential.opens(SecretValue(MADE_UP_CREDENTIAL))


@pytest.mark.parametrize("text", [None, "", "c3" * 19, "C3" * 20, "g" * 40])
def test_a_build_with_no_commit_refuses_to_start(started, text):
    if text is None:
        started.commit_file.unlink()
    else:
        started.commit_file.write_text(text)
    code, handed, [logged] = started()
    assert (code, handed) == (2, [])
    assert logged["event"] == "the instance's build has no commit"


def test_a_credential_that_cant_be_read_refuses_to_start_naming_it(started):
    settings_text = started.settings_file.read_text()
    secret_id = next(
        line.split('"')[1]
        for line in settings_text.splitlines()
        if line.startswith(CHANGE_MANAGER_CREDENTIAL_SECRET.name)
    )
    del started.bitwarden.sdk.replies[secret_id]
    code, handed, [logged] = started()
    assert (code, handed) == (2, [])
    assert logged["event"] == "the instance refuses to start without a secret"
    assert (logged["secret"], logged["why"]) == (CHANGE_MANAGER_CREDENTIAL, "not there")
    assert MADE_UP_CREDENTIAL not in json.dumps(logged)


def test_a_credential_that_couldnt_be_checked_is_couldnt_check_and_asked_again(started):
    """Exit code 3, after which Docker starts it again: the store answers by then."""
    secret_id = read_the_instances_settings(started.settings_file).value_of(
        CHANGE_MANAGER_CREDENTIAL_SECRET
    )
    held = started.bitwarden.sdk.replies[secret_id]
    started.bitwarden.sdk.replies[secret_id] = OSError(MADE_UP_CREDENTIAL)
    code, handed, [logged] = started()
    assert (code, handed) == (COULDNT_CHECK, [])
    assert logged["event"] == "the instance couldn't check a secret, so it doesn't start"
    assert logged["secret"] == CHANGE_MANAGER_CREDENTIAL
    assert MADE_UP_CREDENTIAL not in json.dumps(logged)

    started.bitwarden.sdk.replies[secret_id] = held
    code, _handed, _logged = started()
    assert code == 0


def test_the_start_lists_both_values_of_a_rotation_its_record_holds(started, database, world):
    """The switch was asked for, and the process stopped before its reply."""
    flow = RotationFlow(world)
    flow.report(WhyRotate.EXPOSED)
    flow.step_until(lambda: flow.asked_for(Step.SWITCH))
    engine = open_engine(database.address("running"))
    record = PostgresRecord(engine)
    for entry in flow.record.kept:
        record.add(entry)
    engine.dispose()

    _code, [(wired, _application)], _logged = started()

    assert wired.credential.opens(OLD) and wired.credential.opens(NEW)
    assert not wired.credential.opens(SecretValue(MADE_UP_CREDENTIAL))


def test_the_server_listens_on_its_port_with_no_access_log():
    config = server_config(FastAPI(), "made-up-instance")
    assert (config.host, config.port, config.access_log) == ("0.0.0.0", PORT, False)
    assert config.server_header is False
    assert config.timeout_graceful_shutdown == GRACEFUL_SHUTDOWN


def test_the_servers_own_log_lines_are_json_on_stdout_and_name_the_instance(capsys):
    server_config(FastAPI(), "made-up-instance")
    logging.getLogger("uvicorn.error").warning("made-up line")
    [line] = capsys.readouterr().out.splitlines()
    logged = json.loads(line)
    assert (logged["event"], logged["instance"]) == ("made-up line", "made-up-instance")


class LocalServer(uvicorn.Server):
    """A server on a free localhost port, which `started` says it's listening on."""

    def __init__(self, port=0):
        super().__init__(uvicorn.Config(FastAPI(), host="127.0.0.1", port=port, log_config=None))
        self.listening = threading.Event()

    async def startup(self, sockets=None):
        await super().startup(sockets)
        self.listening.set()


class Runner:
    """Stands where the runner's loop stands: says whether the server was listening when it
    started, then waits on `ending`, or raises `raises`."""

    def __init__(self, server, raises=None):
        self.server = server
        self.raises = raises
        self.ran_listening = []
        self.running = threading.Event()
        self.ended = threading.Event()

    def __call__(self, ending):
        self.ran_listening.append(self.server.listening.is_set())
        self.running.set()
        try:
            if self.raises is not None:
                raise self.raises
            ending.wait(10)
        finally:
            self.ended.set()


def test_the_runner_and_the_server_stop_together_when_asked():
    server = LocalServer()
    runner = Runner(server)
    ending = threading.Event()
    threading.Thread(target=lambda: runner.running.wait(10) and ending.set()).start()
    assert together(runner, server, ending) == 0
    assert runner.ran_listening == [True]
    assert runner.ended.is_set()
    assert server.should_exit


def test_the_server_stops_when_asked_while_the_runner_waits_for_its_work():
    server = LocalServer()
    ending, stopped_first = threading.Event(), []

    def run(asked):
        asked.set()
        [serving] = [thread for thread in threading.enumerate() if thread.name == "server"]
        serving.join(10)
        stopped_first.append(not serving.is_alive())

    assert together(run, server, ending) == 0
    assert stopped_first == [True]


def test_a_server_that_stops_alone_after_it_started_ends_the_runner_and_the_process_fails():
    server = LocalServer()
    runner = Runner(server)

    def stop_the_server_alone():
        server.listening.wait(10)
        server.should_exit = True

    threading.Thread(target=stop_the_server_alone).start()
    assert together(runner, server, threading.Event()) == STOPPED_ALONE
    assert runner.ran_listening == [True]
    assert runner.ended.is_set()


def test_a_server_that_cant_start_means_the_runner_never_acts_and_the_process_fails():
    taken = socket.socket()
    taken.bind(("127.0.0.1", 0))
    taken.listen()
    try:
        server = LocalServer(port=taken.getsockname()[1])
        runner = Runner(server)
        assert together(runner, server, threading.Event()) == STOPPED_ALONE
    finally:
        taken.close()
    assert runner.ran_listening == []


def test_a_runner_that_raises_stops_the_server_and_the_process_fails():
    server = LocalServer()
    runner = Runner(server, raises=RuntimeError("zz-the-runner-said"))
    with capture_logs() as logs:
        assert together(runner, server, threading.Event()) == STOPPED_ALONE
    assert server.should_exit
    [stopped] = [log for log in logs if log["event"] == "the runner stopped"]
    assert stopped["error"] == "RuntimeError"
    assert "zz-the-runner-said" not in str(logs)
