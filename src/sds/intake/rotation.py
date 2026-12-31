"""Intake's "something happened" door for a secret SDS makes for itself that's due to be rotated
(house rules 1 and 2; rules 4, 21, 24, and 30).

Two facts come in here from a module: the secret is exposed (house rule 1), or it's past its
rotation age (house rule 2, reported by `rotation_lane`). One comes from the Warden, and from no
one else: the Warden asks for it (house rule 2, through `wardens_ask`). Each starts one work of the
kind `ROTATION`, whose first entry is the fact itself, a `SecretToRotate`: it names the client and
no member, and no member's record holds it (HQ's answer to B2, 2026-12-16). The work is named from
the client and the fact's own name, so the same fact sent again finds the work it started and adds
nothing (rule 21).

What arrives is checked before the record sees it (rule 30): it's a `RotationFact`, by whom its
reason takes, at a time with a zone, its secret one SDS rotates (`ROTATED`), its client and fact's
name text the record can keep, and its client the one whose instance this is. A fact about another
client is refused, and an instance whose client can't be read is couldn't check, so nothing is kept
for either.

A rotation is open until it's finished, closed, or cancelled: stopped or stuck work is open, and the
Warden is raised to it already. A secret past its age that has any rotation open finds that work and
starts none. An exposure (rule 24) finds only an open rotation that's for an exposure and hasn't
asked for its switch: that one replaces the value that's exposed, and its client is told. Beside any
other it starts a rotation of its own, since the open one may have switched to the value that's
exposed. That one waits its turn, so two rotations never act on one secret at once
(`sds.orchestrator.beside_a_rotation`). It rotates the secret again even when the open one hadn't
switched: that's always safe. A rotation that can't be read keeps no exposure out.

The Warden's ask wants a value that's newer than the ask. So it finds its own work first, open or
ended, and starts nothing more. Then it finds any other rotation that asked for no switch before
`asked`: an open one, or one that has rotated the secret since. Beside one that asked for its switch
before that, the ask starts a rotation of its own, which waits its turn too. No answer repeats what
the fact held."""

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Protocol

import structlog

from sds.identity_and_secrets.inventory import ROTATED
from sds.identity_and_secrets.rotation_record import ROTATING, Rotating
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

NO_CLIENT: Final = "whose instance this is couldn't be read"
NOT_BY_THE_WARDEN: Final = "only the Warden asks for a rotation"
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
    fact's own name, such as when it was found exposed. `asked` is when the Warden asked, for the
    Warden's ask alone: an ask that's sent again keeps it, so it can be before `at`. Nothing here is
    checked until the door checks it."""

    client: str
    secret: str
    why: WhyRotate
    fact: str
    by: Actor
    at: datetime
    asked: datetime | None = None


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
    not_theirs = _not_theirs_to_give(reported)
    if not_theirs is not None:
        return not_theirs
    if type(client) is not Client:
        return couldnt_check(NO_CLIENT)
    if reported.client != client.name:
        return refused(Refusal.NOT_A_MEMBER, ANOTHER_CLIENT)
    first = _first(reported)
    if isinstance(first, IntakeAnswer):
        return first
    try:
        answers_it = _the_one_that_answers(works, first, reported.asked)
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
        ("why", type(reported.why) is WhyRotate),
        ("its name", is_text(reported.fact)),
        ("its actor", type(by) is Actor and type(by.kind) is ActorKind and is_text(by.name)),
        ("its time", type(reported.at) is datetime and has_a_zone(reported.at)),
        ("when it was asked", _asked_is_right(reported)),
    )


def _not_theirs_to_give(reported: RotationFact) -> IntakeAnswer | None:
    """The refusal of a reason given by anyone but who gives it: the Warden's ask is the Warden's,
    and any other reason is a module's."""
    kind = reported.by.kind
    if reported.why is WhyRotate.THE_WARDEN_ASKED:
        is_theirs = kind is ActorKind.WARDEN
        return None if is_theirs else refused(Refusal.NOT_WHOLE, NOT_BY_THE_WARDEN)
    return None if kind is ActorKind.MODULE else refused(Refusal.NOT_BY_A_MODULE)


def _asked_is_right(reported: RotationFact) -> bool:
    """Only the Warden's ask says when it was asked, and never a time to come."""
    asked = reported.asked
    if reported.why is not WhyRotate.THE_WARDEN_ASKED:
        return asked is None
    return type(asked) is datetime and has_a_zone(asked) and asked <= reported.at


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


def _the_one_that_answers(
    works: RotationWorks, first: SecretToRotate, asked: datetime | None
) -> str | None:
    """The rotation of the same secret that answers the fact: for the Warden's ask, this ask's own
    work, or else one with no switch before it; for any other, an open one. None when there's
    none."""
    rotations, unread = {}, []
    for work, its in works.gists(ROTATING, names_a_rotation).items():
        if isinstance(its, UnreadWork):
            unread.append(its)
        elif its is not None and its.opened.secret == first.secret:
            rotations[work] = its
    if asked is None:
        found = [work for work, its in rotations.items() if _answers(first, work, its)]
    elif first.work in rotations:
        found = [first.work]
    else:
        found = [work for work, its in rotations.items() if _is_newer_than(asked, its)]
        # One that has rotated the secret comes first: an open one may still fail.
        found.sort(key=lambda work: rotations[work].is_open)
    if found:
        return found[0]
    for each in unread:
        if first.why is not WhyRotate.EXPOSED:
            raise each.error
        # The exposure is recorded whatever this work is.
        LOG.error("a rotation couldn't be read", work=each.work, error=type(each.error).__name__)
    return None


def _is_newer_than(asked: datetime, its: Rotating) -> bool:
    """Whether the value the rotation gives the secret, or gave it, comes after the ask. It goes by
    the first switch asked for: a later one may only confirm the value that one put in place."""
    if not (its.is_open or its.rotated):
        return False
    first = its.switch_first_asked_at
    return first is None or first >= asked


def _answers(first: SecretToRotate, work: str, its: Rotating) -> bool:
    if not its.is_open:
        return False
    if work == first.work or first.why is not WhyRotate.EXPOSED:
        return True
    return its.opened.why is WhyRotate.EXPOSED and its.switch_asked_at is None
