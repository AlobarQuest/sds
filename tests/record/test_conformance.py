"""The conformance check, on the real record, on one that meets the contract, and on broken ones."""

import secrets
from dataclasses import replace
from datetime import UTC, timedelta

import pytest

from sds.checks.result import Answer
from sds.orchestrator.entries import (
    Accepted,
    Called,
    Closed,
    ConflictError,
    Held,
    Lifted,
    Moved,
    Replied,
    StageLine,
    Stopped,
    Stuck,
)
from sds.orchestrator.stages import Stage
from sds.record.bodies import KINDS
from sds.record.cancelled_check import refusal_of_cancelled
from sds.record.conformance import check_record
from sds.record.errors import (
    RefusedCancelledError,
    RefusedReplyError,
    RefusedRetriedError,
    RefusedStuckError,
    SecretInEntryError,
)
from tests.orchestrator.conftest import InMemoryRecord


class LosesTheZone(InMemoryRecord):
    def keep(self, entry):
        self.kept.append(replace(entry, at=entry.at.astimezone(UTC)))


class LosesTheTime(InMemoryRecord):
    def keep(self, entry):
        self.kept.append(replace(entry, at=entry.at + timedelta(microseconds=1)))


class LosesAKind(InMemoryRecord):
    lost: type = Moved

    def keep(self, entry):
        if type(entry) is not self.lost:
            self.kept.append(entry)


class NamesAnotherActor(InMemoryRecord):
    def keep(self, entry):
        if type(entry) is Moved:
            entry = replace(entry, by=replace(entry.by, name="another"))
        self.kept.append(entry)


class GivesTheNewestFirst(InMemoryRecord):
    def entries(self, work):
        return super().entries(work)[::-1]


class GivesOtherWork(InMemoryRecord):
    def entries(self, work):
        return tuple(self.kept)


class GivesSomethingForNoWork(InMemoryRecord):
    def entries(self, work):
        return super().entries(work) or None


class GivesOneTooMany(InMemoryRecord):
    def entries(self, work):
        found = super().entries(work)
        return found + found[:1] if len(found) > 3 else found


class KeepsARepeat(InMemoryRecord):
    def is_repeat(self, entry):
        super().is_repeat(entry)
        return False


class KeepsTheLaterTime(InMemoryRecord):
    def is_repeat(self, entry):
        if super().is_repeat(entry):
            self.kept[self.kept.index(entry)] = entry
            return True
        return False


class TakesAConflictAsARepeat(InMemoryRecord):
    def is_repeat(self, entry):
        return any(kept.key == entry.key for kept in self.kept)


class KeepsTheNewestAtAKey(InMemoryRecord):
    def is_repeat(self, entry):
        self.kept = [kept for kept in self.kept if kept.key != entry.key]
        return False


class KeepsAConflictAndRaises(InMemoryRecord):
    def is_repeat(self, entry):
        try:
            return super().is_repeat(entry)
        except ConflictError:
            self.keep(entry)
            raise


class KeysACloseWithoutItsName(InMemoryRecord):
    def is_repeat(self, entry):
        if type(entry) is Closed:
            place = (entry.work, entry.stage, entry.round)
            for kept in self.kept:
                if type(kept) is Closed and (kept.work, kept.stage, kept.round) == place:
                    if kept == entry:
                        return True
                    raise ConflictError("another close is at its place")
        return super().is_repeat(entry)


class SkipsTheReplyCheck(InMemoryRecord):
    def check_reply(self, entry):
        pass


class TakesAReplyToNoCall(InMemoryRecord):
    def check_reply(self, entry):
        if any(
            type(kept) is Called and kept.name == entry.name for kept in self.entries(entry.work)
        ):
            super().check_reply(entry)


class TakesAReplyFromAnyone(InMemoryRecord):
    def check_reply(self, entry):
        if not any(
            type(kept) is Called and kept.name == entry.name for kept in self.entries(entry.work)
        ):
            super().check_reply(entry)


