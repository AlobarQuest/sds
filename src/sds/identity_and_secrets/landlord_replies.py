"""What every one of the landlord's asks shares: the name an ask is for, its headers, the
landlord's one refusal, how an expiry is read, and how the placed landlord credential is read. Each
ask's own contract is in its own file: the GitHub token's in `landlord`, the deploy's in
`landlord_deploy`, the set's in `landlord_set`, the launch's start and remove in
`landlord_launch`, its run and close in `landlord_launch_run`, its read-out in
`landlord_launch_read`, its write in `landlord_launch_write`, the creates' in
`landlord_create_reply` and the three `landlord_create_*` files it names, the restart's in
`landlord_restart`, the logs' in `landlord_logs`, the backup's in `landlord_backup`, the
migration run's in `landlord_migrate`, and a role's password's in `landlord_role_password`.

- The module: the landlord caller is part of the secret store module (D-130), so a call that asks
  the landlord is a module call to `MODULE`. Each call's reply names its answer by its value as
  `ANSWER`, and a refusal by its value as `REFUSED_KEY` (`refusal_named` reads it back).

- The name: the landlord's for one of the client's resources, a lowercase DNS label
  (`RESOURCE_NAME`), sent as `RESOURCE`. A name of another shape is refused, `not_a_name`, before
  anything is sent.
- `403`: exactly `{"refused": "not_on_the_list"}`, the landlord's one refusal: the name isn't on
  the client's list. It's one reason, so a refusal never tells a client that another's name exists.
  A create alone may also refuse with `{"refused": "over_share"}`: what it asks would take the
  client past its share of the server (`landlord_create_reply`). A backup alone may also refuse
  with `{"refused": "not_postgres"}` or `{"refused": "too_large"}` (`landlord_backup`). A place
  alone may also refuse with `{"refused": "no_id_program"}`: the container's image can't take a
  placed secret (`landlord_place`). A deploy and a migration run alone may also refuse with
  `{"refused": "commit_not_on_branch"}`: the commit isn't on the branch the hosting deploys the
  app from (`landlord_deploy`, `landlord_migrate`). A migration run alone may also refuse with
  `{"refused": "wrong_database"}`, the app's own settings name a database other than the one asked,
  or `{"refused": "build_failed"}`, the commit's image was built and the build failed
  (`landlord_migrate`).
- Sending: each ask is one `POST` of its JSON body through the outbound guard to the landlord's
  container on the private network it shares with the instances (`private_hosts`), with a permit for
  its own path alone (`post_permit`), the credential only in the Authorization header
  (`send_ask`).
- An expiry: ISO 8601 with a zone, sent as `EXPIRES_AT` (`zoned_time` reads it).
- The landlord credential: the landlord generates it while it creates the instance (D-126), in one
  shape, `LANDLORD_CREDENTIAL`: `sdsl_` and 43 characters of base64url (32 random bytes, without
  padding). The shape is declared once, in the checks foundation's list of secret shapes, so the
  record's screen knows it. It's read from where it's placed at each ask (`read_credential`, over
  `placed_file`'s contract), and a placed credential of another shape is refused before anything
  is sent.
"""

import json
import re
from collections.abc import Mapping
from datetime import datetime
from enum import Enum
from typing import Final, TypeGuard

from sds.checks.json_object import object_from
from sds.checks.secret_shapes import LANDLORD_CREDENTIAL
from sds.identity_and_secrets.named import named
from sds.identity_and_secrets.outbound import (
    NoAnswer,
    Outbound,
    Permit,
    Refused,
    Reply,
    seconds,
)
from sds.identity_and_secrets.placed_file import PlacedCredential, read_placed
from sds.identity_and_secrets.private_hosts import is_a_private_name
from sds.identity_and_secrets.values import SecretValue, scrub

MODULE: Final = "secret-store"
RESOURCE: Final = "resource"
RESOURCE_NAME: Final = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
REFUSED_STATUS: Final = 403
REFUSED_KEY: Final = "refused"
ANSWER: Final = "answer"
EXPIRES_AT: Final = "expires_at"
HEADERS: Final = {"Content-Type": "application/json", "User-Agent": "sds-landlord-caller/1"}


