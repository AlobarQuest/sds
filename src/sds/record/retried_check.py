"""Whether the Warden's retry may be added, from what the record holds: it names a kept entry of a
kind `RETRY_NAMES` gives for its stage, at its work, stage, round, and name. At Propose that's a
draft's try; at Make, a stuck entry or a reply (D-165); at Verify, a reply; at Release, a stuck
entry or a reply (D-127, D-144, D-145); at Watch and report, a stuck entry (D-158) or a reply
(D-157 A); and at each from Make on, a stop (D-153). A retry whose name is a stop's
(`Retried.names_a_stop`) names a stop alone, and any other names a draft's try, a stuck entry, or a
reply. Whether waiting work is past its time limit, whether the
reply it names is a failed health read the Warden may retry, or whether the stopped work had ended,
is the Warden's act's check, not the record's: the record holds no time limits, and a retry that
lifts nothing has no effect."""

from collections.abc import Iterable

from sds.orchestrator.entries import (
    RETRY_NAMES,
    DraftTried,
    Entry,
    Replied,
    Retried,
    Stopped,
    stages_said,
)


def _naming(kind: type[Entry]) -> str:
    """The stages where a retry names an entry of this kind."""
    return stages_said(stage for stage, names in RETRY_NAMES.items() if kind in names)


NAMES_NOTHING_TO_RETRY = (
    f"it names neither a kept stuck entry nor a kept reply at {_naming(Replied)}, nor a kept try "
    f"of a draft at {_naming(DraftTried)}, nor a kept stop at {_naming(Stopped)}, at its work, "
    "stage, round, and name"
)


def refusal_of_retried(kept: Iterable[Entry], retried: Retried) -> str | None:
    """Why it's refused, without repeating its name."""
    names = RETRY_NAMES[retried.stage]
    if retried.names_a_stop:
        names = (Stopped,)
    else:
        names = tuple(kind for kind in names if kind is not Stopped)
    place = (retried.work, retried.stage, retried.round, retried.name)
    for entry in kept:
        if isinstance(entry, names) and (entry.work, entry.stage, entry.round, entry.name) == place:
            return None
    return NAMES_NOTHING_TO_RETRY