class RepeatsTheReply(InMemoryRecord):
    def check_reply(self, entry):
        try:
            super().check_reply(entry)
        except RefusedReplyError as error:
            raise RefusedReplyError(f"{error}: {entry.reply.data}") from None


class HidesTheReplyInTheRefusal(InMemoryRecord):
    def check_reply(self, entry):
        try:
            super().check_reply(entry)
        except RefusedReplyError as error:
            error.add_note(entry.reply.data)
            raise


class KeepsARefusedReply(InMemoryRecord):
    def check_reply(self, entry):
        try:
            super().check_reply(entry)
        except RefusedReplyError:
            self.keep(entry)
            raise


class SkipsTheStuckCheck(InMemoryRecord):
    def check_stuck(self, entry):
        pass


class TakesAReplyOfTheNameAnywhere(InMemoryRecord):
    def check_stuck(self, entry):
        if not any(kept.name == entry.name for kept in self.entries(entry.work)):
            super().check_stuck(entry)


class RepeatsTheCallName(InMemoryRecord):
    def check_stuck(self, entry):
        try:
            super().check_stuck(entry)
        except RefusedStuckError as error:
            raise RefusedStuckError(f"{error}: {entry.call_name}") from None


class KeepsARefusedStuck(InMemoryRecord):
    def check_stuck(self, entry):
        try:
            super().check_stuck(entry)
        except RefusedStuckError:
            self.keep(entry)
            raise


class TakesARetryOnlyOfAStuckEntry(InMemoryRecord):
    """The check before a retry could name a reply at Release (D-144, D-145), with a stop at Watch
    and report (D-153), and a reply at Make (D-165), taken as well, so the samples' retries of a
    stop and of waiting work at Make come back."""

    def check_retried(self, entry):
        named = (entry.stage, entry.round, entry.name)
        if entry.stage is Stage.MAKE:
            super().check_retried(entry)
            return
        if not any(
            isinstance(kept, Stuck | Stopped) and (kept.stage, kept.round, kept.name) == named
            for kept in self.entries(entry.work)
        ):
            raise RefusedRetriedError("it names no stuck entry")


class TakesAStuckOfAReplyAtAnyStage(InMemoryRecord):
    def check_stuck(self, entry):
        if not any(
            isinstance(kept, Replied) and (kept.round, kept.name) == (entry.round, entry.name)
            for kept in self.entries(entry.work)
        ):
            super().check_stuck(entry)


class TakesAStuckOfAReplyInAnyRound(InMemoryRecord):
    def check_stuck(self, entry):
        if not any(
            isinstance(kept, Replied) and (kept.stage, kept.name) == (entry.stage, entry.name)
            for kept in self.entries(entry.work)
        ):
            super().check_stuck(entry)


class TakesAStuckOnlyAtRelease(InMemoryRecord):
    """The check before work could be stuck at Watch and report (D-158)."""

    def check_stuck(self, entry):
        if entry.stage is not Stage.RELEASE:
            raise RefusedStuckError("work is stuck only at Release")
        super().check_stuck(entry)


class ReadsEveryNumberAtWatchAndReportAsAStop(InMemoryRecord):
    def check_retried(self, entry):
        if entry.stage is Stage.WATCH_AND_REPORT and entry.name.isdecimal():
            if not any(
                isinstance(kept, Stopped) and (kept.round, kept.name) == (entry.round, entry.name)
                for kept in self.entries(entry.work)
            ):
                raise RefusedRetriedError("it names no stop")
            return
        super().check_retried(entry)


class TakesAStuckAtMakeOfAReplyAtAnyStage(InMemoryRecord):
    def check_stuck(self, entry):
        if entry.stage is not Stage.MAKE or not any(
            isinstance(kept, Replied) and (kept.round, kept.name) == (entry.round, entry.name)
            for kept in self.entries(entry.work)
        ):
            super().check_stuck(entry)


