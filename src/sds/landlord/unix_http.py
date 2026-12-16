"""HTTP over a Unix socket, with the standard library alone: how the landlord reaches Docker's
Engine API, whose socket's path is a setting."""

import http.client
import socket


class UnixConnection(http.client.HTTPConnection):
    """An HTTP connection to the server listening on the Unix socket at `path`."""

    def __init__(self, path: str, timeout: float) -> None:
        super().__init__("localhost", timeout=timeout)
        self._path = path

    def connect(self) -> None:
        connected = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        connected.settimeout(self.timeout)
        try:
            connected.connect(self._path)
        except OSError:
            connected.close()
            raise
        self.sock = connected
