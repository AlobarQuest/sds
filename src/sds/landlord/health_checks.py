"""The checks of what the landlord runs on, each with one of three answers. `readiness` puts them
beside the others, and only the health answer and the heartbeat read them: none refuses an ask.

- Docker and Coolify each reply now. Each is asked on a schedule (`Asked`), never by a request for
  the landlord's health. No reply, or a wrong one, is failed. A question that was never sent or was
  refused outright, no answer yet, or an answer older than its time couldn't check.
- The reaper finished a pass within its time (`Reaped`). Past it is failed, and before the first
  pass within it couldn't check. A pass goes on past what it can't remove, which it logs, so this
  says the reaper runs, not that everything past its time limit is gone.
- Docker's storage has the free disk set (`free_disk`), read from the landlord's own state folder:
  it's on a named volume, which Docker keeps in its storage, so no other mount is needed.
"""

import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from sds.checks.result import Answer, Result
from sds.landlord.docker import MIB
from sds.landlord.logs import log
from sds.landlord.vendors import NothingMade, VendorFailed

DOCKER: Final = "Docker's reply"
COOLIFY: Final = "Coolify's reply"
REAPER: Final = "the reaper's passes"
DISK: Final = "the free disk"


class Asked:
    """What a vendor last answered to `ask`, which raises `VendorFailed` when it doesn't reply as it
    should. An answer older than `stale_after_s` couldn't check."""

    def __init__(
        self,
        check: str,
        ask: Callable[[], object],
        stale_after_s: float,
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        self._check = check
        self._ask = ask
        self._stale_after_s = stale_after_s
        self._now = now
        self._last: tuple[Result, float] | None = None

    def ask_on_schedule(self) -> None:
        """Asks, and keeps the answer; one that isn't passed is logged."""
        found = self._asked()
        self._last = found, self._now()
        if found.answer is not Answer.PASSED:
            log(found.check, answer=found.answer.value, reason=found.reason)

    def look(self) -> Result:
        """The last answer. This asks nothing."""
        last = self._last
        if last is None:
            return self._couldnt_check("it hasn't been asked yet")
        found, at = last
        if self._now() - at > self._stale_after_s:
            return self._couldnt_check("its last answer is too old")
        return found

    def _asked(self) -> Result:
        try:
            self._ask()
        except NothingMade as error:
            # Not swallowed: a question never sent, or refused outright, says nothing of the reply.
            return self._couldnt_check(str(error))
        except VendorFailed as error:
            # Not swallowed: no reply, or a wrong one, is the answer looked for.
            return Result(self._check, Answer.FAILED, f"{self._check}: {error}")
        except Exception as error:
            # Not swallowed: couldn't check, by the error's type alone, since its text can quote a
            # reply.
            return self._couldnt_check(type(error).__name__)
        return Result(self._check, Answer.PASSED)

    def _couldnt_check(self, reason: str) -> Result:
        return Result(self._check, Answer.COULDNT_CHECK, f"{self._check}: {reason}")


class Reaped:
    """When the reaper last finished a pass, and whether that's within `within_s`."""

    def __init__(self, within_s: float, now: Callable[[], float] = time.monotonic) -> None:
        self._within_s = within_s
        self._now = now
        self._started = now()
        self._last: float | None = None

    def finished(self) -> None:
        self._last = self._now()

    def look(self) -> Result:
        last = self._last
        since = self._started if last is None else last
        if self._now() - since > self._within_s:
            reason = f"the reaper finished no pass in the last {self._within_s:.0f} seconds"
            return Result(REAPER, Answer.FAILED, reason)
        if last is None:
            reason = "the reaper hasn't finished its first pass"
            return Result(REAPER, Answer.COULDNT_CHECK, reason)
        return Result(REAPER, Answer.PASSED)


def free_disk(folder: Path, least_mib: int) -> Result:
    """Whether the storage `folder` is on has at least `least_mib` free."""
    try:
        found = os.statvfs(folder)
    except OSError as error:
        # Not swallowed: a disk that can't be read is couldn't check, by the error's type alone,
        # since its text holds the path.
        reason = f"the free disk couldn't be read: {type(error).__name__}"
        return Result(DISK, Answer.COULDNT_CHECK, reason)
    free_mib = found.f_bavail * found.f_frsize // MIB
    if free_mib < least_mib:
        reason = f"Docker's storage has {free_mib} MiB free, below the {least_mib} MiB set"
        return Result(DISK, Answer.FAILED, reason)
    return Result(DISK, Answer.PASSED)


@dataclass(frozen=True)
class HealthChecks:
    docker: Asked
    coolify: Asked
    reaper: Reaped
    disk: Callable[[], Result]
