"""Docker's exec with an input, over a real Unix socket against a fake of Docker's Engine API that
takes the connection over as Docker does: the whole input arrives, its end is seen, and the output
is still read after it."""

import io
import json
import socketserver
import struct
import threading
from dataclasses import dataclass, field

import pytest

from sds.identity_and_secrets.outbound import PIECE, FileBody
from sds.landlord.docker import API, ERRORS_CAP
from sds.landlord.docker_input import DockerWithInput
from sds.landlord.vendors import Executed, VendorFailed

COMMAND = ["sh", "-c", "pg_restore"]


def frame(stream, data):
    return struct.pack(">BxxxL", stream, len(data)) + data


@dataclass
class Engine:
    path: str
    status: int = 200
    output: bytes = b""
    exit_code: int = 0
    reads_input: bool = True
    asked: list = field(default_factory=list)
    given: bytes = b""


class _Answering(socketserver.StreamRequestHandler):
    engine: Engine

    def handle(self):
        engine = self.engine
        method, path, _ = self.rfile.readline().decode().split()
        length = 0
        while (line := self.rfile.readline().strip()) != b"":
            name, _, value = line.partition(b":")
            length = int(value) if name.lower() == b"content-length" else length
        body = self.rfile.read(length)
        engine.asked.append((method, path, json.loads(body) if body else None))
        if path.endswith("/start"):
            self.wfile.write(b"HTTP/1.1 %d X\r\n" % engine.status)
            self.wfile.write(b"Content-Type: application/vnd.docker.raw-stream\r\n\r\n")
            if engine.status == 200 and engine.reads_input:
                # Until the sender says its input has ended.
                engine.given = self.rfile.read()
                self.wfile.write(engine.output)
            return
        answer = {"Id": "abc123"} if method == "POST" else {"ExitCode": engine.exit_code}
        sent = json.dumps(answer).encode()
        self.wfile.write(b"HTTP/1.1 %d X\r\n" % (201 if method == "POST" else 200))
        self.wfile.write(b"Content-Length: %d\r\n\r\n" % len(sent) + sent)


class _Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        """Left out: a connection the test cuts off is the test's to judge."""


@pytest.fixture
def engine(socket_path):
    engine = Engine(socket_path)
    handler = type("Answering", (_Answering,), {"engine": engine})
    with _Server(socket_path, handler) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        yield engine
        server.shutdown()
        thread.join(timeout=10)


def execute(engine, content, timeout=20.0):
    given = FileBody(io.BytesIO(b"a line\n" + content), len(content), start=7)
    return DockerWithInput(engine.path).execute_from("dbuuida1", COMMAND, given, timeout)


def test_the_whole_input_arrives_and_the_output_and_exit_code_come_back(engine):
    engine.output, engine.exit_code = frame(2, b"an error") + frame(1, b" and more"), 1
    content = bytes(range(256)) * (3 * PIECE // 256) + b"the end"
    assert execute(engine, content) == Executed(1, b"an error and more", False)
    assert engine.given == content
    assert [(method, path) for method, path, _ in engine.asked] == [
        ("POST", f"{API}/containers/dbuuida1/exec"),
        ("POST", f"{API}/exec/abc123/start"),
        ("GET", f"{API}/exec/abc123/json"),
    ]
    assert engine.asked[0][2] == {
        "Cmd": COMMAND,
        "AttachStdin": True,
        "AttachStdout": True,
        "AttachStderr": True,
    }


def test_only_the_end_of_a_long_output_is_kept(engine):
    engine.output = frame(2, b"x" * ERRORS_CAP + b"the end")
    ran = execute(engine, b"made up")
    assert (len(ran.output), ran.output[-7:], ran.cut) == (ERRORS_CAP, b"the end", True)


def test_a_start_docker_refuses_fails(engine):
    engine.status = 409
    with pytest.raises(VendorFailed, match="409"):
        execute(engine, b"made up")


def test_an_input_cut_off_before_its_end_fails(engine):
    engine.reads_input = False
    with pytest.raises(VendorFailed):
        execute(engine, b"x" * (8 * PIECE))


def test_a_run_past_its_time_limit_fails(engine):
    with pytest.raises(VendorFailed, match="time limit"):
        execute(engine, b"made up", timeout=0.0)


def test_no_socket_fails(tmp_path):
    with pytest.raises(VendorFailed):
        execute(Engine(str(tmp_path / "none.sock")), b"made up")