class TakesAStuckOnlyAtReleaseOrWatchAndReport(InMemoryRecord):
    """The check before work could be stuck at Make (D-165)."""

    def check_stuck(self, entry):
        if entry.stage is Stage.MAKE:
            raise RefusedStuckError("work is stuck only at Release, or at Watch and report")
        super().check_stuck(entry)


class ReadsEveryNumberAsAStop(InMemoryRecord):
    """A retry at Make never names a stop (D-165), and this record reads a number as a stop's name
    at every stage."""

    def check_retried(self, entry):
        if entry.name.isdecimal():
            if not any(
                isinstance(kept, Stopped)
                and (kept.stage, kept.round, kept.name) == (entry.stage, entry.round, entry.name)
                for kept in self.entries(entry.work)
            ):
                raise RefusedRetriedError("it names no stop")
            return
        super().check_retried(entry)


class SkipsTheRetriedCheck(InMemoryRecord):
    def check_retried(self, entry):
        pass


class TakesAStuckEntryOfTheNameAnywhere(InMemoryRecord):
    def check_retried(self, entry):
        if not any(kept.name == entry.name for kept in self.entries(entry.work)):
            super().check_retried(entry)


class RepeatsTheRetriedCallName(InMemoryRecord):
    def check_retried(self, entry):
        try:
            super().check_retried(entry)
        except RefusedRetriedError as error:
            raise RefusedRetriedError(f"{error}: {entry.call_name}") from None


class TakesARetryOfAnyKindOfItsName(InMemoryRecord):
    """Takes a retry that names a kept stuck entry, reply, or stop at its place, whatever its
    stage."""

    def check_retried(self, entry):
        named = (entry.stage, entry.round, entry.name)
        if not any(
            isinstance(kept, Stuck | Replied | Stopped)
            and (kept.stage, kept.round, kept.name) == named
            for kept in self.entries(entry.work)
        ):
            raise RefusedRetriedError("it names nothing kept")


class TakesARetryOfAStopInAnyRound(InMemoryRecord):
    def check_retried(self, entry):
        if not any(
            isinstance(kept, Stopped) and kept.name == entry.name
            for kept in self.entries(entry.work)
        ):
            super().check_retried(entry)


class TakesARetryOnlyAtRelease(InMemoryRecord):
    """The check before a retry could name a stop at Watch and report (D-153)."""

    def check_retried(self, entry):
        if entry.stage is not Stage.RELEASE:
            raise RefusedRetriedError("a retry is only at Release")
        super().check_retried(entry)


class KeepsARefusedRetry(InMemoryRecord):
    def check_retried(self, entry):
        try:
            super().check_retried(entry)
        except RefusedRetriedError:
            self.keep(entry)
            raise


class SkipsTheCancelledCheck(InMemoryRecord):
    def check_cancelled(self, entry):
        pass


class TakesACancelOfWorkHeldInAnyRound(InMemoryRecord):
    def check_cancelled(self, entry):
        if not any(isinstance(kept, Held) for kept in self.entries(entry.work)):
            super().check_cancelled(entry)


class TakesACancelAfterTheLift(InMemoryRecord):
    def check_cancelled(self, entry):
        kept = self.entries(entry.work)
        unlifted = [each for each in kept if not isinstance(each, Lifted)]
        refusal = refusal_of_cancelled(unlifted, entry)
        if refusal is not None:
            raise RefusedCancelledError(refusal)


class RefusesEveryCancelAtWatchAndReport(InMemoryRecord):
    """The check before the client could cancel from the hold (D-156)."""

    def check_cancelled(self, entry):
        if entry.stage is Stage.WATCH_AND_REPORT:
            raise RefusedCancelledError("a cancel is before Release")


class KeepsARefusedCancel(InMemoryRecord):
    def check_cancelled(self, entry):
        try:
            super().check_cancelled(entry)
        except RefusedCancelledError:
            self.keep(entry)
            raise


