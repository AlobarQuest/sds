"""Whether the Warden's retry may be added, from what the record holds: it names a kept stuck entry,
or a kept reply at Release, at its work, stage, round, and call name (D-127, D-144, D-145). Whether
waiting work is past its time limit is the Warden's act's check, not the record's: the record holds
no time limits."""

from collections.abc import Iterable

from sds.orchestrator.entries import Entry, Replied, Retried, Stuck

NAMES_NO_STUCK = (
    "it names no stuck entry in the record at its work, stage, and round, and no reply at Release"
)


def refusal_of_retried(kept: Iterable[Entry], retried: Retried) -> str | None:
    """Why it's refused, without repeating its call name. A retry is always at Release, so a reply
    at its stage is a reply at Release."""
    place = (retried.work, retried.stage, retried.round, retried.call_name)
    for entry in kept:
        if (
            isinstance(entry, Stuck | Replied)
            and (
                entry.work,
                entry.stage,
                entry.round,
                entry.name,
            )
            == place
        ):
            return None
    return NAMES_NO_STUCK
