"""The landlord's server: the standard library's threading HTTP server, over plain HTTP on the
private network it shares with the instances (`private_hosts`). It has no public address. One
request on each connection; nothing is ever redirected.

- `GET /health`: `200` `{"status": "live"}`.
- `GET /health/ready`: `200` when every check passed (`readiness`), or `503`: `status`, `ready` or
  `not ready`; each check's answer by its name: `firewall`, the last probe's (`launch_network`),
  `list` (`client_list`), `coolify`, its version's (`coolify_version`), and `docker_replies`,
  `coolify_replies`, `reaper`, and `disk` (`health_checks`); `state_backup`, the last good copy of
  its own state (`state_copy`), or `no backup`, which changes no status; `age_s`, the probe's age in
  seconds, null before the first; `heartbeat`, whether its address is placed (`heartbeat`);
  `credential_ages`, whether every client's credential is within its age (`credential_times`);
  `moves_held`, whether the networks each takeover's move names are held (`hold_moves`);
  `proxy_off`, whether the shared proxy is off every client's landlord network (`proxy_off`); and
  `apps_coolify_builds`, how many apps Coolify still builds, a number, or `couldn't count`
  (`app_sources`). None of the last five changes the status. It asks no vendor. While the list in
  place is bad, asks are still answered from the last good one. A reason is in the log line alone.
- `GET /version`: `200` with the commit it was built from, in the field the running-commit module
  reads (`COMMIT_FIELD`).
- `POST` to one of the asks' paths (`asks`, `launch_asks`, `create_asks`, `hosting_asks`,
  `backups`, `migrations`, `role_password`): the credential is checked first (`credentials`), and
  one it doesn't know is `401`; a hashes file that can't be read is `503`. So is every ask until
  Coolify's version is read and is a tested one (`coolify_version`).
  The body is then read: a length not given plainly as `Content-Length`, or a `Transfer-Encoding`,
  is `400`, and a length past `LARGEST_BODY` is `413`, unread; for the write ask, whose body holds
  files, past `LARGEST_WRITE_BODY`.
- Any other path is `404`, and another method on a known path `405`; a method it has no handler
  for is `501`, and a request it can't read `400`. Only these and an ask's own answers have a body:
  every other answer has none, so it tells a caller nothing.

Each request writes one JSON log line (`logs`): the method, the path when it's one served, the
status, the asking client and the resource by name, and a 503's reason. An error nothing else
answers is `500`, logged by its type alone. No line holds a header, a body, or a secret (rule 23).
"""

import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Final

from sds.checks.result import Answer as Found
from sds.identity_and_secrets.landlord_backup import BACKUP_PATH
from sds.identity_and_secrets.landlord_launch_read import MOST_FILES, MOST_READ_BYTES
from sds.identity_and_secrets.landlord_launch_write import WRITE_PATH
from sds.identity_and_secrets.landlord_migrate import MIGRATE_PATH
from sds.identity_and_secrets.landlord_role_password import ROLE_PASSWORD_PATH
from sds.landlord.answers import COULDNT_CHECK, MALFORMED, Answer
from sds.landlord.asks import ASKS, Landlord, answer_ask
from sds.landlord.backups import answer_backup_ask
from sds.landlord.create_asks import CREATE_ASKS, answer_create_ask
from sds.landlord.credential_times import CREDENTIAL_AGES
from sds.landlord.credentials import HashesError, read_hashes, who_is_asking
from sds.landlord.hold_moves import MOVES_HELD
from sds.landlord.hosting_asks import HOSTING_ASKS, answer_hosting_ask
from sds.landlord.launch_asks import LAUNCH_ASKS, answer_launch_ask
from sds.landlord.logs import log
from sds.landlord.migrations import answer_migrate_ask
from sds.landlord.proxy_off import PROXY_OFF
from sds.landlord.readiness import (
    NO_BACKUP,
    STATE_BACKUP,
    ages_of,
    apps_coolify_builds,
    readiness_of,
)
from sds.landlord.role_password import answer_role_password_ask
from sds.modules.running_commit.replies import COMMIT_FIELD

__all__ = ["LARGEST_BODY", "Landlord", "landlord_server"]