class TakesAnUnknownKind(InMemoryRecord):
    def check_kind(self, entry):
        pass

    def screen(self, entry):
        if type(entry) in KINDS:
            super().screen(entry)


class SkipsTheScreen(InMemoryRecord):
    def screen(self, entry):
        pass


class ScreensOnlyStopped(InMemoryRecord):
    def screen(self, entry):
        if type(entry) is Stopped:
            super().screen(entry)


class RepeatsTheSecret(InMemoryRecord):
    def screen(self, entry):
        try:
            super().screen(entry)
        except SecretInEntryError as error:
            raise SecretInEntryError(f"{error}: {entry.work}", error.kinds) from None


class DropsTheKinds(InMemoryRecord):
    def screen(self, entry):
        try:
            super().screen(entry)
        except SecretInEntryError as error:
            raise SecretInEntryError(str(error)) from None


class PutsTheSecretInTheKinds(InMemoryRecord):
    def screen(self, entry):
        try:
            super().screen(entry)
        except SecretInEntryError as error:
            raise SecretInEntryError(str(error), (*error.kinds, "a token " + "x" * 8)) from None


class HidesTheSecretInTheRefusal(InMemoryRecord):
    def screen(self, entry):
        try:
            super().screen(entry)
        except SecretInEntryError as error:
            error.add_note(entry.work)
            raise


class SecretInEntryWithContextError(SecretInEntryError):
    def __init__(self, message: str, kinds: tuple[str, ...], context: dict[str, str]) -> None:
        super().__init__(message, kinds)
        self.context = context


class HidesTheSecretInADict(InMemoryRecord):
    def screen(self, entry):
        try:
            super().screen(entry)
        except SecretInEntryError as error:
            context = {"work": entry.work}
            raise SecretInEntryWithContextError(str(error), error.kinds, context) from None


class HidesTheSecretInTheKinds(InMemoryRecord):
    def screen(self, entry):
        try:
            super().screen(entry)
        except SecretInEntryError as error:
            raise SecretInEntryError(str(error), (*error.kinds, entry.work)) from None


class HidesTheSecretInTheCause(InMemoryRecord):
    def screen(self, entry):
        try:
            super().screen(entry)
        except SecretInEntryError as error:
            raise SecretInEntryError(str(error), error.kinds) from ValueError(entry.work)


class KeepsAnEntryThatHoldsASecret(InMemoryRecord):
    def screen(self, entry):
        try:
            super().screen(entry)
        except SecretInEntryError:
            self.keep(entry)
            raise


class PassesOverAnUnknownKind(InMemoryRecord):
    def add(self, entry):
        if type(entry) in KINDS:
            super().add(entry)


class Forgets(InMemoryRecord):
    def keep(self, entry):
        self.kept = [*self.kept[1:], entry] if len(self.kept) > 5 else [*self.kept, entry]


