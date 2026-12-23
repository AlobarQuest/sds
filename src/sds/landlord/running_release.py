"""Whether what runs is the approved release (rule 21): each of SDS's containers that the landlord
runs (`running_parts`) against the newest entry of the list of approved releases
(`approved_releases`).

Each part is passed when it runs the release's digest. One that runs another is behind: it's passed
until that has lasted longer than `limit`, since a release takes time to put out, and failed from
then on. When it began is kept in the landlord's state (`release_note`), so a restart doesn't start
the count again, and a new approved release does. A part whose digest couldn't be read is couldn't
check, and so is everything when the list can't be read, has no entry, or has lost an entry it had.

A pass (`check_on_schedule`) logs what isn't passed, and sends it to a heartbeat address of its own:
success, failure, or nothing when it couldn't check. A failure's body names each part, what it runs,
and what's approved. It's no part of the landlord's readiness: a landlord behind a release still
answers every ask.

A merge that isn't released isn't a part that's behind. Once in `COUNTED_EVERY`, one log line and
the next success's body say how many came after the newest approved release, or that they weren't
counted, and why.
"""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Final, Protocol

from sds.checks.release_list import Release
from sds.checks.result import Answer, Result, combine
from sds.landlord.heartbeat import Heartbeat
from sds.landlord.journal import JournalError
from sds.landlord.logs import log
from sds.landlord.release_note import Note, read_note, write_note
from sds.landlord.running_parts import THE_CLIENTS, Part
from sds.landlord.vendors import VendorFailed

CHECK: Final = "the running release"
CHECK_EVERY_S: Final = 900.0
COUNTED_EVERY: Final = timedelta(days=7)


class Releases(Protocol):
    def read(self) -> tuple[Release, ...]:
        """Every approved release, oldest first: at least one, or `VendorFailed`."""
        ...

    def waiting(self, commit: str) -> int:
        """How many merges came after `commit`, or `VendorFailed`."""
        ...


class RunningRelease:
    def __init__(
        self,
        releases: Releases,
        parts: Callable[[], list[Part]],
        note: Path,
        limit: timedelta,
        heartbeat: Heartbeat,
        now: Callable[[], datetime],
    ) -> None:
        self._releases = releases
        self._parts = parts
        self._note = note
        self._limit = limit
        self._heartbeat = heartbeat
        self._now = now

    def check_on_schedule(self) -> None:
        """One pass. A `JournalError` is one whose message was sent and couldn't be noted as sent,
        which the schedule logs: the next success says it again."""
        note = Note()
        try:
            note = read_note(self._note)
            note, result = self._checked(note)
        except (VendorFailed, JournalError) as error:
            # Not swallowed: couldn't check, with its reason, which is logged below.
            result = Result(CHECK, Answer.COULDNT_CHECK, str(error))
        if result.answer is not Answer.PASSED:
            log(CHECK, answer=result.answer.value, reason=result.reason)
        passed = result.answer is Answer.PASSED
        taken = self._heartbeat.beat(result, note.to_say if passed else result.reason)
        if passed and taken and note.to_say:
            write_note(self._note, replace(note, to_say=""))

    def _checked(self, kept: Note) -> tuple[Note, Result]:
        """What's found, and the note with it, on disk already."""
        releases = self._releases.read()
        number, newest = len(releases), releases[-1]
        before = kept
        # The newest one last read has to be where it was, since an entry is only ever added.
        there = releases[kept.number - 1 : kept.number] if kept.number else ()
        if kept.number and [each.commit for each in there] != [kept.commit]:
            raise VendorFailed("the list of approved releases has lost an entry it had")
        if (number, newest.commit) != (kept.number, kept.commit):
            # A count not sent yet is of the release before, so it's made again.
            counted_at = None if kept.to_say else kept.counted_at
            kept = Note(number, newest.commit, counted_at=counted_at)
        parts = self._parts()
        # Whose parts aren't known now may still be behind, so when each began is kept.
        unseen = kept.behind if any(each.name == THE_CLIENTS for each in parts) else {}
        behind, results = dict(unseen), []
        for part in parts:
            since = self._behind_since(part, newest, kept)
            behind.pop(part.name, None)
            if since is not None:
                behind[part.name] = since
            results.append(self._judged(part, newest, since))
        reason = "; ".join(each.reason for each in results if each.reason)
        whole = Result(CHECK, combine(CHECK, results).answer, reason)
        return self._noted(before, replace(kept, behind=behind), newest), whole

    def _behind_since(self, part: Part, newest: Release, kept: Note) -> datetime | None:
        """When the part was first found behind `newest`, None when it isn't. One that can't be
        read now keeps what was found."""
        since = kept.behind.get(part.name)
        if part.digest is None:
            return since
        if part.digest == newest.images[part.image]:
            return None
        if since is None:
            log("a part doesn't run the approved release", **_said(part, newest))
        return since or self._now()

    def _judged(self, part: Part, newest: Release, since: datetime | None) -> Result:
        if part.digest is None:
            return Result(part.name, Answer.COULDNT_CHECK, f"{part.name}: {part.reason}")
        if since is None:
            return Result(part.name, Answer.PASSED)
        lasted = self._now() - since
        if lasted < timedelta():
            reason = f"{part.name}: it's behind since {since.isoformat()}, which is still to come"
            return Result(part.name, Answer.COULDNT_CHECK, reason)
        if lasted <= self._limit:
            return Result(part.name, Answer.PASSED)
        reason = (
            f"{part.name} has run {part.digest} since {since.isoformat()} or before, and the"
            f" approved release, {newest.commit}, is {newest.images[part.image]}"
        )
        return Result(part.name, Answer.FAILED, reason)

    def _noted(self, before: Note, note: Note, newest: Release) -> Note:
        """`note` on disk in place of `before`, with the waiting merges counted when that's due,
        and logged once it's kept that they were."""
        now, last = self._now(), note.counted_at
        is_due = last is None or not timedelta() <= now - last < COUNTED_EVERY
        if is_due:
            note = replace(note, counted_at=now, to_say=self._waiting(newest))
        if note != before:
            write_note(self._note, note)
        if is_due:
            log("merges since the approved release", said=note.to_say)
        return note

    def _waiting(self, newest: Release) -> str:
        try:
            count = self._releases.waiting(newest.commit)
        except VendorFailed as error:
            # Not swallowed: it's what's said.
            return (
                f"the merges after the approved release, {newest.commit}, weren't counted: {error}"
            )
        merges = "1 merge" if count == 1 else f"{count} merges"
        return f"{merges} came after the approved release, {newest.commit}, and wait for the next"


def _said(part: Part, newest: Release) -> dict[str, object]:
    approved = newest.images[part.image]
    return {"name": part.name, "runs": part.digest, "approved": approved, "commit": newest.commit}
