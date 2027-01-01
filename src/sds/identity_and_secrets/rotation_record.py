"""The temporary secret a rotation's work holds, and the new value's fingerprint, read from its
record: the one home of where they're kept (the Warden, 2026-12-03: in the work's record, not in
settings). The old value's copy, and the old value's fingerprint. Whether the work's last switch
left it unknown which value Change Manager holds, when its switch was done, whether a rotation
hasn't ended, whether one that hasn't has asked for its switch, and how one stands
(`how_it_stands`). `ROTATING` is what the scans of every rotation need of each.

It reads only entries, so the stage contract can name the temporary secret as what Watch and report
may delete (rule 25) without importing a stage's code.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Final

from sds.identity_and_secrets.landlord_replies import MODULE
from sds.identity_and_secrets.rotation_call import (
    Outcome,
    Step,
    StepAnswer,
    ask,
    asked,
    read_reply,
)
from sds.identity_and_secrets.values import Fingerprint
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import Call, ModuleCall
from sds.orchestrator.entries import Called, Entry, Replied, SecretToRotate
from sds.orchestrator.place import rotation_of, where_it_stands
from sds.orchestrator.stages import Stage
from sds.record.work_list import Gist


def temporary_made(work: str, entries: Sequence[Entry]) -> str | None:
    """The temporary secret's ID that Make's latest done reply gave the work, or None when Make
    made none."""
    made = _made(work, entries)
    return None if made is None else made.temporary


def new_value_made(work: str, entries: Sequence[Entry]) -> Fingerprint | None:
    """The new value's fingerprint that Make's latest done reply gave the work, or None when Make
    made none."""
    made = _made(work, entries)
    return None if made is None else made.new


def _made(work: str, entries: Sequence[Entry]) -> StepAnswer | None:
    """Make's latest done answer for the work. A reply a person gave never counts (rule 16)."""
    rotation = rotation_of(work, entries)
    if rotation is None:
        return None
    asks = {
        (entry.round, entry.call.name): entry.call.ask
        for entry in entries
        if isinstance(entry, Called)
        and (entry.work, entry.stage) == (work, Stage.MAKE)
        and isinstance(entry.call, ModuleCall)
        and entry.call.module == MODULE
    }
    found = None
    for entry in entries:
        if not (
            isinstance(entry, Replied)
            and (entry.work, entry.stage) == (work, Stage.MAKE)
            and asks.get((entry.round, entry.call_name)) == ask(Step.MAKE, rotation.secret)
            and entry.stood_in_for is None
            and entry.by.kind is ActorKind.MODULE
        ):
            continue
        answer = read_reply(Step.MAKE, rotation.secret, None, entry.reply.data)
        if answer.outcome is Outcome.DONE:
            found = answer
    return found


def kept_made(work: str, entries: Sequence[Entry]) -> str | None:
    """The ID of the old value's copy that Release's latest done keep gave the work, or None when
    it kept none."""
    keep = keep_done(work, entries)
    return None if keep is None else keep.kept


def keep_done(work: str, entries: Sequence[Entry], round: int | None = None) -> StepAnswer | None:
    """Release's latest done keep for the work, in `round` when it's given, or None: it holds the
    ID of the old value's copy, and the old value's fingerprint. A reply a person gave never counts
    (rule 16)."""
    keeps = {
        (entry.round, entry.call.name): entry.call.ask
        for entry in entries
        if isinstance(entry, Called)
        and (entry.work, entry.stage) == (work, Stage.RELEASE)
        and round in (None, entry.round)
        and isinstance(entry.call, ModuleCall)
        and entry.call.module == MODULE
        and _step_of(entry.call.ask) is Step.KEEP
    }
    found = None
    for entry in entries:
        if not (
            isinstance(entry, Replied)
            and entry.stage is Stage.RELEASE
            and (entry.round, entry.call_name) in keeps
            and entry.stood_in_for is None
            and entry.by.kind is ActorKind.MODULE
        ):
            continue
        step, secret, temporary = asked(keeps[(entry.round, entry.call_name)])
        answer = read_reply(step, secret, temporary, entry.reply.data)
        if answer.outcome is Outcome.DONE:
            found = answer
    return found


