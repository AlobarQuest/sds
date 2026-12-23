"""Intake's "something happened" door for a secret SDS makes for itself that's due to be rotated
(house rules 1 and 2; rules 4, 21, 24, and 30).

Two facts come in here, each from a module: the secret is exposed (house rule 1), or it's past its
rotation age (house rule 2, reported by `rotation_lane`). Each starts one work of the kind
`ROTATION`, whose first entry is the fact itself, a `SecretToRotate`: it names the client and no
member, and no member's record holds it (HQ's answer to B2, 2026-12-16). The work is named from the
client and the fact's own name, so the same fact sent again finds the work it started and adds
nothing (rule 21).

What arrives is checked before the record sees it (rule 30): it's a `RotationFact`, by a module, at
a time with a zone, its secret one SDS rotates (`ROTATED`), and its client and fact's name text the
record can keep. A secret that already has a rotation open, one that isn't finished, closed, or
cancelled, finds that work and starts no second one, so two rotations never switch one secret at
once: stopped or stuck work is open, and the Warden is raised to it already. An exposure that finds
another exposure's rotation open, whose switch wasn't asked for yet, finds that work too: it
replaces the value that's exposed. One that finds any other rotation open is couldn't check instead:
that work may have switched to the value that's exposed, and its client isn't told of this exposure
(rule 24), so the exposure is reported again once it ends. No answer repeats what the fact held."""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from sds.identity_and_secrets.inventory import ROTATED
from sds.identity_and_secrets.rotation_record import switch_asked_at
from sds.intake.answers import IntakeAnswer, Refusal, couldnt_check, refused, started
from sds.intake.keeping import (
    KEY_TEXT_BYTES,
    WORK_KEYS,
    has_a_zone,
    is_text,
    over_a_cap,
    refusal_of,
    refusal_of_adding,
    wrong_or_blank,
)
from sds.intake.something_happened import FACTS_WORK
from sds.members_and_directives.kinds_of_change import ROTATION
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Entry, SecretToRotate, WhyRotate
from sds.orchestrator.place import rotation_of, where_it_stands
from sds.orchestrator.stages import Stage


def names_a_rotation(work: str) -> bool:
    """Whether `work` has the shape `rotation_work` gives: two parts after `FACTS_WORK`."""
    if not work.startswith(FACTS_WORK):
        return False
    try:
        parts = json.loads(work.removeprefix(FACTS_WORK))
    except ValueError:
        # Not swallowed: a name of another shape isn't a rotation's.
        return False
    return isinstance(parts, list) and len(parts) == 2


@dataclass(frozen=True)
class RotationFact:
    """A fact that a secret SDS makes for itself is due to be rotated, as it arrives. `fact` is the
    fact's own name, such as when it was found exposed; nothing here is checked until the door
    checks it."""

    client: str
    secret: str
    why: WhyRotate
    fact: str
    by: Actor
    at: datetime


class RotationWorks(Protocol):
    def works(self) -> Sequence[str]:
        """The name of every work the record holds, as `sds.record.work_list.WorkList` gives."""
        ...

    def entries(self, work: str) -> Sequence[Entry]: ...

    def add(self, entry: Entry) -> None: ...


def rotation_work(client: str, fact: str) -> str:
    """The name of the work a secret's fact starts. It has two parts after `FACTS_WORK`, where a
    member's fact has three, so the two never share a name."""
    return FACTS_WORK + json.dumps([client, fact], ensure_ascii=False)


def a_secret_to_rotate(works: RotationWorks, reported: object) -> IntakeAnswer:
    """Starts the rotation the fact calls for, or finds the work already rotating its secret: stored
    with that work; or refused, or couldn't check, with why."""
    if type(reported) is not RotationFact:
        return refused(Refusal.NOT_WHOLE, f"it's a {type(reported).__name__}")
    if wrong := _not_whole(reported):
        return refused(Refusal.NOT_WHOLE, wrong)
    if reported.by.kind is not ActorKind.MODULE:
        return refused(Refusal.NOT_BY_A_MODULE)
    first = _first(reported)
    if isinstance(first, IntakeAnswer):
        return first
    try:
        open_work = _open_rotation(works, first)
        answers_it = open_work is None or _replaces(works, open_work, first)
    except Exception as error:
        # Not swallowed: the answer is couldn't check, naming the error's type. Not its text,
        # which can repeat an entry.
        return couldnt_check(f"the record's works couldn't be read: {type(error).__name__}")
    if not answers_it:
        return couldnt_check(
            "another rotation of the secret is open, and may have switched to the value that is"
            " exposed: the exposure is reported again once that work ends"
        )
    if open_work is not None:
        return started(open_work.work)
    try:
        works.add(first)
    except Exception as error:
        # Not swallowed: each error gives its answer by name, and none repeats what it holds.
        return refusal_of_adding(error, Refusal.ANOTHER_WORK)
    return started(first.work)


def _replaces(works: RotationWorks, open_work: SecretToRotate, first: SecretToRotate) -> bool:
    """Whether the open rotation answers this fact too. An exposure's does while its switch wasn't
    asked for: the value that's exposed is the one it replaces, and its client is told of it."""
    if first.why is not WhyRotate.EXPOSED or open_work.work == first.work:
        return True
    if open_work.why is not WhyRotate.EXPOSED:
        return False
    return switch_asked_at(tuple(works.entries(open_work.work))) is None


def _not_whole(reported: RotationFact) -> str:
    """Names the first field that's wrong, and never its value. Empty: none is."""
    by = reported.by
    return wrong_or_blank(
        ("its client", is_text(reported.client)),
        ("its secret", reported.secret in ROTATED),
        ("why", type(reported.why) is WhyRotate),
        ("its name", is_text(reported.fact)),
        ("its actor", type(by) is Actor and type(by.kind) is ActorKind and is_text(by.name)),
        ("its time", type(reported.at) is datetime and has_a_zone(reported.at)),
    )


def _first(reported: RotationFact) -> SecretToRotate | IntakeAnswer:
    """The work's first entry, or what the record would refuse of it, or of its work's name."""
    work = rotation_work(reported.client, reported.fact)
    over = over_a_cap(("work's name", work, KEY_TEXT_BYTES))
    if over is not None:
        return over
    try:
        first = SecretToRotate(
            work=work,
            stage=Stage.INTAKE,
            round=1,
            by=reported.by,
            at=reported.at,
            client=reported.client,
            secret=reported.secret,
            why=reported.why,
            fact=reported.fact,
            kind=ROTATION.name,
        )
        refusal = refusal_of(first, WORK_KEYS)
    except Exception as error:
        # Not swallowed: the answer is couldn't check, and it names the error. Not its text,
        # which can repeat what the fact held.
        return couldnt_check(f"the fact's work couldn't be read whole: {type(error).__name__}")
    return first if refusal is None else refusal


def _open_rotation(works: RotationWorks, first: SecretToRotate) -> SecretToRotate | None:
    """The first entry of the work that rotates the same secret and isn't finished, closed, or
    cancelled: this fact's own work, already started, or another. None when there's none."""
    for work in tuple(works.works()):
        if not work.startswith(FACTS_WORK):
            continue
        entries = tuple(works.entries(work))
        rotating = rotation_of(work, entries)
        if rotating is None or rotating.secret != first.secret:
            continue
        place = where_it_stands(work, entries)
        if place is None or not (place.finished or place.ended is not None):
            return rotating
    return None
