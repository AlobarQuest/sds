"""Whether a stuck entry may be added, from what the record holds: a reply of its call name at its
work, stage, and round, at a stage in `STUCK_AT`: Make, Release, or Watch and report (D-127, D-158,
D-165)."""

from collections.abc import Iterable

from sds.orchestrator.entries import Entry, Replied, Stuck

NAMES_NO_REPLY = "it names no reply in the record at its work, stage, and round"


def refusal_of_stuck(kept: Iterable[Entry], stuck: Stuck) -> str | None:
    """Why it's refused, without repeating its call name."""
    place = (stuck.work, stuck.stage, stuck.round, stuck.call_name)
    for entry in kept:
        if (
            isinstance(entry, Replied)
            and (entry.work, entry.stage, entry.round, entry.name) == place
        ):
            return None
    return NAMES_NO_REPLY
