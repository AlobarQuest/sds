"""A server on this machine that never answers, or answers a byte at a time for as long as it's
let, and a thread whose longest wait shows whether anything froze the process. Nothing here is
real, and nothing leaves the machine.
"""

import socket
import ssl
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from ipaddress import IPv4Address
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

ADDRESS = "127.0.0.1"
# Far more often than any limit a test sets, so only a limit on the whole ends the wait.
A_BYTE_EVERY = 0.05
BEAT_EVERY = 0.01


class SlowServer:
    """For each connection, reads once, sends `first`, and then sends `byte` over and over, or
    stays silent when there's none. Used as a context manager."""

    def __init__(
        self, first: bytes = b"", byte: bytes = b"", tls: ssl.SSLContext | None = None
    ) -> None:
        self._first = first
        self._byte = byte
        self._tls = tls
        self._closing = threading.Event()
        self._listening = socket.create_server((ADDRESS, 0))
        self.port: int = self._listening.getsockname()[1]
        self.asked: list[bytes] = []
        # Set once a client has gone away.
        self.left = threading.Event()

    def __enter__(self) -> "SlowServer":
        threading.Thread(target=self._accept, daemon=True).start()
        return self

    def __exit__(self, *_: object) -> None:
        self._closing.set()
        self._listening.close()

    def _accept(self) -> None:
        while not self._closing.is_set():
            try:
                connection, _ = self._listening.accept()
            except OSError:
                return  # The test closed the server.
            threading.Thread(target=self._serve, args=(connection,), daemon=True).start()

    def _serve(self, connection: socket.socket) -> None:
        try:
            if self._tls is not None:
                connection = self._tls.wrap_socket(connection, server_side=True)
            with connection:
                self.asked.append(connection.recv(65536))
                connection.sendall(self._first)
                while self._byte and not self._closing.wait(A_BYTE_EVERY):
                    connection.sendall(self._byte)
                while connection.recv(65536):
                    pass  # Silent until the client goes away.
        except OSError:
            pass  # The client went away, which is what a limit does.
        self.left.set()


def certificate_in(folder: Path) -> Path:
    """A made-up certificate for this machine, and its key, in one file."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "made-up")])
    now = datetime.now(UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(hours=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(IPv4Address(ADDRESS))]), critical=False
        )
        .sign(key, hashes.SHA256())
    )
    path = folder / "made-up.pem"
    path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        + certificate.public_bytes(serialization.Encoding.PEM)
    )
    return path


class Beating:
    """A second thread that beats while the test waits. `longest` is its longest time between two
    beats, in seconds."""

    def __init__(self) -> None:
        self.longest = 0.0
        self._ending = threading.Event()
        self._thread = threading.Thread(target=self._beat, daemon=True)

    def __enter__(self) -> "Beating":
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._ending.set()
        self._thread.join()

    def _beat(self) -> None:
        last = time.monotonic()
        while not self._ending.wait(BEAT_EVERY):
            now = time.monotonic()
            self.longest = max(self.longest, now - last)
            last = now


def seconds_of(act: Callable[[], object]) -> float:
    """How long `act` takes."""
    start = time.monotonic()
    act()
    return time.monotonic() - start
