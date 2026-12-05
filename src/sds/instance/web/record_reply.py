"""The read route's reply: what `sds.record.read_the_record` gives, as one JSON object.

`works` lists each work the client may see, in the read's order: its name, its member (`client` and
`name`), its entries, where it stands, and its proposal versions. `unread` lists each work that
couldn't be read, by its name and why: the `Unreadable` member's name. Its error goes only in the
read route's log line.

- Each entry is its row, as `sds.record.rows.row_of` gives it, with `at` in ISO 8601 with its zone.
- Where a work stands is its stage, its round, and whether it's finished, stopped, cancelled, or
  closed, or null when it hasn't entered the flow. Its entries say the rest.
- Each version gives its number, its content, its fingerprint as `sha256:<hex>`, and whether the
  client may answer it now. When the client can't, `refusal` names the `CantAnswer` member, or
  `CouldntRead` by its class name alone, since its reason can repeat what the record holds.
"""

from typing import Any

from sds.decide.answering import CantAnswer
from sds.orchestrator.cancelling import CouldntRead
from sds.orchestrator.entries import Entry
from sds.orchestrator.place import Place
from sds.record.read_the_record import ShownVersion, ShownWork, UnreadWork
from sds.record.rows import row_of


def reply_of(works: tuple[ShownWork | UnreadWork, ...]) -> dict[str, Any]:
    """Raises what `row_of` raises for an entry that can't be put in a row."""
    return {
        "works": [_work(work) for work in works if type(work) is ShownWork],
        "unread": [
            {"work": work.work, "why": work.why.name} for work in works if type(work) is UnreadWork
        ],
    }


def _work(work: ShownWork) -> dict[str, Any]:
    return {
        "work": work.work,
        "member": {"client": work.member.client, "name": work.member.name},
        "entries": [_entry(entry) for entry in work.entries],
        "place": _place(work.place),
        "versions": [_version(version) for version in work.versions],
    }


def _entry(entry: Entry) -> dict[str, object]:
    """The row's `at` is the moment in UTC; the wire gives it in the entry's own zone, the same
    moment, beside the row's `zone`."""
    return row_of(entry) | {"at": entry.at.isoformat()}


def _place(place: Place | None) -> dict[str, object] | None:
    if place is None:
        return None
    return {
        "stage": place.stage.value,
        "round": place.round,
        "finished": place.finished,
        "stopped": place.stopped is not None,
        "cancelled": place.cancelled is not None,
        "closed": place.closed is not None,
    }


def _version(version: ShownVersion) -> dict[str, object]:
    refusal = version.refusal
    return {
        "number": version.number,
        "content": version.content,
        "fingerprint": str(version.fingerprint),
        "may_answer": refusal is None,
        "refusal": _refusal_name(refusal),
    }


def _refusal_name(refusal: CantAnswer | CouldntRead | None) -> str | None:
    if refusal is None:
        return None
    if isinstance(refusal, CouldntRead):
        return CouldntRead.__name__
    return refusal.name
