"""A stand-in landlord, a placed credential, and made-up values. Nothing here is real.

The stand-in answers from the contracts in `sds.identity_and_secrets.landlord`,
`sds.identity_and_secrets.landlord_deploy`, `sds.identity_and_secrets.landlord_set`,
`sds.identity_and_secrets.landlord_launch`, `sds.identity_and_secrets.landlord_launch_run`,
`sds.identity_and_secrets.landlord_launch_read`, `sds.identity_and_secrets.landlord_launch_write`,
and `sds.identity_and_secrets.landlord_place`: it imports each ask's path, the request's keys,
the reply's keys, and the refusal, and holds no second copy of them. It stands where the HTTPS
sender stands, under the real outbound guard, so every request a test makes goes
through the guard and the caller's real permit.
"""

import base64
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import pytest

from sds.identity_and_secrets.landlord import (
    EXPIRES_AT,
    GITHUB_TOKEN_PATH,
    REFUSED_KEY,
    REFUSED_STATUS,
    REPOSITORY,
    RESOURCE,
    TOKEN,
    TOKEN_STATUS,
    CredentialAnswer,
    LandlordCaller,
    Refusal,
)
from sds.identity_and_secrets.landlord_deploy import COMMIT_KEY, DEPLOY_PATH, STARTED_STATUS
from sds.identity_and_secrets.landlord_launch import (
    ENDED_STATUS,
    LAUNCH_KEY,
    REMOVE_PATH,
    REMOVE_STATUS,
    REPOSITORY_KEY,
    START_PATH,
    START_STATUS,
    TIME_LIMIT_KEY,
    launch_names,
)
from sds.identity_and_secrets.landlord_launch_read import (
    CONTENT_KEY,
    FILES_KEY,
    PATH_KEY,
    READ_PATH,
    READ_STATUS,
    REMOVED_KEY,
)
from sds.identity_and_secrets.landlord_launch_run import (
    CLOSE_PATH,
    CLOSED_STATUS,
    COMMAND_KEY,
    EXIT_CODE_KEY,
    FINISHED_STATUS,
    NETWORK_KEY,
    OUTPUT_CUT_KEY,
    OUTPUT_KEY,
    RUN_PATH,
    STEP_KEY,
    Network,
)
from sds.identity_and_secrets.landlord_launch_write import (
    BLOB_KEY,
    PATH_REFUSED_STATUS,
    WRITE_PATH,
    WRITTEN_STATUS,
)
from sds.identity_and_secrets.landlord_place import PLACE_PATH, PLACED_STATUS
from sds.identity_and_secrets.landlord_set import NAME_KEY, SET_PATH, SET_STATUS
from sds.identity_and_secrets.outbound import Outbound, Permit, Reply
from sds.identity_and_secrets.private_hosts import Private, PrivateHost
from sds.identity_and_secrets.store import Read
from sds.identity_and_secrets.values import SecretValue
from sds.modules.github.branch_writer import blob_id

# Joined when the tests run, so no file holds a whole made-up secret. It's of the landlord
# credential's shape: its prefix and 43 characters of base64url.
CREDENTIAL = (
    "sds" + "l_" + "-".join(("made", "up", "landlord", "credential", "for", "tests", "q7Ab0"))
)
GITHUB_TOKEN = "-".join(("made", "up", "github", "token"))
HOST = "landlord-a1"
THE_LANDLORD = PrivateHost(Private.LANDLORD, HOST)
TIMEOUT = 5.0
NOW = datetime(2026, 12, 5, 17, 0, tzinfo=UTC)
RESOURCE_NAME = "client-a-app"
EXPECTED = "client-a/app"
# A made-up commit: 40 lowercase hex characters.
MERGED = "c0ffee" * 6 + "abcd"
# GitHub's installation token lasts an hour; the contract's longest lifetime allows a little more.
GITHUB_LIFETIME = timedelta(hours=1)


@dataclass(frozen=True)
class Sent:
    method: str
    url: str
    headers: dict[str, str]
    body: bytes | None

    @property
    def host(self) -> str:
        return urlsplit(self.url).hostname or ""

    @property
    def path(self) -> str:
        return urlsplit(self.url).path

    @property
    def json(self) -> object:
        assert self.body is not None
        return json.loads(self.body)


def reply(status: int, body: object) -> Reply:
    """A reply with `body` as JSON, or as it is when it's already bytes."""
    return Reply(status, body if isinstance(body, bytes) else json.dumps(body).encode())


def token_body(
    token: str = GITHUB_TOKEN, repository: str = EXPECTED, expires_at: str | None = None
) -> dict[str, str]:
    """A token reply's body, in the contract's keys."""
    expiry = (NOW + GITHUB_LIFETIME).isoformat() if expires_at is None else expires_at
    return {TOKEN: token, REPOSITORY: repository, EXPIRES_AT: expiry}


