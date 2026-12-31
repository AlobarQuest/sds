"""Intake's "something happened" door for a secret SDS makes for itself that's due to be rotated
(house rules 1 and 2; rules 4, 21, 24, and 30).

Two facts come in here, each from a module: the secret is exposed (house rule 1), or it's past its
rotation age (house rule 2, reported by `rotation_lane`). Each starts one work of the kind
`ROTATION`, whose first entry is the fact itself, a `SecretToRotate`: it names the client and no
member, and no member's record holds it (HQ's answer to B2, 2026-12-16). The work is named from the
client and the fact's own name, so the same fact sent again finds the work it started and adds
nothing (rule 21).

What arrives is checked before the record sees it (rule 30): it's a `RotationFact`, by a module, at
a time with a zone, its secret one SDS rotates (`ROTATED`), its reason that it's exposed or past its
age (`REPORTED`), its client and fact's name text the record can keep, and its client the one whose
instance this is. A fact about another client is refused, and an instance whose client can't be read
is couldn't check, so nothing is kept for either.

A rotation is open until it's finished, closed, or cancelled: stopped or stuck work is open, and the
Warden is raised to it already. A secret past its age that has any rotation open finds that work and
starts none. An exposure (rule 24) finds only an open rotation that's for an exposure and hasn't
asked for its switch: that one replaces the value that's exposed, and its client is told. Beside any
other it starts a rotation of its own, since the open one may have switched to the value that's
exposed. That one waits its turn, so two rotations never act on one secret at once
(`sds.orchestrator.beside_a_rotation`). It rotates the secret again even when the open one hadn't
switched: that's always safe. A rotation that can't be read keeps no exposure out. No answer repeats
what the fact held."""

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Protocol

import structlog

from sds.identity_and_secrets.inventory import ROTATED
from sds.identity_and_secrets.rotation_record import ROTATING
from sds.intake.answers import (
    ANOTHER_CLIENT,
    IntakeAnswer,
    Refusal,
    couldnt_check,
    refused,
    started,
)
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
from sds.members_and_directives.people import Client
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Entry, SecretToRotate, WhyRotate
from sds.orchestrator.stages import Stage
from sds.record.work_list import Gist, UnreadWork

# Why a module reports a secret. The record reads one more reason, the Warden's own ask, one release
# before anything writes it (rule 29).
REPORTED: Final = frozenset({WhyRotate.EXPOSED, WhyRotate.PAST_ITS_AGE})
NO_CLIENT: Final = "whose instance this is couldn't be read"
LOG = structlog.get_logger(__name__)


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
    def gists[T](
        self, gist: Gist[T], named: Callable[[str], bool] | None = None
    ) -> Mapping[str, T | UnreadWork]:
        """As `sds.record.work_list.WorkList.gists` says."""
        ...

    def add(self, entry: Entry) -> None: ...


def rotation_work(client: str, fact: str) -> str:
    """The name of the work a secret's fact starts. It has two parts after `FACTS_WORK`, where a
    member's fact has three, so the two never share a name."""
    return FACTS_WORK + json.dumps([client, fact], ensure_ascii=False)


def a_secret_to_rotate(works: RotationWorks, client: object, reported: object) -> IntakeAnswer:
    """Starts the rotation the fact calls for, or finds the open one that answers it: stored with
    that work; or refused, or couldn't check, with why. `client` is the `Client` whose instance this
    is; anything else is one that couldn't be read."""
    if type(reported) is not RotationFact:
        return refused(Refusal.NOT_WHOLE, f"it's a {type(reported).__name__}")
    if wrong := _not_whole(reported):
        return refused(Refusal.NOT_WHOLE, wrong)
    if reported.by.kind is not ActorKind.MODULE:
        return refused(Refusal.NOT_BY_A_MODULE)
    if type(client) is not Client:
        return couldnt_check(NO_CLIENT)
    if reported.client != client.name:
        return refused(Refusal.NOT_A_MEMBER, ANOTHER_CLIENT)
    first = _first(reported)
    if isinstance(first, IntakeAnswer):
        return first
    try:
        answers_it = _the_open_one(works, first)
    except Exception as error:
        # Not swallowed: the answer is couldn't check, naming the error's type. Not its text,
        # which can repeat an entry.
        return couldnt_check(f"the record's works couldn't be read: {type(error).__name__}")
    if answers_it is not None:
        return started(answers_it)
    try:
        works.add(first)
    except Exception as error:
        # Not swallowed: each error gives its answer by name, and none repeats what it holds.
        return refusal_of_adding(error, Refusal.ANOTHER_WORK)
    return started(first.work)


def _not_whole(reported: RotationFact) -> str:
    """Names the first field that's wrong, and never its value. Empty: none is."""
    by = reported.by
    return wrong_or_blank(
        ("its client", is_text(reported.client)),
        ("its secret", reported.secret in ROTATED),
        ("why", type(reported.why) is WhyRotate and reported.why in REPORTED),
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


def _the_open_one(works: RotationWorks, first: SecretToRotate) -> str | None:
    """The open rotation of the same secret that answers the fact: this fact's own work, already
    started, or another. None when there's none."""
    exposed = first.why is WhyRotate.EXPOSED
    for work, its in works.gists(ROTATING, names_a_rotation).items():
        if isinstance(its, UnreadWork):
            if not exposed:
                raise its.error
            # The exposure is recorded whatever this work is.
            LOG.error("a rotation couldn't be read", work=work, error=type(its.error).__name__)
            continue
        if its is None or its.opened.secret != first.secret or not its.is_open:
            continue
        replaces_it = its.opened.why is WhyRotate.EXPOSED and its.switch_asked_at is None
        if work == first.work or not exposed or replaces_it:
            return work
    return None
