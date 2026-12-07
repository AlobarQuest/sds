"""Whether the Warden's retry may be added, from what the record holds."""

from collections.abc import Iterable

from sds.orchestrator.entries import Entry, Retried, Stuck

NAMES_NO_STUCK = "it names no stuck entry in the record at its work, stage, and round"


def refusal_of_retried(kept: Iterable[Entry], retried: Retried) -> str | None:
    """Why it's refused, without repeating its call name."""
    place = (retried.work, retried.stage, retried.round, retried.call_name)
    for entry in kept:
        if isinstance(entry, Stuck) and (entry.work, entry.stage, entry.round, entry.name) == place:
            return None
    return NAMES_NO_STUCK
