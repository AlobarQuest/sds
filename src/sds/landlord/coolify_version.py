"""Coolify's version, which the landlord reads at its start. It acts for no one until it has read
one of `TESTED_VERSIONS`: another version may answer the same request with something else, and the
landlord holds the full hosting credential (rule 18).

The list is code, not a setting: a version is added once SDS has been proven on it. A version that
isn't on it is failed, and one that couldn't be read is couldn't check, never a pass. Either way
every ask is couldn't check, and the landlord isn't ready. The version is read again at the next
ask, and every `READ_EVERY_S` seconds, since the kit places Coolify's token only after the first
start. A tested one isn't read again until the next start. A look at the landlord's readiness never
reads it: that's `found`.
"""

import threading
from collections.abc import Callable
from typing import Final

from sds.checks.result import Answer, Result
from sds.landlord.logs import log
from sds.landlord.vendors import VendorFailed

TESTED_VERSIONS: Final = frozenset({"4.7.13"})
READ_EVERY_S: Final = 60.0
CHECK: Final = "Coolify's version"


class CoolifysVersion:
    """What the landlord last found of the version that `read` gives."""

    def __init__(self, read: Callable[[], str]) -> None:
        self._read = read
        self._lock = threading.Lock()
        self._found: Result | None = None

    def found(self) -> Result:
        """What was last found, with nothing read."""
        if self._found is None:
            return Result(CHECK, Answer.COULDNT_CHECK, "Coolify's version hasn't been read yet")
        return self._found

    def look(self) -> Result:
        """What's found, after reading the version again unless a tested one was read already. While
        another thread reads it, this is couldn't check at once, so no ask waits its turn."""
        if self._found is not None and self._found.answer is Answer.PASSED:
            return self._found
        if not self._lock.acquire(blocking=False):
            return Result(CHECK, Answer.COULDNT_CHECK, "Coolify's version is being read")
        try:
            self._found = self._judged()
            return self._found
        finally:
            self._lock.release()

    def look_on_schedule(self) -> None:
        """Looks, and logs what's found, until it's a tested one."""
        if self._found is None or self._found.answer is not Answer.PASSED:
            found = self.look()
            log(CHECK, answer=found.answer.value, reason=found.reason)

    def _judged(self) -> Result:
        try:
            version = self._read()
        except VendorFailed as error:
            # Not swallowed: a version that wasn't read is couldn't check, with the reason.
            return Result(CHECK, Answer.COULDNT_CHECK, f"Coolify's version wasn't read: {error}")
        if version not in TESTED_VERSIONS:
            return Result(CHECK, Answer.FAILED, f"SDS isn't tested on Coolify {version}")
        return Result(CHECK, Answer.PASSED)
