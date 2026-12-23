"""The landlord's contract for backing up one of the client's databases (D-171), stated here once,
and its caller, part of the secret store module's landlord caller (D-130). What every ask shares,
the name, the refusals, and how an ask is sent (`Asker`), is in `landlord_replies`.

- The ask: one `POST` to `BACKUP_PATH` on the landlord's host, with the body
  `{"resource": "<name>", "ask_id": "<ask id>"}` and nothing else. The name is the landlord's for
  one of the client's databases; the instance sends no host, database name, or credential. The ask
  id names this one backup: a lowercase DNS label, such as a uuid, which the caller makes once for
  each backup it means and sends again each time it asks again. An ask id of another shape is the
  caller's mistake and raises `ValueError` before anything is sent.
- `200`: backed up. Exactly `{"resource", "ask_id", "time", "size", "sha256", "key"}`: the name and
  the ask id asked; the time the dump began, ISO 8601 with a zone; the dump's size in bytes, a
  whole number of at least 1; its SHA-256, 64 lowercase hex; and the key the dump is stored under in
  the client's own bucket, `object_key` of the name, the time, and the ask id. Asked again with the
  same ask id, the landlord gives the first reply and dumps nothing again (rule 21).
- `403`: refused, exactly `{"refused": <refusal>}`: `not_on_the_list`, the landlord's one refusal;
  `not_postgres` for a database of another engine; or `too_large` for a dump past the landlord's
  cap on a dump's size.
- Anything else couldn't check, and the landlord's text never reaches a reason.

The landlord runs one backup at a time across all its clients, so an ask can wait for another's, up
to the landlord's own limit; past it the answer is couldn't check, and asking again with the same
ask id is safe. The landlord answers once the dump is stored, which can take as long as that wait
and its time limits on the dump and the upload, so the caller's `Asker` is given `BACKUP_TIMEOUT`,
longer than the landlord's code allows them all together, with room for retention's list and
deletes after the upload. The landlord's area can't be imported here, so its tests hold the timeout
above its limits.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from typing import Final, NoReturn

from sds.checks.json_object import object_from
from sds.identity_and_secrets.landlord_launch import check_rest
from sds.identity_and_secrets.landlord_replies import (
    REFUSED_KEY,
    REFUSED_STATUS,
    RESOURCE,
    Asker,
    Refusal,
    is_a_name,
    refusal_named,
    zoned_time,
)

BACKUP_PATH: Final = "/v1/backup"
ASK_ID_KEY: Final = "ask_id"
TIME_KEY: Final = "time"
SIZE_KEY: Final = "size"
SHA256_KEY: Final = "sha256"
KEY_KEY: Final = "key"
BACKUP_KEYS: Final = frozenset({RESOURCE, ASK_ID_KEY})
BACKED_UP_KEYS: Final = frozenset({RESOURCE, ASK_ID_KEY, TIME_KEY, SIZE_KEY, SHA256_KEY, KEY_KEY})
BACKED_UP_STATUS: Final = 200
BACKUP_REFUSALS: Final = frozenset(
    {Refusal.NOT_ON_THE_LIST, Refusal.NOT_POSTGRES, Refusal.TOO_LARGE}
)
SHA256_HEX: Final = re.compile(r"[0-9a-f]{64}")
# Seconds: the landlord's wait for another backup (120), its most for one dump (3600), its upload's
# limit (900), and three minutes.
BACKUP_TIMEOUT: Final = 4800.0
# The time in an object's key: UTC, to the second, with no character a URL escapes.
KEY_TIME: Final = "%Y%m%dT%H%M%SZ"
KEY_SUFFIX: Final = ".dump"


class Backup(Enum):
    BACKED_UP = "backed up"
    REFUSED = "refused"
    COULDNT_CHECK = "couldn't check"

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare it with `is`")


@dataclass(frozen=True)
class BackedUp:
    """One stored backup, as the landlord's reply gives it."""

    resource: str
    time: datetime
    size: int
    sha256: str
    key: str


@dataclass(frozen=True)
class BackupAnswer:
    """Backed up gives the backup; refused gives the refusal; couldn't check gives a reason. Each
    gives nothing else."""

    answer: Backup
    backup: BackedUp | None = None
    refusal: Refusal | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Backup) or not isinstance(self.reason, str):
            raise ValueError("an answer is a `Backup`, and its reason is text")
        if (self.answer is Backup.BACKED_UP) is not isinstance(self.backup, BackedUp):
            raise ValueError("backed up gives the backup; the others give none")
        check_rest(self.answer is Backup.REFUSED, self.answer is Backup.COULDNT_CHECK, self)

    def __bool__(self) -> NoReturn:
        raise TypeError("an ask has three answers; compare its `answer` with `is`")


