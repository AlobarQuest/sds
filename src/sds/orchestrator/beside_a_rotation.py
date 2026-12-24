"""Make beside another rotation of the same secret (house rules 1 and 2; rules 21 and 24).

An exposure is recorded as a rotation of its own also while another rotation of its secret is open
(`sds.intake.rotation`), and two rotations of one secret never act at once. A rotation acts from its
first ask, at Make, until it ends. So before that ask the conveyor reads the record, and the
rotation waits at Make, with its approval, while another one of its secret:

- acts and hasn't ended, stuck and stopped included, or closed and not yet done with its deletes; or
- hasn't asked for anything yet, was reported first, and can still go on, so that of two that are
  both waiting to begin, one begins.

A rotation that acts never waits here, so no two wait for each other. The one that waits has made no
value, and has read and written neither the secret nor a copy of it. The wait ends by itself. It's
under Make's time limit, past which the alarm raises the work with the reason.

A rotation that can't be read may be acting on the secret, so it holds back the rotations of its own
secret, or, when it can't be said which that is, of every one. The runner raises it by name.
"""

from collections.abc import Sequence

from sds.identity_and_secrets.rotation_record import ROTATING, Rotating, has_begun
from sds.intake.rotation import names_a_rotation
from sds.orchestrator.entries import Entry, SecretToRotate
from sds.orchestrator.place import rotation_of
from sds.record.work_list import UnreadWork, WorkList


def why_a_rotation_waits(work: str, entries: Sequence[Entry], works: WorkList) -> str | None:
    """Why the work waits before it first acts, or None when it doesn't, or isn't a rotation. Raises
    when the record can't be read."""
    rotation = rotation_of(work, entries)
    if rotation is None or has_begun(entries):
        return None
    for other, theirs in works.gists(ROTATING, names_a_rotation).items():
        if other == work:
            continue
        if isinstance(theirs, UnreadWork):
            opening = theirs.opening
            if not isinstance(opening, SecretToRotate) or opening.secret == rotation.secret:
                return f"the work waits at Make while {other} can't be read"
        elif theirs is not None and _goes_first(other, theirs, rotation):
            return f"the work waits at Make until {other}, another rotation of its secret, ends"
    return None


def _goes_first(other: str, theirs: Rotating, rotation: SecretToRotate) -> bool:
    if theirs.opened.secret != rotation.secret:
        return False
    if theirs.has_begun:
        return theirs.under_way
    return theirs.may_begin and (theirs.opened.at, other) < (rotation.at, rotation.work)
