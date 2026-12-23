"""Docker's exec with a standard input, which a restore and a role's new password need: a dump goes
to `pg_restore` in the database's container from its file, a piece at a time, with nothing copied
into the container (`vendors.RestoringDocker`).

Docker's `exec start` takes the command's input on the request's own connection, after its body. The
end of the input is the end of what this side sends, so the connection is closed one way and the
command's output is still read the other.
"""

import http.client
import json
import socket
import time
from collections.abc import Sequence

from sds.identity_and_secrets.outbound import FileBody
from sds.landlord.docker import API, ERRORS_CAP, STARTED, Docker, _tail
from sds.landlord.unix_http import UnixConnection
from sds.landlord.vendors import Executed, VendorFailed


class DockerWithInput(Docker):
    def execute_from(
        self, name: str, command: Sequence[str], given: FileBody, timeout: float
    ) -> Executed:
        asked = {"AttachStdin": True, "AttachStdout": True, "AttachStderr": True}
        exec_id = self._exec(name, {"Cmd": list(command)} | asked)
        try:
            output, cut = self._fed(exec_id, given, time.monotonic() + timeout)
        except (OSError, http.client.HTTPException) as error:
            raise VendorFailed(f"Docker gave no answer: {type(error).__name__}") from None
        return Executed(self._exit_code(exec_id), output, cut)

    def _fed(self, exec_id: str, given: FileBody, deadline: float) -> tuple[bytes, bool]:
        """Starts the exec, sends it `given`, and gives the end of what it wrote."""
        connection = UnixConnection(self._socket, _left(deadline))
        try:
            connection.connect()
            # Held here, since the connection lets go of it once the reply has no length.
            sent_on = connection.sock
            headers = {"Content-Type": "application/json"}
            path = f"{API}/exec/{exec_id}/start"
            connection.request("POST", path, body=json.dumps(STARTED).encode(), headers=headers)
            with http.client.HTTPResponse(sent_on, method="POST") as reply:
                reply.begin()
                if reply.status != 200:
                    raise VendorFailed(f"Docker answered {reply.status} to an exec with an input")
                for piece in given.pieces():
                    sent_on.settimeout(_left(deadline))
                    sent_on.sendall(piece)
                sent_on.shutdown(socket.SHUT_WR)
                sent_on.settimeout(_left(deadline))
                return _tail(reply, ERRORS_CAP)
        finally:
            connection.close()


def _left(deadline: float) -> float:
    left = deadline - time.monotonic()
    if left <= 0:
        raise VendorFailed("the command ran past its time limit")
    return left