def switch_left_unsure(work: str, entries: Sequence[Entry]) -> bool:
    """Whether the work's last switch call has no reply from the module itself, or a reply other
    than done or failed: the value Change Manager holds may then be the new one while the secret
    holds the old, so the temporary secret is the only other copy of what Change Manager holds."""
    switches = [
        entry
        for entry in entries
        if isinstance(entry, Called)
        and (entry.work, entry.stage) == (work, Stage.RELEASE)
        and isinstance(entry.call, ModuleCall)
        and entry.call.module == MODULE
        and _step_of(entry.call.ask) is Step.SWITCH
    ]
    if not switches:
        return False
    last = switches[-1]
    assert isinstance(last.call, ModuleCall)
    step, secret, temporary = asked(last.call.ask)
    replies = [
        read_reply(step, secret, temporary, entry.reply.data).outcome
        for entry in entries
        if isinstance(entry, Replied)
        and (entry.work, entry.stage, entry.round) == (work, Stage.RELEASE, last.round)
        and entry.call_name == last.call.name
        and entry.stood_in_for is None
        and entry.by.kind is ActorKind.MODULE
    ]
    return not replies or replies[-1] not in (Outcome.DONE, Outcome.FAILED)


def switch_may_be_running(work: str, entries: Sequence[Entry]) -> bool:
    """Whether the work's last switch call has no reply yet: the module may be at it, or done with
    it and its reply not in the record."""
    asks = [entry for entry in entries if isinstance(entry, Called) and is_a_switch(entry.call)]
    if not asks:
        return False
    last = (asks[-1].round, asks[-1].call.name)
    return not any(
        isinstance(entry, Replied) and (entry.round, entry.call_name) == last for entry in entries
    )


def is_a_switch(call: Call) -> bool:
    """Whether the call asks the secret store module to switch to a rotation's new value."""
    return (
        isinstance(call, ModuleCall) and call.module == MODULE and _step_of(call.ask) is Step.SWITCH
    )


def is_under_way(work: str, entries: Sequence[Entry], secret: str) -> bool:
    """Whether the work is a rotation of `secret` that hasn't ended. One that was closed or
    cancelled at Make or later goes on to Watch and report, and ends there."""
    rotation = rotation_of(work, entries)
    if rotation is None or rotation.secret != secret:
        return False
    place = where_it_stands(work, entries)
    return place is None or not (place.finished or place.ends_at_once)


def switch_asked_at(entries: Sequence[Entry]) -> datetime | None:
    """When the last switch among `entries` was asked for, or None when none was."""
    asks = switches_asked_at(entries)
    return asks[-1] if asks else None


def switches_asked_at(entries: Sequence[Entry]) -> tuple[datetime, ...]:
    """When each switch among `entries` was asked for, in order."""
    return tuple(
        entry.at for entry in entries if isinstance(entry, Called) and is_a_switch(entry.call)
    )


def has_begun(entries: Sequence[Entry]) -> bool:
    """Whether a rotation has asked for anything: its first ask is Make's, and is in the record
    before it's sent."""
    return any(isinstance(entry, Called) for entry in entries)


def switched_at(work: str, entries: Sequence[Entry]) -> datetime | None:
    """When the module itself last answered a switch of the work done, or None: the time the secret
    took its new value (house rule 2)."""
    switches = {
        (entry.round, entry.call.name): entry.call.ask
        for entry in entries
        if isinstance(entry, Called)
        and (entry.work, entry.stage) == (work, Stage.RELEASE)
        and isinstance(entry.call, ModuleCall)
        and entry.call.module == MODULE
        and _step_of(entry.call.ask) is Step.SWITCH
    }
    found = None
    for entry in entries:
        if not (
            isinstance(entry, Replied)
            and entry.stage is Stage.RELEASE
            and (entry.round, entry.call_name) in switches
            and entry.stood_in_for is None
            and entry.by.kind is ActorKind.MODULE
        ):
            continue
        step, secret, temporary = asked(switches[(entry.round, entry.call_name)])
        if read_reply(step, secret, temporary, entry.reply.data).outcome is Outcome.DONE:
            found = entry.at
    return found


