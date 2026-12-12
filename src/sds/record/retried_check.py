"""Whether the Warden's retry may be added, from what the record holds: it names a kept entry of a
kind `RETRY_NAMES` gives for its stage, at its work, stage, round, and name. At Release that's a
stuck entry or a reply (D-127, D-144, D-145); at Watch and report, a stuck entry (D-158) or a stop
(D-153). Whether waiting work is past its time limit, or whether the stopped work had ended, is the
Warden's act's check, not the record's: the record holds no time limits, and a retry that lifts
nothing has no effect."""

from collections.abc import Iterable

from sds.orchestrator.entries import RETRY_NAMES, Entry, Retried

NAMES_NOTHING_TO_RETRY = (
    "it names neither a kept stuck entry nor a kept reply at Release, nor a kept stuck entry or "
    "stop at Watch and report, at its work, stage, round, and name"
)


def refusal_of_retried(kept: Iterable[Entry], retried: Retried) -> str | None:
    """Why it's refused, without repeating its name."""
    names = RETRY_NAMES[retried.stage]
    place = (retried.work, retried.stage, retried.round, retried.name)
    for entry in kept:
        if isinstance(entry, names) and (entry.work, entry.stage, entry.round, entry.name) == place:
            return None
    return NAMES_NOTHING_TO_RETRY
