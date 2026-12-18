"""Intake's "something happened" door for an exposed credential SDS can't rotate (rules 4, 21, 24,
and 30; the model's "Secrets": "An exposed credential SDS can't rotate").

`sds.intake.rotation`'s door checks the fact, and gives one whose secret is the client's own at the
client's vendors (`CLIENTS_SECRETS`) here. It
starts the exposure's notice (`sds.orchestrator.exposures`), whose first entry is the fact, an
`Exposed`: named from the client and the fact's own name, so the same fact sent again finds the
notice it started and adds nothing (rule 21). A notice of the same secret, for the same member, that
the client hasn't marked rotated yet is found instead, so one exposure is raised once, not once for
each report of it. The exposure lane tells the client and the Warden (`sds.intake.exposure_lane`).
No answer repeats what the fact held.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from sds.intake.answers import IntakeAnswer, Refusal, couldnt_check, started
from sds.intake.keeping import KEY_TEXT_BYTES, WORK_KEYS, over_a_cap, refusal_of, refusal_of_adding
from sds.orchestrator.actors import Actor
from sds.orchestrator.entries import Entry
from sds.orchestrator.exposures import Exposed, exposure_of, exposure_work, is_an_exposure
from sds.orchestrator.stages import Stage


class ExposureWorks(Protocol):
    def works(self) -> Sequence[str]: ...

    def entries(self, work: str) -> Sequence[Entry]: ...

    def add(self, entry: Entry) -> None: ...


def an_exposure(
    works: ExposureWorks,
    *,
    client: str,
    secret: str,
    fact: str,
    member: str | None,
    by: Actor,
    at: datetime,
) -> IntakeAnswer:
    """Starts the notice, or finds the one already open for the secret: stored with its name; or
    refused, or couldn't check, with why. What it's given is checked whole by the door."""
    work = exposure_work(client, fact)
    over = over_a_cap(("work's name", work, KEY_TEXT_BYTES))
    if over is not None:
        return over
    try:
        first = Exposed(
            work=work,
            stage=Stage.INTAKE,
            round=1,
            by=by,
            at=at,
            client=client,
            secret=secret,
            fact=fact,
            member=member,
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
    for work in tuple(works.works()):
        if not is_an_exposure(work):
            continue
        exposure = exposure_of(work, tuple(works.entries(work)))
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
