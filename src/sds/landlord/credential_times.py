"""When the landlord made each client's credential, and whether one is past its age (rules 21, 24).

The time each credential was made is in a file of its own beside the hashes (`times_beside`): a JSON
object, each credential's hash to the time, with its zone. It's kept by the hash, not the client, so
a time is never taken for another client's credential, or for a later one of the same client's. It's
apart from the hashes since the last release's landlord refuses a hashes file with anything more in
it, and leaves a file it doesn't know as it is.

`credential_ages` is passed when every credential in the hashes is younger than the limit. One at
the limit or older is failed. One with no time, a time that can't be read, or a time that hasn't
come yet couldn't check: it's never taken as a young one. So is one made before the landlord kept
these times, or by a landlord that doesn't. The heartbeat sends what it says beside the landlord's
health (`sds.landlord.__main__`), so each is an alert until `issue_credential` makes that client a
new one. Nothing here makes one. A reason names the client, and never holds a hash (rule 23).
"""

import json
from collections.abc import Collection, Mapping
from datetime import datetime, timedelta
from pathlib import Path
from typing import Final

from sds.checks.json_object import object_from
from sds.checks.result import Answer, Result, combine
from sds.landlord.credentials import HashesError, read_hashes
from sds.landlord.replace_file import replace_file

CREDENTIAL_AGES: Final = "credential_ages"
_TIMES: Final = "credential-times.json"


class TimesError(Exception):
    """The times can't be read whole. The message says what's wrong, and holds no hash."""


def times_beside(hashes: Path) -> Path:
    return hashes.with_name(_TIMES)


def read_times(path: Path) -> dict[str, object]:
    """What the file keeps for each hash, unread; empty when there's no file."""
    try:
        text = path.read_text()
    except FileNotFoundError:
        # Not swallowed: no file is no time known, which each credential's age then says.
        return {}
    except (OSError, UnicodeDecodeError) as error:
        raise TimesError(f"the times can't be read: {type(error).__name__}") from None
    times = object_from(text)
    if times is None:
        raise TimesError("the times aren't one JSON object")
    return times


def write_times(
    path: Path, times: Mapping[str, object], known: Collection[str], made: str, at: datetime
) -> None:
    """Replaces the file with the times of the `known` hashes, and `at` for the one just `made`."""
    kept = {hashed: time for hashed, time in times.items() if hashed in known}
    replace_file(path, json.dumps(kept | {made: at.isoformat()}, indent=2, sort_keys=True).encode())


def credential_ages(hashes: Path, limit: timedelta, now: datetime) -> Result:
    """Every client's credential's age, as one result whose reason names each that isn't young."""
    try:
        hashes.stat()
        by_client = read_hashes(hashes)
        times = read_times(times_beside(hashes))
    except FileNotFoundError:
        # Not swallowed: with no hashes file, no credential was made, so none is old.
        return Result(CREDENTIAL_AGES, Answer.PASSED)
    except OSError as error:
        # Not swallowed: said as couldn't check, by its type alone.
        reason = f"the hashes can't be read: {type(error).__name__}"
        return Result(CREDENTIAL_AGES, Answer.COULDNT_CHECK, reason)
    except (HashesError, TimesError) as error:
        # Not swallowed: said as couldn't check. Neither's text holds a hash.
        return Result(CREDENTIAL_AGES, Answer.COULDNT_CHECK, str(error))
    each = [
        _age(client, times.get(hashed), limit, now) for client, hashed in sorted(by_client.items())
    ]
    if not each:
        return Result(CREDENTIAL_AGES, Answer.PASSED)
    reason = "; ".join(one.reason for one in each if one.reason)
    return Result(CREDENTIAL_AGES, combine(CREDENTIAL_AGES, each).answer, reason)


def _age(client: str, kept: object, limit: timedelta, now: datetime) -> Result:
    made = _time(kept)
    if made is None or made > now:
        why = "isn't known" if kept is None else "can't be read, or hasn't come yet"
        reason = f"when {client}'s credential was made {why}"
        return Result(client, Answer.COULDNT_CHECK, reason)
    if now - made >= limit:
        reason = (
            f"{client}'s credential, made at {made.isoformat()}, is {limit.days} days old or more"
        )
        return Result(client, Answer.FAILED, reason)
    return Result(client, Answer.PASSED)


def _time(kept: object) -> datetime | None:
    if not isinstance(kept, str):
        return None
    try:
        made = datetime.fromisoformat(kept)
    except ValueError:
        # Not swallowed: a time of another shape is one that can't be read, which None says.
        return None
    return None if made.utcoffset() is None else made