BROKEN = {
    LosesTheZone: "comes back",
    KeysACloseWithoutItsName: "a second close is taken as a conflict",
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
    HidesTheReplyInTheRefusal: "repeats",
    KeepsARefusedReply: "refused reply",
    SkipsTheStuckCheck: "names no reply isn't refused",
    TakesAReplyOfTheNameAnywhere: "names no reply isn't refused",
    RepeatsTheCallName: "names no reply repeats it",
    KeepsARefusedStuck: "refused stuck entry",
    TakesAStuckOfAReplyAtAnyStage: "at Watch and report that names no reply in its place isn't",
    TakesAStuckOfAReplyInAnyRound: "at Watch and report that names no reply in its place isn't",
    ReadsEveryNumberAtWatchAndReportAsAStop: "names a stuck entry at Watch and report isn't taken",
    TakesAStuckAtMakeOfAReplyAtAnyStage: "at Make that names no reply in its place isn't",
    ReadsEveryNumberAsAStop: "names a stuck entry at Make isn't taken",
    SkipsTheRetriedCheck: "nor a reply at Release in its place isn't refused",
    TakesAStuckEntryOfTheNameAnywhere: "nor a reply at Release in its place isn't refused",
    RepeatsTheRetriedCallName: "nor a reply at Release in its place repeats it",
    KeepsARefusedRetry: "refused retry",
    TakesARetryOfAnyKindOfItsName: "names no stop in its place isn't refused",
    TakesARetryOfAStopInAnyRound: "names no stop in its place isn't refused",
    SkipsTheCancelledCheck: "not held isn't refused",
    TakesACancelOfWorkHeldInAnyRound: "not held isn't refused",
    TakesACancelAfterTheLift: "not held isn't refused",
    RefusesEveryCancelAtWatchAndReport: "from the hold isn't taken",
    KeepsARefusedCancel: "refused cancel",
    TakesAnUnknownKind: "unknown kind",
    PassesOverAnUnknownKind: "unknown kind",
    SkipsTheScreen: "Stopped isn't refused",
    ScreensOnlyStopped: "Moved isn't refused",
    RepeatsTheSecret: "repeats it",
    HidesTheSecretInTheRefusal: "repeats it",
    HidesTheSecretInADict: "repeats it",
    HidesTheSecretInTheKinds: "repeats it",
    HidesTheSecretInTheCause: "repeats it",
    DropsTheKinds: "names no kind",
    PutsTheSecretInTheKinds: "names a kind it doesn't know",
    KeepsAnEntryThatHoldsASecret: "kept an entry",
}


def test_the_real_record_meets_the_contract(record):
    for _ in range(2):
        result = check_record(record, f"check-{secrets.token_hex(6)}")
        assert result.answer is Answer.PASSED, result


def test_a_record_that_meets_the_contract_is_passed():
    result = check_record(InMemoryRecord(), "check")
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


class Raises(InMemoryRecord):
    def entries(self, work):
        raise OSError("a-secret")


class RaisesOnAdding(InMemoryRecord):
    def keep(self, entry):
        raise OSError("a-secret")


class RaisesOnAConflict(InMemoryRecord):
    def is_repeat(self, entry):
        try:
            return super().is_repeat(entry)
        except ConflictError:
            raise OSError("a-secret") from None


class RaisesOnAReply(InMemoryRecord):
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
    record = InMemoryRecord()
    assert check_record(record, "check").answer is Answer.PASSED
    assert check_record(record, "check").answer is not Answer.PASSED


def test_a_record_that_takes_a_retry_only_of_a_stuck_entry_is_failed():
    result = check_record(TakesARetryOnlyOfAStuckEntry(), "check")
    assert result.answer is Answer.FAILED, result
    assert "names a reply at Release isn't taken" in result.reason


def test_a_record_that_takes_a_retry_only_at_release_isnt_passed():
    """It refuses the samples' retry of a stop at Watch and report, so the check can't go on."""
    result = check_record(TakesARetryOnlyAtRelease(), "check")
    assert result.answer is Answer.COULDNT_CHECK, result
    assert "RefusedRetriedError" in result.reason


def test_a_record_that_takes_a_stuck_entry_only_at_release_isnt_passed():
    """It refuses the samples' stuck entry at Watch and report, so the check can't go on."""
    result = check_record(TakesAStuckOnlyAtRelease(), "check")
    assert result.answer is Answer.COULDNT_CHECK, result
    assert "RefusedStuckError" in result.reason


def test_a_record_that_takes_no_stuck_entry_at_make_isnt_passed():
    """It refuses the samples' stuck entry at Make, so the check can't go on."""
    result = check_record(TakesAStuckOnlyAtReleaseOrWatchAndReport(), "check")
    assert result.answer is Answer.COULDNT_CHECK, result
    assert "RefusedStuckError" in result.reason