def backup_body(resource: str, ask_id: str) -> dict[str, str]:
    """The ask's body, which the reply echoes."""
    return {RESOURCE: resource, ASK_ID_KEY: ask_id}


def object_key(resource: str, time: datetime, ask_id: str) -> str:
    """The key a backup of `resource` begun at `time` for `ask_id` is stored under."""
    return f"{resource}/{time.astimezone(UTC).strftime(KEY_TIME)}.{ask_id}{KEY_SUFFIX}"


def key_time(resource: str, key: str) -> datetime | None:
    """The time in `key`, when it's exactly `object_key` of `resource`, a time, and an ask id;
    None for any other key."""
    found = re.fullmatch(
        rf"{re.escape(resource)}/([0-9]{{8}}T[0-9]{{6}}Z)\.([a-z0-9-]+){re.escape(KEY_SUFFIX)}", key
    )
    if found is None or not is_a_name(found[2]):
        return None
    try:
        time = datetime.strptime(found[1], KEY_TIME).replace(tzinfo=UTC)
    except ValueError:
        # Not swallowed: a key whose time isn't one isn't a backup's, which None says.
        return None
    return time if object_key(resource, time, found[2]) == key else None


def backup_answer_from(status: int, body: bytes, resource: str, ask_id: str) -> BackupAnswer:
    """The answer the landlord's reply gives to the ask `ask_id` to back up `resource`."""
    if status == BACKED_UP_STATUS:
        backed_up = _backed_up(object_from(body), resource, ask_id)
        if backed_up is None:
            return couldnt_back_up("the landlord's backup isn't of the contract")
        return BackupAnswer(Backup.BACKED_UP, backup=backed_up)
    if status == REFUSED_STATUS:
        given = object_from(body)
        refusal = (
            refusal_named(given.get(REFUSED_KEY)) if given and set(given) == {REFUSED_KEY} else None
        )
        if refusal not in BACKUP_REFUSALS:
            return couldnt_back_up("the landlord's 403 reply isn't one of the backup's refusals")
        return BackupAnswer(Backup.REFUSED, refusal=refusal)
    return couldnt_back_up(f"the landlord answered {status}, which its contract doesn't name")


def _backed_up(given: dict | None, resource: str, ask_id: str) -> BackedUp | None:
    if given is None or set(given) != BACKED_UP_KEYS:
        return None
    if (given[RESOURCE], given[ASK_ID_KEY]) != (resource, ask_id):
        return None
    time, size, sha256 = zoned_time(given[TIME_KEY]), given[SIZE_KEY], given[SHA256_KEY]
    if time is None or type(size) is not int or size < 1:
        return None
    if not isinstance(sha256, str) or SHA256_HEX.fullmatch(sha256) is None:
        return None
    if given[KEY_KEY] != object_key(resource, time, ask_id):
        return None
    return BackedUp(resource, time, size, sha256, given[KEY_KEY])


def couldnt_back_up(reason: str) -> BackupAnswer:
    return BackupAnswer(Backup.COULDNT_CHECK, reason=reason)


class BackupCaller:
    """Asks the landlord to back up one of the client's databases, through `asker`."""

    def __init__(self, asker: Asker) -> None:
        if not isinstance(asker, Asker):
            raise ValueError("a caller sends through an `Asker`")
        self._asker = asker

    def __repr__(self) -> str:
        return f"BackupCaller({self._asker!r})"

    def back_up(self, resource: str, ask_id: str) -> BackupAnswer:
        """Asks the landlord to back up the client's database it names `resource`, once for
        `ask_id`. Asking again with the same ask id is safe and dumps nothing more."""
        if not is_a_name(ask_id):
            raise ValueError("an ask id is a lowercase DNS label, such as a uuid")
        if not is_a_name(resource):
            return BackupAnswer(Backup.REFUSED, refusal=Refusal.NOT_A_NAME)
        reply = self._asker.ask(BACKUP_PATH, backup_body(resource, ask_id))
        if isinstance(reply, str):
            return couldnt_back_up(reply)
        return backup_answer_from(reply.status, reply.body, resource, ask_id)
