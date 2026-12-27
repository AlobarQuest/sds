"""Where one member's onboarding stands, by the instance's own state: the Warden's stop, the
member's record, and the record of work. It only reads. It proposes, creates, and pushes nothing, so
it never runs the readiness checks: it says what the last onboarding proposed holds of them.

The onboarding it judges is the one proposed last. When the client refused that one and another is
in force, it's the one in force, since a refusal changes nothing (rule 7).

- What the app must add is what that onboarding lists as missing and added outside SDS. Once the
  client approved it without them, they chose to go on without those features, so nothing more is
  awaited. What the readiness checks couldn't read is couldn't check, but for what isn't there until
  onboarding creates it.
- The first backup or update of a member whose feature is off, or that has no database, needs
  nothing.
- A work that can't be read, and may be the member's, makes the backup and the update couldn't
  check, unless another work shows that it's done. It's never taken for done.

A record that can't be read makes what rests on it couldn't check, by the error's type alone, since
its text can hold a row's or an address's part.
"""

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from typing import Any, Final, Protocol

import structlog

from sds.instance.onboarding_steps import Part, Shown, Stand, Stands, Taking
from sds.instance.updates_released import UPDATES
from sds.intake.backup_lane import BACKUP
from sds.members_and_directives.readiness import AddedBy, ReadyFor
from sds.members_and_directives.readiness_checks import NOT_DEPLOYED, NOT_YET
from sds.orchestrator.entries import Answer
from sds.orchestrator.stages import Stage
from sds.orchestrator.stop import Switch, WardensStop, read_stop
from sds.record.changes_in_force import rules_turned_off
from sds.record.member_entries import MemberEntry, MemberName
from sds.record.member_record import MemberRecord
from sds.record.onboarding_approval import answer_to, latest_proposed
from sds.record.onboarding_entries import OnboardingProposed
from sds.record.onboarding_in_force import InForce, came_in_force, taken_over_by
from sds.record.work_list import Gist, UnreadWork, WorkList, unread_reason

LOG = structlog.get_logger(__name__)

DONE: Final = Stand(Stands.DONE)
RUN_ONBOARD: Final = "run `sds-onboard`"
BY_HAND: Final = "the member was onboarded by hand, before there were proposals"
BACKUPS_RULE: Final = 5


class Reads(Protocol):
    """The instance's outside parts that this reads, and nothing else of them."""

    @property
    def stop(self) -> WardensStop: ...
    @property
    def member_record(self) -> MemberRecord: ...
    @property
    def record(self) -> WorkList: ...


@dataclass(frozen=True)
class _Onboarding:
    """The member's record, as far as its onboarding goes: the onboarding `judged`, the client's
    `answer` to it, and each that `came` in force, the last of them in force now."""

    entries: Sequence[MemberEntry]
    judged: OnboardingProposed | None
    answer: Answer | None
    came: tuple[InForce, ...]

    @property
    def force(self) -> InForce | None:
        return self.came[-1] if self.came else None

    @property
    def is_approved(self) -> bool:
        return self.answer is Answer.APPROVE


def where_it_stands(outside: Reads, member: MemberName, not_backed_up: Collection[str]) -> Shown:
    """Each part of `member`'s onboarding. `not_backed_up` names the members the settings turn
    house rule 5 off for."""
    stop = {Part.INSTANCE: _stop(outside.stop)}
    try:
        its = _onboarding_of(outside.member_record.entries(member))
    except Exception as error:
        # Not swallowed: logged, and each part that rests on it is couldn't check.
        unread = _couldnt_read("the member's record", error)
        rest = {part: unread for part in Part if part not in stop}
        return Shown(member.client, member.name, stop | rest)
    needless = _no_backup_to_look_for(its, member.name in not_backed_up)
    parts = stop | {
        Part.REPORT: _report(its),
        Part.ADDITIONS: _additions(its),
        Part.APPROVAL: _approval(its),
        Part.ONBOARDED: _onboarded(its),
        Part.BACKUP: needless or _backup(outside.record, member),
        Part.UPDATE: _no_update_to_look_for(its) or _update(outside.record, member),
    }
    databases = () if needless is not None else _backed_up(its.force)
    return Shown(member.client, member.name, parts, databases, _taking(its))


def _onboarding_of(entries: Sequence[MemberEntry]) -> _Onboarding:
    came, judged = came_in_force(entries), latest_proposed(entries)
    answer = _answer(entries, judged)
    if answer is Answer.REFUSE and came:
        judged = came[-1].proposed
        answer = _answer(entries, judged)
    return _Onboarding(entries, judged, answer, came)


def _answer(entries: Sequence[MemberEntry], proposed: OnboardingProposed | None) -> Answer | None:
    answered = None if proposed is None else answer_to(entries, proposed)
    return None if answered is None else answered.answer


def _couldnt_read(what: str, error: Exception) -> Stand:
    kind = type(error).__name__
    LOG.error("where the onboarding stands couldn't all be read", what=what, error=kind)
    return Stand(Stands.COULDNT_CHECK, f"{what} couldn't be read: {kind}")


def _stop(stop: WardensStop) -> Stand:
    reading = read_stop(stop, Stage.INTAKE)
    if reading.switch is Switch.CLEAR:
        return DONE
    if reading.switch is Switch.STOPPED:
        why = "the Warden's stop is set, so the instance acts on nothing until a person clears it"
        return Stand(Stands.NOT_DONE, why)
    return Stand(Stands.COULDNT_CHECK, reading.reason)


