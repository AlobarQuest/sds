"""The lane that keeps Change Manager able to reach the instance. Every `every`, it asks Change
Manager whether the instance takes the credential it holds (`change_manager_check`). Failed, and
only failed, puts the credential back (`sds.identity_and_secrets.put_back`), so a container the
hosting replaced works again with no person. Couldn't check places nothing.

A put-back that didn't end with a passed check is reported to be raised at once, and tried again at
the next run. A check that hasn't passed for longer than `time_limit`, because it couldn't check or
a rotation is under way, is reported too, so it never waits silently (rule 21). The Warden's stop
isn't a failure: the runner starts no run under it, and a run it holds right before the place
reports only that. How long a check hasn't passed is kept in memory, so a new process counts again.

An asked-for check is a read, so it adds nothing to the record; each place is in the log.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Final

from sds.checks.result import Answer
from sds.identity_and_secrets.put_back import PutBackAnswer

NOT_IN_TIME: Final = "its check hasn't passed within its time limit"
# What a put-back comes to that's raised at once.
RAISED: Final = frozenset(
    {
        PutBackAnswer.NO_VALUE,
        PutBackAnswer.REFUSED,
        PutBackAnswer.COULDNT_PLACE,
        PutBackAnswer.STILL_REFUSED,
        PutBackAnswer.UNSURE,
    }
)


@dataclass(frozen=True)
class CredentialReport:
    """What one run came to. `works` says the check passed. `raise_it` says what to raise, in fixed
    words, or None for nothing."""

    works: bool
    raise_it: str | None = None


@dataclass(kw_only=True)
class CredentialLane:
    """`check` gives Change Manager's answer to a check begun after the ask."""

    check: Callable[[], Answer]
    put_back: Callable[[], PutBackAnswer]
    every: timedelta
    time_limit: timedelta
    _last: datetime | None = field(default=None, init=False)
    _not_passed_since: datetime | None = field(default=None, init=False)

    def report(self, now: datetime) -> tuple[CredentialReport, ...]:
        if self._last is not None and now < self._last + self.every:
            return ()
        self._last = now
        return (self._report(now),)

    def _report(self, now: datetime) -> CredentialReport:
        checked = self.check()
        came_to = self.put_back() if checked is Answer.FAILED else None
        if checked is Answer.PASSED or came_to is PutBackAnswer.BACK:
            self._not_passed_since = None
            return CredentialReport(works=True)
        if came_to is PutBackAnswer.HELD:
            return CredentialReport(works=False)
        if self._not_passed_since is None:
            self._not_passed_since = now
        if came_to in RAISED:
            return CredentialReport(works=False, raise_it=came_to.value)
        late = now - self._not_passed_since > self.time_limit
        return CredentialReport(works=False, raise_it=NOT_IN_TIME if late else None)