@dataclass
class StandInLandlord:
    """Answers a POST to each contract's path from the credential it knows and one client's list:
    a new token for each token ask, started for each deploy ask, set for each set ask, placed for
    each place ask on a name on its list, the same
    launch for each start of the same work, round, and number until it's removed and ended after,
    and removed, then already gone, for each remove of a launch it started. It runs each step of a
    launch it started once, finishing it at once with exit code 0 and `output` in place of the
    command's output when that's given, and answers that run for each ask again; it closes a
    launch's network for good, closed again for each ask again; and it reads `files` out of a
    launch, the same for each ask again. It writes each step's files into a launch once, answering
    that write for each ask again, unless a path is in `refused_paths`: then it refuses the first
    such path and writes nothing. A run and a write share one sequence of steps, so a step asked
    again as either kind answers the act it already is. A launch removed is gone to all four. A
    reply in `replies` is given in place of its own, in turn, and an exception in `raises` is
    raised in place of any reply."""

    credential: str = CREDENTIAL
    repositories: dict[str, str] = field(default_factory=lambda: {RESOURCE_NAME: EXPECTED})
    replies: list[Reply] = field(default_factory=list)
    raises: Exception | None = None
    sent: list[Sent] = field(default_factory=list)
    launches: dict[tuple[object, ...], str] = field(default_factory=dict)
    removed: set[str] = field(default_factory=set)
    runs: dict[tuple[str, int], dict[str, object]] = field(default_factory=dict)
    closed: set[str] = field(default_factory=set)
    output: str | None = None
    files: list[dict[str, object]] = field(default_factory=list)
    writes: dict[tuple[str, int], dict[str, object]] = field(default_factory=dict)
    refused_paths: set[str] = field(default_factory=set)

    def answer(self, *replies: Reply) -> None:
        self.replies = list(replies)

    def __call__(self, method, url, headers, body, timeout, largest_body=None) -> Reply:
        self.sent.append(Sent(method, url, dict(headers), body))
        if self.raises is not None:
            raise self.raises
        if self.replies:
            return self.replies.pop(0)
        return self._own(method, url, headers, body)

    def _own(self, method, url, headers, body) -> Reply:
        path = urlsplit(url).path
        paths = (GITHUB_TOKEN_PATH, DEPLOY_PATH, SET_PATH, PLACE_PATH, START_PATH, REMOVE_PATH)
        if method != "POST" or path not in (*paths, RUN_PATH, CLOSE_PATH, READ_PATH, WRITE_PATH):
            return reply(404, {"error": "not found"})
        if headers.get("Authorization") != f"Bearer {self.credential}":
            return reply(401, {"error": "unknown credential"})
        asked = json.loads(body)
        if path == START_PATH:
            return self._start(asked)
        if path == REMOVE_PATH:
            return self._remove(asked[LAUNCH_KEY])
        if path in (RUN_PATH, CLOSE_PATH, READ_PATH, WRITE_PATH):
            return self._in_launch(path, asked)
        name = asked[RESOURCE]
        if name not in self.repositories:
            return reply(REFUSED_STATUS, {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value})
        if path == DEPLOY_PATH:
            return reply(STARTED_STATUS, {RESOURCE: name, COMMIT_KEY: asked[COMMIT_KEY]})
        if path == SET_PATH:
            return reply(SET_STATUS, {RESOURCE: name, NAME_KEY: asked[NAME_KEY]})
        if path == PLACE_PATH:
            return reply(PLACED_STATUS, {RESOURCE: name, NAME_KEY: asked[NAME_KEY]})
        token = f"{GITHUB_TOKEN}-{len(self.sent)}"
        return reply(TOKEN_STATUS, token_body(token, self.repositories[name]))

    def _start(self, asked: dict) -> Reply:
        if asked[REPOSITORY_KEY] not in self.repositories:
            return reply(REFUSED_STATUS, {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value})
        names = launch_names(asked)
        launch = self.launches.setdefault(tuple(names.values()), f"launch-{len(self.launches) + 1}")
        if launch in self.removed:
            return reply(ENDED_STATUS, names)
        expiry = NOW + timedelta(seconds=asked[TIME_LIMIT_KEY])
        return reply(START_STATUS, {LAUNCH_KEY: launch, **names, EXPIRES_AT: expiry.isoformat()})

    def _remove(self, launch: str) -> Reply:
        if launch not in self.launches.values():
            return reply(REFUSED_STATUS, {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value})
        status = ENDED_STATUS if launch in self.removed else REMOVE_STATUS
        self.removed.add(launch)
        return reply(status, {LAUNCH_KEY: launch})

    def _in_launch(self, path: str, asked: dict) -> Reply:
        launch = asked[LAUNCH_KEY]
        if launch not in self.launches.values():
            return reply(REFUSED_STATUS, {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value})
        if launch in self.removed:
            return reply(ENDED_STATUS, {LAUNCH_KEY: launch})
        if path == CLOSE_PATH:
            self.closed.add(launch)
            return reply(CLOSED_STATUS, {LAUNCH_KEY: launch})
        if path == READ_PATH:
            return reply(READ_STATUS, {LAUNCH_KEY: launch, FILES_KEY: self.files})
        # A launch's runs and writes share one sequence of steps, and each step is one act: a step
        # asked again, as either kind, answers the act it already is.
        step = (launch, asked[STEP_KEY])
        done = self.runs.get(step) or self.writes.get(step)
        if done is not None:
            return reply(WRITTEN_STATUS if step in self.writes else FINISHED_STATUS, done)
        if path == WRITE_PATH:
            return self._write(launch, asked)
        command = asked[COMMAND_KEY]
        run = self.runs.setdefault(
            (launch, asked[STEP_KEY]),
            {
                LAUNCH_KEY: launch,
                STEP_KEY: asked[STEP_KEY],
                COMMAND_KEY: command,
                EXIT_CODE_KEY: 0,
                OUTPUT_KEY: f"ran {' '.join(command)}" if self.output is None else self.output,
                OUTPUT_CUT_KEY: False,
                NETWORK_KEY: (Network.CLOSED if launch in self.closed else Network.OPEN).value,
            },
        )
        return reply(FINISHED_STATUS, run)

    def _write(self, launch: str, asked: dict) -> Reply:
        step: dict[str, object] = {LAUNCH_KEY: launch, STEP_KEY: asked[STEP_KEY]}
        files = asked[FILES_KEY]
        if (launch, asked[STEP_KEY]) not in self.writes:
            refused = [each[PATH_KEY] for each in files if each[PATH_KEY] in self.refused_paths]
            if refused:
                return reply(PATH_REFUSED_STATUS, step | {PATH_KEY: refused[0]})
        entries = [
            {PATH_KEY: each[PATH_KEY], REMOVED_KEY: True}
            if each.get(REMOVED_KEY) is True
            else {PATH_KEY: each[PATH_KEY], BLOB_KEY: blob_id(base64.b64decode(each[CONTENT_KEY]))}
            for each in files
        ]
        written = self.writes.setdefault((launch, asked[STEP_KEY]), step | {FILES_KEY: entries})
        return reply(WRITTEN_STATUS, written)