def _report(its: _Onboarding) -> Stand:
    if its.judged is not None:
        return DONE
    if its.force is not None:
        return Stand(Stands.NOTHING_NEEDED, BY_HAND)
    why = (
        "no onboarding is proposed for a member of this name, and one holds the report:"
        f" {RUN_ONBOARD} with the member's file"
    )
    return Stand(Stands.NOT_DONE, why)


def _additions(its: _Onboarding) -> Stand:
    proposed = its.judged
    if proposed is None:
        return _before_the_report(its)
    missing = [
        f"{item.what} (for {feature.value})"
        for feature, item in proposed.missing
        if item.added_by is AddedBy.OUTSIDE_SDS
    ]
    unread = [
        f"{item.what} (for {feature.value})"
        for feature, item in proposed.unread or ()
        if item.reason not in (NOT_YET, NOT_DEPLOYED)
    ]
    if its.is_approved and (missing or unread):
        without = "; ".join(dict.fromkeys(missing + unread))
        return Stand(Stands.DONE, f"the client approved going on without: {without}")
    if missing:
        why = f"{'; '.join(missing)}: once that's there, {RUN_ONBOARD} again"
        return Stand(Stands.NOT_DONE, why)
    if unread:
        why = f"the report couldn't read {'; '.join(unread)}: {RUN_ONBOARD} again"
        return Stand(Stands.COULDNT_CHECK, why)
    return DONE


def _before_the_report(its: _Onboarding) -> Stand:
    if its.force is not None:
        return Stand(Stands.NOTHING_NEEDED, BY_HAND)
    return Stand(Stands.NOT_DONE, "it waits for the readiness report")


def _approval(its: _Onboarding) -> Stand:
    if its.judged is None:
        return _before_the_report(its)
    if its.is_approved:
        return DONE
    if its.answer is None:
        why = "the client hasn't answered the onboarding proposed last, on its Change Manager page"
        return Stand(Stands.NOT_DONE, why)
    return Stand(Stands.NOT_DONE, "the client refused the onboarding proposed last")


def _onboarded(its: _Onboarding) -> Stand:
    if its.force is not None and its.force.proposed == its.judged:
        return DONE
    if its.is_approved:
        why = f"the client approved it, and it isn't in force yet: {RUN_ONBOARD} again"
        return Stand(Stands.NOT_DONE, why)
    return Stand(Stands.NOT_DONE, "the client hasn't approved the onboarding proposed last")


def _taking(its: _Onboarding) -> Taking | None:
    """The takeover the client approved last, whether or not it's in force yet."""
    approved = [each.proposed for each in its.came]
    if its.is_approved:
        approved.append(its.judged)
    for proposed in reversed(approved):
        if proposed is not None and proposed.take_over is not None:
            app, *databases = taken_over_by(proposed)
            uuids = {each.name: each.uuid for each in databases}
            return Taking(app.uuid, uuids, proposed.fingerprint.sha256)
    return None


def _no_backup_to_look_for(its: _Onboarding, is_off: bool) -> Stand | None:
    """Why there's no first backup to look for: none is needed, or the member isn't onboarded yet.
    None when there is."""
    footprint = its.judged if its.force is None else its.force.onboarded
    if footprint is not None and not footprint.databases:
        return Stand(Stands.NOTHING_NEEDED, "the member has no database")
    if its.force is None:
        return Stand(Stands.NOT_DONE, "the member isn't onboarded yet, so nothing is backed up")
    if is_off or BACKUPS_RULE in rules_turned_off(its.entries):
        why = f"house rule {BACKUPS_RULE}, the backups, is turned off for the member"
        return Stand(Stands.NOTHING_NEEDED, why)
    if ReadyFor.BACKUPS in its.force.off or not _backed_up(its.force):
        return Stand(Stands.NOTHING_NEEDED, "Backups is off for the member")
    return None


def _backed_up(force: InForce | None) -> tuple[str, ...]:
    if force is None:
        return ()
    not_ready = force.databases_not_ready
    return tuple(each for each in force.onboarded.databases if each not in not_ready)


def _no_update_to_look_for(its: _Onboarding) -> Stand | None:
    if its.force is None:
        return Stand(Stands.NOT_DONE, "the member isn't onboarded yet, so nothing is updated")
    if ReadyFor.UPDATE in its.force.off or not its.force.onboarded.npm:
        return Stand(Stands.NOTHING_NEEDED, "Update is off for the member")
    return None


def _backup(works: WorkList, member: MemberName) -> Stand:
    not_yet = "no backup of the member's databases is good yet"
    return _shown_by(works, BACKUP, member, lambda its: its.is_good, not_yet)


def _update(works: WorkList, member: MemberName) -> Stand:
    not_yet = "no update of the member's was released and stayed yet"
    return _shown_by(works, UPDATES, member, lambda its: its.is_released, not_yet)


def _shown_by(
    works: WorkList, gist: Gist, member: MemberName, is_done: Callable[[Any], bool], not_yet: str
) -> Stand:
    """Done when one work of the member's shows it. A work that can't be read shows nothing."""
    try:
        found = works.gists(gist).values()
    except Exception as error:
        # Not swallowed: logged, and the part is couldn't check.
        return _couldnt_read("the record of work", error)
    unread = []
    for its in found:
        if isinstance(its, UnreadWork):
            if its.may_be_of(member):
                unread.append(its)
        elif its is not None and its.member == member and is_done(its):
            return DONE
    if unread:
        return Stand(Stands.COULDNT_CHECK, unread_reason(unread))
    return Stand(Stands.NOT_DONE, not_yet)
