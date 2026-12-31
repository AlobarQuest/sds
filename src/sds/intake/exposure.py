"""Intake's "something happened" door for an exposed credential SDS can't rotate (rules 4, 21, 24,
and 30; the model's "Secrets": "An exposed credential SDS can't rotate").

A module reports an `ExposureFact`: a secret SDS can't rotate, found exposed. It's one of the
client's own at the client's vendors (`CLIENTS_SECRETS`), with the member it's for, if any, or one
only the Warden can rotate (`WARDENS_SECRETS`), which is no member's. The door checks it whole,
checks it's a module's, and checks its client is the client and its member one of the client's (rule
30): a fact about anyone else is refused, and the client's members that can't be read are couldn't
check, so nothing is kept for them. It then starts the exposure's notice
(`sds.orchestrator.exposures`), whose first entry is the fact, an `Exposed`: named from the client
and the fact's own name, so the same fact sent again finds the notice it started and adds nothing
(rule 21). A notice of the same secret, for the same member, that the client hasn't marked rotated
yet is found instead, so one exposure is raised once, not once for each report of it. The exposure
lane tells the client and the Warden (`sds.intake.exposure_lane`). A secret SDS rotates for itself
goes to `sds.intake.rotation`'s door instead. No answer repeats what the fact held."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Final, Protocol, cast

from sds.identity_and_secrets.inventory import CLIENTS_SECRETS, WARDENS_SECRETS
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
from sds.intake.members import CantReadMembers, members_in
from sds.members_and_directives.people import Portfolio
from sds.orchestrator.actors import Actor, ActorKind
from sds.orchestrator.entries import Entry
from sds.orchestrator.exposures import Exposed, exposure_of, exposure_work, is_an_exposure
from sds.orchestrator.stages import Stage
from sds.record.work_list import Gist, UnreadWork

EXPOSURE: Final = Gist("an exposed credential's notice", exposure_of)


@dataclass(frozen=True)
class ExposureFact:
    """A fact that a secret SDS can't rotate is exposed, as it arrives. `fact` is the fact's own
    name, such as where it was found; `member` names the member the secret is for, or None. Nothing
    here is checked until the door checks it."""

    client: str
    secret: str
    fact: str
    by: Actor
    at: datetime
    member: str | None = None


class ExposureWorks(Protocol):
    def gists[T](
        self, gist: Gist[T], named: Callable[[str], bool] | None = None
    ) -> Mapping[str, T | UnreadWork]: ...

    def add(self, entry: Entry) -> None: ...


def an_exposure(works: ExposureWorks, members: object, reported: object) -> IntakeAnswer:
    """Starts the notice, or finds the one already open for the secret: stored with its name; or
    refused, or couldn't check, with why. `members` is the client's members, as a `Portfolio`, or
    `Unread` with why."""
    if type(reported) is not ExposureFact:
        return refused(Refusal.NOT_WHOLE, f"it's a {type(reported).__name__}")
    if wrong := _not_whole(reported):
        return refused(Refusal.NOT_WHOLE, wrong)
    if reported.by.kind is not ActorKind.MODULE:
        return refused(Refusal.NOT_BY_A_MODULE)
    try:
        theirs = members_in(members)
    except CantReadMembers as error:
        # Not swallowed: the answer is couldn't check, and its reason is the error's.
        return couldnt_check(str(error))
    client, member = reported.client, reported.member
    if client != cast(Portfolio, members).client.name:  # `members_in` took it as a `Portfolio`.
        return refused(Refusal.NOT_A_MEMBER, ANOTHER_CLIENT)
    if member is not None and (client, member) not in {(each.client, each.name) for each in theirs}:
        return refused(Refusal.NOT_A_MEMBER)
    return _started(works, reported)


def _not_whole(reported: ExposureFact) -> str:
    """Names the first field that's wrong, and never its value. Empty: none is."""
    by, member, secret = reported.by, reported.member, reported.secret
    can_be_a_members = member is None or (is_text(member) and secret in CLIENTS_SECRETS)
    return wrong_or_blank(
        ("its client", is_text(reported.client)),
        ("its secret", secret in (*CLIENTS_SECRETS, *WARDENS_SECRETS)),
        ("its member", can_be_a_members),
        ("its name", is_text(reported.fact)),
        ("its actor", type(by) is Actor and type(by.kind) is ActorKind and is_text(by.name)),
        ("its time", type(reported.at) is datetime and has_a_zone(reported.at)),
    )


def _started(works: ExposureWorks, reported: ExposureFact) -> IntakeAnswer:
    client, fact = reported.client, reported.fact
    work = exposure_work(client, fact)
    over = over_a_cap(("work's name", work, KEY_TEXT_BYTES))
    if over is not None:
        return over
    try:
        first = Exposed(
            work=work,
            stage=Stage.INTAKE,
            round=1,
            by=reported.by,
            at=reported.at,
            client=client,
            secret=reported.secret,
            fact=fact,
            member=reported.member,
        )
        refusal = refusal_of(first, WORK_KEYS)
    except Exception as error:
        # Not swallowed: the answer is couldn't check, and it names the error. Not its text,
        # which can repeat what the fact held.
        return couldnt_check(f"the fact's notice couldn't be read whole: {type(error).__name__}")
    if refusal is not None:
        return refusal
    try:
        open_notice = _open_notice(works, first)
    except Exception as error:
        # Not swallowed: the answer is couldn't check, naming the error's type, never its text.
        return couldnt_check(f"the record's works couldn't be read: {type(error).__name__}")
    if open_notice is not None:
        return started(open_notice)
    try:
        works.add(first)
    except Exception as error:
        # Not swallowed: each error gives its answer by name, and none repeats what it holds.
        return refusal_of_adding(error, Refusal.ANOTHER_WORK)
    return started(work)


def _open_notice(works: ExposureWorks, first: Exposed) -> str | None:
    """The notice of the same secret, for the same member, that isn't marked rotated: this fact's
    own, already started, or another. None when there's none."""
    for work, exposure in works.gists(EXPOSURE, is_an_exposure).items():
        if isinstance(exposure, UnreadWork):
            raise exposure.error
        if exposure is None or exposure.marked is not None:
            continue
        exposed = exposure.exposed
        if (exposed.client, exposed.secret, exposed.member) == (
            first.client,
            first.secret,
            first.member,
        ):
            return work
    return None