@dataclass
class Placed:
    """A placed credential that answers `answer`, or raises `raises`, and counts its reads."""

    answer: object = field(
        default_factory=lambda: CredentialAnswer(Read.THE_VALUE, SecretValue(CREDENTIAL))
    )
    raises: Exception | None = None
    reads: int = 0

    def read(self) -> object:
        self.reads += 1
        if self.raises is not None:
            raise self.raises
        return self.answer


def to_the_landlord(sender):
    """The outbound guard as the instance's entry point builds it, over `sender`."""
    return Outbound(sender, sleep=lambda _seconds: None, private=THE_LANDLORD)


class WatchedOutbound(Outbound):
    """The outbound guard, keeping each permit it's given so a test can ask it."""

    def __init__(self, sender) -> None:
        super().__init__(sender, sleep=lambda _seconds: None, private=THE_LANDLORD)
        self.permits: list[Permit] = []

    def send(self, method, host, path, **kwargs):
        self.permits.append(kwargs["permit"])
        return super().send(method, host, path, **kwargs)


@pytest.fixture
def landlord():
    return StandInLandlord()


@pytest.fixture
def placed():
    return Placed()


@pytest.fixture
def landlord_outbound(landlord):
    return WatchedOutbound(landlord)


@pytest.fixture
def caller(placed, landlord_outbound):
    return LandlordCaller(HOST, placed, landlord_outbound, timeout=TIMEOUT)


@pytest.fixture
def guard_refuses(landlord_outbound):
    """Gives the guard a permit that allows nothing, in place of the one each ask gives it."""
    send = landlord_outbound.send

    def refused(method, host, path, **kwargs):
        return send(method, host, path, **(kwargs | {"permit": lambda *_: False}))

    landlord_outbound.send = refused


@pytest.fixture
def ask(caller):
    """Asks `caller` for a token for `resource`, expecting `expected`, at `NOW`."""

    def asked(resource: object = RESOURCE_NAME, expected: str = EXPECTED, now: datetime = NOW):
        return caller.github_token(resource, expected, now)

    return asked


@pytest.fixture
def deploy(caller):
    """Asks `caller` to deploy the app named `resource` at `commit`."""

    def asked(resource: object = RESOURCE_NAME, commit: object = MERGED):
        return caller.deploy(resource, commit)

    return asked
