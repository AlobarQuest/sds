"""The conformance check, on the real record, on one that meets the contract, and on broken ones."""

import secrets
from dataclasses import replace
from datetime import UTC, timedelta

import pytest

from sds.checks.result import Answer
from sds.orchestrator.entries import (
    Accepted,
    Called,
    ConflictError,
    Moved,
    Replied,
    StageLine,
    Stopped,
    is_repeat,
)
from sds.record.bodies import KINDS
from sds.record.conformance import check_record
from sds.record.errors import RefusedReplyError
from sds.record.reply_check import refusal_of
from sds.record.rows import check_kind


class Meets:
    """Meets the contract, in memory. Each broken one changes one part of it."""

    def __init__(self):
        self.kept = []

    def entries(self, work):
        return tuple(entry for entry in self.kept if entry.work == work)

    def add(self, entry):
        self.check_kind(entry)
        if self.is_repeat(entry):
            return
        if isinstance(entry, Replied):
            self.check_reply(entry)
        self.keep(entry)

    def check_kind(self, entry):
        check_kind(entry)

    def is_repeat(self, entry):
        return is_repeat(self.kept, entry)

    def check_reply(self, entry):
        refusal = refusal_of(self.entries(entry.work), entry)
        if refusal is not None:
            raise RefusedReplyError(refusal)

    def keep(self, entry):
        self.kept.append(entry)


class LosesTheZone(Meets):
    def keep(self, entry):
        self.kept.append(replace(entry, at=entry.at.astimezone(UTC)))


class LosesTheTime(Meets):
    def keep(self, entry):
        self.kept.append(replace(entry, at=entry.at + timedelta(microseconds=1)))


class LosesAKind(Meets):
    lost: type = Moved

    def keep(self, entry):
        if type(entry) is not self.lost:
            self.kept.append(entry)


class NamesAnotherActor(Meets):
    def keep(self, entry):
        if type(entry) is Moved:
            entry = replace(entry, by=replace(entry.by, name="another"))
        self.kept.append(entry)


class GivesTheNewestFirst(Meets):
    def entries(self, work):
        return super().entries(work)[::-1]


class GivesOtherWork(Meets):
    def entries(self, work):
        return tuple(self.kept)


class GivesSomethingForNoWork(Meets):
    def entries(self, work):
        return super().entries(work) or None


class GivesOneTooMany(Meets):
    def entries(self, work):
        found = super().entries(work)
        return found + found[:1] if len(found) > 3 else found


class KeepsARepeat(Meets):
    def is_repeat(self, entry):
        super().is_repeat(entry)
        return False


class KeepsTheLaterTime(Meets):
    def is_repeat(self, entry):
        if super().is_repeat(entry):
            self.kept[self.kept.index(entry)] = entry
            return True
        return False


class TakesAConflictAsARepeat(Meets):
    def is_repeat(self, entry):
        return any(kept.key == entry.key for kept in self.kept)


class KeepsTheNewestAtAKey(Meets):
    def is_repeat(self, entry):
        self.kept = [kept for kept in self.kept if kept.key != entry.key]
        return False


class KeepsAConflictAndRaises(Meets):
    def is_repeat(self, entry):
        try:
            return super().is_repeat(entry)
        except ConflictError:
            self.keep(entry)
            raise


class SkipsTheReplyCheck(Meets):
    def check_reply(self, entry):
        pass


class TakesAReplyToNoCall(Meets):
    def check_reply(self, entry):
        if any(
            type(kept) is Called and kept.name == entry.name for kept in self.entries(entry.work)
        ):
            super().check_reply(entry)


class TakesAReplyFromAnyone(Meets):
    def check_reply(self, entry):
        if not any(
            type(kept) is Called and kept.name == entry.name for kept in self.entries(entry.work)
        ):
            super().check_reply(entry)


class RepeatsTheReply(Meets):
    def check_reply(self, entry):
        try:
            super().check_reply(entry)
        except RefusedReplyError as error:
            raise RefusedReplyError(f"{error}: {entry.reply.data}") from None


class KeepsARefusedReply(Meets):
    def check_reply(self, entry):
        try:
            super().check_reply(entry)
        except RefusedReplyError:
            self.keep(entry)
            raise


class TakesAnUnknownKind(Meets):
    def check_kind(self, entry):
        pass


class PassesOverAnUnknownKind(Meets):
    def add(self, entry):
        if type(entry) in KINDS:
            super().add(entry)


class Forgets(Meets):
    def keep(self, entry):
        self.kept = [*self.kept[1:], entry] if len(self.kept) > 5 else [*self.kept, entry]


BROKEN = {
    LosesTheZone: "comes back",
    LosesTheTime: "comes back",
    NamesAnotherActor: "comes back",
    GivesTheNewestFirst: "comes back",
    GivesOtherWork: "other work",
    GivesSomethingForNoWork: "no entries",
    GivesOneTooMany: "comes back",
    Forgets: "comes back",
    KeepsARepeat: "repeat",
    KeepsTheLaterTime: "repeat",
    TakesAConflictAsARepeat: "conflict",
    KeepsTheNewestAtAKey: "conflict",
    KeepsAConflictAndRaises: "conflict",
    SkipsTheReplyCheck: "reply",
    TakesAReplyToNoCall: "no call",
    TakesAReplyFromAnyone: "wrong actor",
    RepeatsTheReply: "repeats",
    KeepsARefusedReply: "refused reply",
    TakesAnUnknownKind: "unknown kind",
    PassesOverAnUnknownKind: "unknown kind",
}


def test_the_real_record_meets_the_contract(record):
    for _ in range(2):
        result = check_record(record, f"check-{secrets.token_hex(6)}")
        assert result.answer is Answer.PASSED, result


def test_a_record_that_meets_the_contract_is_passed():
    result = check_record(Meets(), "check")
    assert result.answer is Answer.PASSED, result
    assert result.examined.endswith("points")


@pytest.mark.parametrize("broken", BROKEN, ids=lambda kind: kind.__name__)
def test_a_broken_record_is_failed_on_its_point(broken):
    result = check_record(broken(), "check")
    assert result.answer is Answer.FAILED, result
    assert BROKEN[broken] in result.reason


@pytest.mark.parametrize("kind", [Moved, StageLine, Accepted, Stopped])
def test_a_record_that_leaves_out_a_kind_is_failed(kind):
    record = LosesAKind()
    record.lost = kind
    result = check_record(record, "check")
    assert result.answer is Answer.FAILED
    assert kind.__name__ in result.reason


class Raises(Meets):
    def entries(self, work):
        raise OSError("a-secret")


class RaisesOnAdding(Meets):
    def keep(self, entry):
        raise OSError("a-secret")


class RaisesOnAConflict(Meets):
    def is_repeat(self, entry):
        try:
            return super().is_repeat(entry)
        except ConflictError:
            raise OSError("a-secret") from None


class RaisesOnAReply(Meets):
    def check_reply(self, entry):
        try:
            super().check_reply(entry)
        except RefusedReplyError:
            raise OSError("a-secret") from None


@pytest.mark.parametrize("broken", [Raises, RaisesOnAdding, RaisesOnAConflict, RaisesOnAReply])
def test_a_record_that_raises_something_else_is_couldnt_check(broken):
    result = check_record(broken(), "check")
    assert result.answer is Answer.COULDNT_CHECK, result
    assert "OSError" in result.reason
    assert "a-secret" not in str(result)


def test_a_work_that_has_entries_cannot_be_checked_with():
    record = Meets()
    assert check_record(record, "check").answer is Answer.PASSED
    assert check_record(record, "check").answer is not Answer.PASSED