class Stands(Enum):
    """How a rotation stands. `STOPPED` isn't in its record: the command that shows one gives it
    (`sds.instance.rotate_secret`), for one that hasn't ended, or wasn't asked for."""

    ROTATED = "rotated"
    FAILED = "failed"
    NOT_ENDED = "not ended yet"
    STOPPED = "the Warden's stop isn't clear"


def how_it_stands(work: str, entries: Sequence[Entry]) -> tuple[Stands, str]:
    """How the rotation `work` stands, and why, in words that repeat nothing the record holds.

    Rotated is only one whose switch the module itself answered done, and whose work finished. One
    that waits for a person, that was ended, or that finished with no switch is failed: it won't
    rotate the secret by itself."""
    place = where_it_stands(work, entries)
    if place is None:
        return Stands.NOT_ENDED, "it hasn't started"
    at = place.stage.value
    waits = (
        (place.closed_by_the_warden, f"the Warden closed it at {at}"),
        (place.ended is not None, f"it was cancelled at {at}"),
        (place.stopped is not None, f"it's stopped at {at}"),
        (place.stuck is not None, f"it's stuck at {at}"),
        (place.held_unlifted is not None, f"it's held at {at}"),
    )
    failed = next((why for is_so, why in waits if is_so), None)
    if failed is not None:
        return Stands.FAILED, failed
    if not place.finished:
        return Stands.NOT_ENDED, f"it's at {at}"
    if switched_at(work, entries) is None:
        return Stands.FAILED, "it finished without a switch to a new value"
    return Stands.ROTATED, ""


@dataclass(frozen=True, kw_only=True)
class Rotating:
    """A rotation: its first entry, `opened`; whether it `has_begun`; when it first asked for a
    switch and when it last did, and when that was last answered done. `is_open` until it's
    finished, closed, or cancelled, stopped or stuck work included. `under_way` until it has ended:
    one closed or cancelled at Make or later goes on to Watch and report first. `may_begin` says
    that nothing ended or stopped it. `rotated` says that it finished with its switch done
    (`how_it_stands`)."""

    opened: SecretToRotate
    has_begun: bool
    switch_first_asked_at: datetime | None
    switch_asked_at: datetime | None
    switched_at: datetime | None
    is_open: bool
    under_way: bool
    may_begin: bool
    rotated: bool

    def may_be_switching(self, secret: str) -> bool:
        """Whether it's a rotation of `secret` that has asked for its switch and hasn't ended. From
        that ask on, a new value may be placed while the secret still holds the old one. The ask is
        in the record before the module is asked, so none is missed."""
        return self.opened.secret == secret and self.under_way and self.switch_asked_at is not None


def _rotating(work: str, entries: Sequence[Entry]) -> Rotating | None:
    opened = rotation_of(work, entries)
    if opened is None:
        return None
    place, asks = where_it_stands(work, entries), switches_asked_at(entries)
    return Rotating(
        opened=opened,
        has_begun=has_begun(entries),
        switch_first_asked_at=asks[0] if asks else None,
        switch_asked_at=switch_asked_at(entries),
        switched_at=switched_at(work, entries),
        is_open=place is None or not (place.finished or place.ended is not None),
        under_way=is_under_way(work, entries, opened.secret),
        may_begin=place is None or (place.ended is None and place.stopped is None),
        rotated=how_it_stands(work, entries)[0] is Stands.ROTATED,
    )


ROTATING: Final = Gist("a rotation, and how far it has come", _rotating)


def _step_of(text: str) -> Step | None:
    try:
        step, _, _ = asked(text)
    except ValueError:
        # Not swallowed: an ask of another shape isn't a rotation's step.
        return None
    return step
