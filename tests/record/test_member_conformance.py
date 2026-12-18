"""The member record's conformance check: on the real one, on one that meets it, and broken ones."""

import secrets
from dataclasses import replace
from datetime import UTC, timedelta

import pytest

from sds.checks.result import Answer
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import ConflictError
from sds.record.bodies import MEMBER_KINDS
from sds.record.errors import SecretInEntryError
from sds.record.member_conformance import check_member_record
from sds.record.member_entries import MemberName, Reported
from tests.record.conftest import InMemoryMemberRecord

MEMBER = MemberName(client="client-check", name="member-check")


class LosesTheZone(InMemoryMemberRecord):
    def keep(self, entry):
        self.kept.append(replace(entry, at=entry.at.astimezone(UTC)))


class LosesTheTime(InMemoryMemberRecord):
    def keep(self, entry):
        self.kept.append(replace(entry, at=entry.at + timedelta(microseconds=1)))


class LosesTheWardens(InMemoryMemberRecord):
    def keep(self, entry):
        if entry.by.kind is not ActorKind.WARDEN:
            self.kept.append(entry)


class NamesAnotherReporter(InMemoryMemberRecord):
    def keep(self, entry):
        self.kept.append(replace(entry, by=replace(entry.by, name="another")))


class GivesTheNewestFirst(InMemoryMemberRecord):
    def entries(self, member):
        return super().entries(member)[::-1]


class GivesAnotherClientsMember(InMemoryMemberRecord):
    def entries(self, member):
        return tuple(entry for entry in self.kept if entry.member.name == member.name)


class GivesTheClientsOtherMembers(InMemoryMemberRecord):
    def entries(self, member):
        return tuple(entry for entry in self.kept if entry.member.client == member.client)


class GivesSomethingForNoEntries(InMemoryMemberRecord):
    def entries(self, member):
        return super().entries(member) or None


class KeepsARepeat(InMemoryMemberRecord):
    def is_repeat(self, entry):
        super().is_repeat(entry)
        return False


class KeepsTheLaterTime(InMemoryMemberRecord):
    def is_repeat(self, entry):
        if super().is_repeat(entry):
            self.kept[self.kept.index(entry)] = entry
            return True
        return False


class TakesAConflictAsARepeat(InMemoryMemberRecord):
    def is_repeat(self, entry):
        return any(type(kept) is type(entry) and kept.name == entry.name for kept in self.kept)


class KeepsTheNewestAtAKey(InMemoryMemberRecord):
    def is_repeat(self, entry):
        key = (type(entry), entry.name)
        self.kept = [kept for kept in self.kept if (type(kept), kept.name) != key]
        return False


class RepeatsWhatHappened(InMemoryMemberRecord):
    def is_repeat(self, entry):
        try:
            return super().is_repeat(entry)
        except ConflictError as error:
            raise ConflictError(f"{error}: {entry.happened}") from None


class TakesAnUnknownKind(InMemoryMemberRecord):
    def check_kind(self, entry):
        pass

    def screen(self, entry):
        if type(entry) in MEMBER_KINDS:
            super().screen(entry)


class SkipsTheScreen(InMemoryMemberRecord):
    def screen(self, entry):
        pass


class ScreensOnlyWhatHappened(InMemoryMemberRecord):
    """A fact's other texts are passed over; the other kinds are screened whole."""

    def screen(self, entry):
        if type(entry) is Reported:
            entry = replace(entry, member=MEMBER, fact="f", by=replace(entry.by, name="b"))
        super().screen(entry)


class RepeatsTheSecret(InMemoryMemberRecord):
    def screen(self, entry):
        try:
            super().screen(entry)
        except SecretInEntryError as error:
            raise SecretInEntryError(f"{error}: {entry.happened}", error.kinds) from None


class DropsTheKinds(InMemoryMemberRecord):
    def screen(self, entry):
        try:
            super().screen(entry)
        except SecretInEntryError as error:
            raise SecretInEntryError(str(error)) from None


class KeepsAnEntryThatHoldsASecret(InMemoryMemberRecord):
    def screen(self, entry):
        try:
            super().screen(entry)
        except SecretInEntryError:
            self.keep(entry)
            raise


BROKEN = {
    LosesTheZone: "comes back",
    LosesTheTime: "comes back",
    LosesTheWardens: "comes back",
    NamesAnotherReporter: "comes back",
    GivesTheNewestFirst: "comes back",
    GivesAnotherClientsMember: "other members",
    GivesTheClientsOtherMembers: "other members",
    GivesSomethingForNoEntries: "no entries",
    KeepsARepeat: "repeat",
    KeepsTheLaterTime: "repeat",
    TakesAConflictAsARepeat: "conflict",
    KeepsTheNewestAtAKey: "conflict",
    RepeatsWhatHappened: "repeats it",
    TakesAnUnknownKind: "unknown kind",
    SkipsTheScreen: "isn't refused",
    ScreensOnlyWhatHappened: "isn't refused",
    RepeatsTheSecret: "repeats it",
    KeepsAnEntryThatHoldsASecret: "kept an entry",
    DropsTheKinds: "names no kind",
}


def test_the_real_member_record_meets_the_contract(member_record):
    for _ in range(2):
        member = MemberName(client=f"client-{secrets.token_hex(6)}", name="member-check")
        result = check_member_record(member_record, member)
        assert result.answer is Answer.PASSED, result


def test_a_member_record_that_meets_the_contract_is_passed():
    result = check_member_record(InMemoryMemberRecord(), MEMBER)
    assert result.answer is Answer.PASSED, result
    assert result.examined.endswith("points")


@pytest.mark.parametrize("broken", BROKEN, ids=lambda kind: kind.__name__)
def test_a_broken_member_record_is_failed_on_its_point(broken):
    result = check_member_record(broken(), MEMBER)
    assert result.answer is Answer.FAILED, result
    assert BROKEN[broken] in result.reason


class Raises(InMemoryMemberRecord):
    def entries(self, member):
        raise OSError("a-secret")


class RaisesOnAdding(InMemoryMemberRecord):
    def keep(self, entry):
        raise OSError("a-secret")


class RaisesOnAConflict(InMemoryMemberRecord):
    def is_repeat(self, entry):
        try:
            return super().is_repeat(entry)
        except ConflictError:
            raise OSError("a-secret") from None


@pytest.mark.parametrize("broken", [Raises, RaisesOnAdding, RaisesOnAConflict])
def test_a_member_record_that_raises_something_else_is_couldnt_check(broken):
    result = check_member_record(broken(), MEMBER)
    assert result.answer is Answer.COULDNT_CHECK, result
    assert "OSError" in result.reason
    assert "a-secret" not in str(result)


def test_a_member_that_has_entries_cannot_be_checked_with():
    record = InMemoryMemberRecord()
    assert check_member_record(record, MEMBER).answer is Answer.PASSED
    assert check_member_record(record, MEMBER).answer is not Answer.PASSED