LARGEST_BODY: Final = 64 * 1024
# The write's files as base64, which gives 4 characters for each 3 bytes, and each entry's path and
# keys within the cap on any other body.
LARGEST_WRITE_BODY: Final = -(-MOST_READ_BYTES // 3) * 4 + MOST_FILES * LARGEST_BODY // 16
# How long a connection may take to send its request, in seconds.
READ_TIMEOUT: Final = 30
HEALTH: Final = "/health"
READY: Final = "/health/ready"
VERSION: Final = "/version"
READS: Final = frozenset({HEALTH, READY, VERSION})
DIGITS: Final = frozenset("0123456789")
ASK_PATHS: Final = frozenset(
    {
        *ASKS,
        *LAUNCH_ASKS,
        *CREATE_ASKS,
        *HOSTING_ASKS,
        BACKUP_PATH,
        MIGRATE_PATH,
        ROLE_PASSWORD_PATH,
    }
)


@dataclass(frozen=True)
class _Served:
    landlord: Landlord
    built_from: str


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    served: _Served

    def handle_error(self, request: object, client_address: object) -> None:
        # Not swallowed: an error outside a request's own handling, such as a connection the
        # client dropped, is logged by its type, since its text can hold what was sent.
        log("connection failed", error=type(sys.exception()).__name__)


class _Handler(BaseHTTPRequestHandler):
    server: _Server
    timeout = READ_TIMEOUT
    server_version = "sds-landlord"
    # HTTP/0.9 has no status line, so a request it can't read would get no answer at all.
    default_request_version = "HTTP/1.0"
    sys_version = ""

    def _serve(self) -> None:
        fields: dict[str, object] = {"method": self.command}
        if self.path in ASK_PATHS or self.path in READS:
            fields["path"] = self.path
        try:
            answer = self._answer(fields)
        except Exception as error:
            # Not swallowed: an error nothing else answers is a 500, logged by its type alone.
            answer = Answer(500)
            fields["error"] = type(error).__name__
        if answer.resource is not None:
            fields["resource"] = answer.resource
        if answer.reason:
            fields["reason"] = answer.reason
        # Written before the reply, so the line is there whether or not the reply reaches the
        # caller.
        log("request", status=answer.status, **fields)
        self._reply(answer)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _serve

    def _answer(self, fields: dict[str, object]) -> Answer:
        served = self.server.served
        if self.path in READS:
            if self.command != "GET":
                return Answer(405)
            if self.path == HEALTH:
                return Answer(200, {"status": "live"})
            if self.path == READY:
                return _ready(served.landlord)
            return Answer(200, {COMMIT_FIELD: served.built_from})
        if self.path not in ASK_PATHS:
            return Answer(404)
        if self.command != "POST":
            return Answer(405)
        try:
            hashes = read_hashes(served.landlord.hashes)
        except HashesError as error:
            return Answer(COULDNT_CHECK, reason=str(error))
        given = self.headers.get_all("Authorization") or []
        client = who_is_asking(given[0], hashes) if len(given) == 1 else None
        if client is None:
            return Answer(401)
        fields["client"] = client
        body = self._body(LARGEST_WRITE_BODY if self.path == WRITE_PATH else LARGEST_BODY)
        if isinstance(body, Answer):
            return body
        return _answered(served.landlord, self.path, client, body)

    def _body(self, largest: int) -> bytes | Answer:
        lengths = self.headers.get_all("Content-Length") or []
        length = lengths[0] if len(lengths) == 1 else ""
        if "Transfer-Encoding" in self.headers or not length or not set(length) <= DIGITS:
            return Answer(MALFORMED)
        if len(length) > len(str(largest)) or int(length) > largest:
            return Answer(413)
        body = self.rfile.read(int(length))
        return body if len(body) == int(length) else Answer(MALFORMED)

    def _reply(self, answer: Answer) -> None:
        body = b"" if answer.body is None else json.dumps(answer.body).encode()
        self.send_response(answer.status)
        if body:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        """Left out: `_serve` writes each request's one line."""

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        """The answer to a request the server refuses before `_serve`: one it can't read, or a
        method it has no handler for. Like every answer but an ask's, it has no body, and its
        message isn't sent or logged, since it can quote the request line."""
        log("request", status=int(code))
        self.close_connection = True
        self.send_response(code)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()

    def log_error(self, format: str, *args: object) -> None:
        # Its text can quote the request line, which can hold anything, so only the event goes.
        log("request refused before it was read")


def _ready(landlord: Landlord) -> Answer:
    found = readiness_of(landlord)
    whole, ages = found.whole, ages_of(landlord)
    moves, proxy = landlord.moves.look(), landlord.proxy_off.look()
    count, uncounted = apps_coolify_builds(landlord)
    ready = whole.answer is Found.PASSED
    body: dict[str, object] = {
        "status": "ready" if ready else "not ready",
        # Its check's answer takes this one's place once a backup is set.
        STATE_BACKUP: NO_BACKUP,
        **{name: each.answer.value for name, each in found.checks.items()},
        "age_s": None if found.age_s is None else round(found.age_s),
        "heartbeat": landlord.heartbeat.set_up().value,
        CREDENTIAL_AGES: ages.answer.value,
        MOVES_HELD: moves.answer.value,
        PROXY_OFF: proxy.answer.value,
        "apps_coolify_builds": count,
    }
    reasons = (*(each.reason for each in (whole, ages, moves, proxy)), uncounted)
    reason = "; ".join(each for each in reasons if each)
    return Answer(200 if ready else COULDNT_CHECK, body, reason=reason)


def _answered(landlord: Landlord, path: str, client: str, body: bytes) -> Answer:
    """The answer to `client`'s ask; couldn't check until Coolify's version is a tested one."""
    version = landlord.coolifys_version.look()
    if version.answer is not Found.PASSED:
        return Answer(COULDNT_CHECK, reason=version.reason)
    return _answerer(path)(landlord, path, client, body)


def _answerer(path: str) -> Callable[[Landlord, str, str, bytes], Answer]:
    """What answers an ask at `path`, one of `ASK_PATHS`."""
    if path in LAUNCH_ASKS:
        return answer_launch_ask
    if path in CREATE_ASKS:
        return answer_create_ask
    if path in HOSTING_ASKS:
        return answer_hosting_ask
    if path == BACKUP_PATH:
        return answer_backup_ask
    if path == MIGRATE_PATH:
        return answer_migrate_ask
    if path == ROLE_PASSWORD_PATH:
        return answer_role_password_ask
    return answer_ask


def landlord_server(
    address: tuple[str, int], landlord: Landlord, *, built_from: str
) -> ThreadingHTTPServer:
    """A server for `landlord` on `address`, not yet serving; `built_from` is its commit."""
    server = _Server(address, _Handler)
    server.served = _Served(landlord, built_from)
    return server