class Refusal(Enum):
    NOT_ON_THE_LIST = "not_on_the_list"
    NOT_A_NAME = "not_a_name"
    OVER_SHARE = "over_share"
    NOT_POSTGRES = "not_postgres"
    TOO_LARGE = "too_large"
    NO_ID_PROGRAM = "no_id_program"
    COMMIT_NOT_ON_BRANCH = "commit_not_on_branch"
    WRONG_DATABASE = "wrong_database"
    BUILD_FAILED = "build_failed"


def is_a_name(resource: object) -> TypeGuard[str]:
    return isinstance(resource, str) and RESOURCE_NAME.fullmatch(resource) is not None


def read_credential(placed: PlacedCredential) -> SecretValue | str:
    """The placed landlord credential's value, or the reason it couldn't be read, which never holds
    it. A value not of `LANDLORD_CREDENTIAL` couldn't be read."""
    return read_placed(placed, "the landlord credential", LANDLORD_CREDENTIAL)


def is_the_refusal(body: bytes) -> bool:
    """Whether a `403` reply's body is exactly the landlord's one refusal."""
    return object_from(body) == {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value}


def refusal_among(body: bytes, refusals: frozenset[Refusal]) -> Refusal | None:
    """The refusal a `403` reply's body is exactly, when it's one of `refusals`; otherwise None."""
    given = object_from(body)
    if given is None or set(given) != {REFUSED_KEY}:
        return None
    refusal = refusal_named(given[REFUSED_KEY])
    return refusal if refusal in refusals else None


def refusal_named(value: object) -> Refusal | None:
    """The refusal whose value is `value`, or None when no refusal has it."""
    return named(Refusal, value)


def zoned_time(text: object) -> datetime | None:
    """The ISO 8601 time with a zone that `text` is, or None when it isn't one."""
    if not isinstance(text, str):
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        # Not swallowed: text that isn't a time is couldn't check, which the caller gives.
        return None
    return parsed if parsed.utcoffset() is not None else None


def post_permit(host: str, path: str) -> Permit:
    """A permit for one `POST` to `path` on `host`, and nothing else."""

    def permit(method: str, asked_host: str, asked_path: str) -> bool:
        return (method, asked_host, asked_path) == ("POST", host, path)

    return permit


def send_ask(
    outbound: Outbound,
    host: str,
    path: str,
    permit: Permit,
    credential: SecretValue,
    body: Mapping[str, object],
    timeout: float,
) -> Reply | str:
    """The landlord's reply to one `POST` of `body` to `path`, or the reason there's none to
    check."""
    try:
        return outbound.send(
            "POST",
            host,
            path,
            query=(),
            headers=HEADERS,
            permit=permit,
            credential=credential,
            body=json.dumps(body).encode(),
            timeout=timeout,
        )
    except (Refused, ValueError) as refusal:
        # Not swallowed: the guard refused before sending, so nothing was checked.
        return f"the guard refused the ask: {refusal}"
    except NoAnswer as failure:
        # Not swallowed: no answer is couldn't check, with the guard's reason.
        return f"the landlord gave no answer: {failure}"


class Asker:
    """Sends the landlord's asks for a caller. The credential is read from where it's placed at
    each ask, and no copy is kept; it goes only into the Authorization header, through the
    outbound guard with a permit for the ask's own path alone, and is scrubbed from every reason
    (rule 23). The guard never sends a POST twice; asking again is the caller's choice."""

    def __init__(
        self, host: str, credential: PlacedCredential, outbound: Outbound, *, timeout: float
    ) -> None:
        if not is_a_private_name(host):
            raise ValueError("the landlord's host is its container's name, with no port")
        if not callable(getattr(credential, "read", None)):
            raise ValueError("an asker takes where its credential is placed, as a source")
        if not isinstance(outbound, Outbound):
            raise ValueError("an asker sends through the outbound guard")
        self._host = host
        self._credential = credential
        self._outbound = outbound
        self._timeout = seconds(timeout)

    def __repr__(self) -> str:
        return f"Asker({self._host})"

    def ask(self, path: str, body: Mapping[str, object]) -> Reply | str:
        """The landlord's reply to one `POST` of `body` to `path`, or the reason there's none to
        check, which never holds the credential."""
        credential = read_credential(self._credential)
        if isinstance(credential, str):
            return credential
        permit = post_permit(self._host, path)
        reply = send_ask(self._outbound, self._host, path, permit, credential, body, self._timeout)
        return scrub(reply, [credential]) if isinstance(reply, str) else reply
