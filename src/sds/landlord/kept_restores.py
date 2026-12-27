"""The last good restore of each of a client's databases, which the landlord keeps in its own state
(`journal`), and the command that prints them. A person or the server's kit runs it inside the
landlord's own container, as its user:

    python -m sds.landlord.kept_restores --client <name> [--app <uuid>]

`restore` keeps one each time a restore passed, whole, in place of the one before: the client, the
database by the landlord's name for it, the backup's SHA-256, and when it passed. One it can't keep
isn't a pass.

The command changes nothing. It prints one line, a JSON object:

- `client`, as it was asked for;
- `restores`, each `{"database", "sha256", "time"}`;
- `damaged`, the databases whose kept restore can't be read, so nobody takes one for a restore that
  was never done;
- `proofs`, with `--app`, each database of that app's takeover whose backup was restored to prove it
  (`backup_proof`), `{"database", "answer", "reason"}`, by the database's uuid.

Its last log line gives the answer: passed, exit 0, or couldn't check, exit 3. No line holds a
backup's content or a credential (rule 23).
"""

import json
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.landlord_backup import SHA256_HEX
from sds.identity_and_secrets.landlord_replies import is_a_name, zoned_time
from sds.landlord.journal import CLIENT, Journal, JournalError
from sds.landlord.settings import SettingError, settings_from
from sds.landlord.take_over_run import CouldntCheck, Parser, ended

CHECK: Final = "the restores the landlord keeps"
DATABASE: Final = "database"
SHA256: Final = "sha256"
TIME: Final = "time"
PROOF_KEYS: Final = (DATABASE, "answer", "reason")


@dataclass(frozen=True)
class Restored:
    """A good restore of a backup, by its SHA-256, of `client`'s `database`, at `time`."""

    client: str
    database: str
    sha256: str
    time: datetime


def keep(journal: Journal, restored: Restored) -> None:
    """Keeps `restored` as its database's last good one, or `JournalError`."""
    record = {
        CLIENT: restored.client,
        DATABASE: restored.database,
        SHA256: restored.sha256,
        TIME: restored.time.isoformat(),
    }
    journal.write_restore(restored.client, restored.database, record)


def main(arguments: Sequence[str], environment: Mapping[str, str]) -> int:
    try:
        parser = Parser(prog="python -m sds.landlord.kept_restores", description="Print restores")
        parser.add_argument("--client", required=True, help="the client whose databases they're of")
        parser.add_argument("--app", help="the uuid of an app taken over, to print its proofs too")
        asked = parser.parse_args(arguments)
        if not is_a_name(asked.client) or not (asked.app is None or is_a_name(asked.app)):
            raise CouldntCheck("the client or the app isn't a lowercase name")
        shown = shown_of(Journal(settings_from(environment).state), asked.client, asked.app)
        print(json.dumps(shown), flush=True)
        result = Result(CHECK, Answer.PASSED, examined=f"{len(shown['restores'])} restores")
    except (CouldntCheck, SettingError, JournalError) as error:
        # Not swallowed: said as couldn't check. None of the three gives a value.
        result = Result(CHECK, Answer.COULDNT_CHECK, str(error))
    return ended("restores shown", result)


def shown_of(journal: Journal, client: str, app: str | None) -> dict[str, Any]:
    """What the command prints of `client`'s, with the proofs of `app`'s takeover if given."""
    restores, damaged = [], []
    for file in journal.restore_files():
        if file.client != client:
            continue
        record = file.record or {}
        if _is_whole(record, client, file.name):
            restores.append({key: record[key] for key in (DATABASE, SHA256, TIME)})
        else:
            damaged.append(file.name)
    proofs = [] if app is None else _proofs(journal, client, app)
    return {CLIENT: client, "restores": restores, "damaged": damaged, "proofs": proofs}


def _is_whole(record: Mapping[str, Any], client: str, database: str) -> bool:
    sha256 = record.get(SHA256)
    return (
        set(record) == {CLIENT, DATABASE, SHA256, TIME}
        and (record[CLIENT], record[DATABASE]) == (client, database)
        and isinstance(sha256, str)
        and SHA256_HEX.fullmatch(sha256) is not None
        and zoned_time(record[TIME]) is not None
    )


def _proofs(journal: Journal, client: str, app: str) -> list[dict[str, str]]:
    kept = journal.read_take_over(client, app)
    if kept is None:
        return []
    proofs = kept.get("proofs")
    if not isinstance(proofs, list) or not all(
        isinstance(each, dict) and all(isinstance(each.get(key), str) for key in PROOF_KEYS)
        for each in proofs
    ):
        raise JournalError("a takeover's list doesn't hold its databases' proofs")
    return [{key: each[key] for key in PROOF_KEYS} for each in proofs]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], os.environ))
