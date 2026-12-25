"""The alerts the runner has raised: which alert-hub took, and when, and which it hasn't (rule 21).

`AlertBook` stands in front of the runner's sender and meets `sds.instance.alarm.SendsAlerts`.
What it holds is in memory, never the record (rule 28), and an alert is known by its key.

- **Not taken yet.** An alert that alert-hub didn't take, or isn't known to have taken, is tried
  once in every pass until it does, whether or not it's raised again: `end_of_pass` tries each one
  the pass itself didn't.
- **Still open.** A condition raised again after alert-hub took it is sent again only once `every`
  has passed since. Until then `send` gives the answer alert-hub gave.
- **Closed.** `now_open` says which conditions a part of a pass found open. One that a whole look no
  longer finds is over: its alert is resolved here, so nothing that raises one has to. It's sent at
  once when it opens again.
- **Left open.** An alert that `now_open` is never told of is never resolved here: one for something
  that happened once, and one whose condition ended in a way that a person has to look at. Its key
  says so (`sds.instance.alert_keys`), and a person closes it in alert-hub.
- **Over.** A resolved alert is tried in every pass until alert-hub takes it, and is then forgotten.
  alert-hub ignores one for an alert that isn't open. Firing and resolved alerts on one key reach
  alert-hub in the order they were raised: each waits until it has taken those before it. So a
  condition that ended before its alert was taken is still told, and one that opens again is told
  as new.
- **Refused.** An alert refused as it's written, such as one too long, would be refused every time.
  So `INSTEAD`, in fixed words, goes in its place on the same key, and the log says why. Until
  alert-hub takes that one, whatever is raised on the key is answered by it.
- **After a restart** nothing here is known, so each condition that's still open is sent again:
  twice is better than never. An alert raised for something that happened once, and that alert-hub
  never took, ends with the process, and its log line stays. So an alert whose condition ended
  before this process first looked stays open until a person closes it, but for two that are read
  anew and resolved after each start: a member's app that's up, and an exposed secret whose rotation
  ended with the new value in use.

The path to alert-hub is checked at the first pass, again at each pass until something is taken, and
again once nothing has been taken for `check_every`. The check sends `check`: an alert as resolved,
on a key that never fires. alert-hub ignores a resolved alert that isn't open, and tells no one
(`sds.modules.alert_hub.sender`). `path` gives what's known as a check's answer, which health shows
and the heartbeat rests on. A send that alert-hub hasn't answered yet is couldn't check there, not
failed, but a failure before it stands until something is taken.

The runner's loop calls everything here but `owe` and `path`, which any thread may.
"""

import threading
from collections.abc import Callable, Collection, Hashable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Final

import structlog

from sds.checks.result import Result
from sds.checks.run_check import CouldntCheckError, Found, run_check
from sds.instance.alarm import SendsAlerts
from sds.instance.kinds import WholeNumber
from sds.instance.off_the_loop import NotAnsweredYet
from sds.modules.alert_hub.alert import RESOLVED, Alert
from sds.modules.alert_hub.answers import Send, SendAnswer

LOG = structlog.get_logger(__name__)

ALERT_AGAIN_AFTER: Final = WholeNumber(
    name="alert_again_after",
    meaning="The seconds before the alert for a condition that's still open is sent again.",
    lowest=60,
    highest=24 * 60 * 60,
    zero_allowed=False,
    default=6 * 60 * 60,
)

NO_LONGER_FOUND: Final = "SDS looked again, and no longer finds what this alert told of."
REFUSED_TITLE: Final = "An alert was refused as it was written"
INSTEAD: Final = (
    "The alert on this key was refused, so this one goes in its place. The log says why."
)

PATH_CHECK: Final = "alerts reach alert-hub"
NOT_CHECKED: Final = "nothing has been sent to alert-hub since this process started"
NOT_ANSWERED: Final = "alert-hub hasn't answered what was last sent to it yet"
NOT_TAKEN: Final = "alert-hub hasn't taken what was last sent to it; the instance's log says why"


@dataclass
class _Kept:
    """`taken` is alert-hub's answer once it took the alert, at `at`. `tried` is this pass's answer
    while it hasn't, and `failed` says that one in any pass was more than an answer not come yet.
    `unanswered` says one was that. `closed` says the condition isn't open any more, or never stays
    open. `instead` says the alert as it was written was refused, so `alert` is the one in fixed
    words. `before` are the alerts on the same key that alert-hub has to take first."""

    alert: Alert
    taken: SendAnswer | None = None
    at: datetime | None = None
    tried: SendAnswer | None = None
    failed: bool = False
    unanswered: bool = False
    closed: bool = False
    instead: bool = False
    before: tuple["_Kept", ...] = ()


class AlertBook:
    """`clock` gives the time, with a zone. `check` is the alert that checks the path, or None for
    a book that never checks it, and `check_every` how long the path may go with nothing taken
    before it's checked again."""

    def __init__(
        self,
        sender: SendsAlerts,
        clock: Callable[[], datetime],
        every: timedelta,
        check: Alert | None = None,
        check_every: timedelta = timedelta.max,
    ) -> None:
        self.every = every
        self._check_every = check_every
        self._sender = sender
        self._clock = clock
        self._check = check
        self._lock = threading.Lock()
        self._kept: dict[str, _Kept] = {}
        self._open: dict[Hashable, frozenset[str]] = {}
        self._last: SendAnswer | None = None
        # Whether the last send that was answered failed.
        self._failed = False
        self._last_at = clock()

    def send(self, alert: Alert) -> SendAnswer:
        """alert-hub's answer to `alert`, sent now unless this pass tried it already or alert-hub
        took it less than `every` ago."""
        over = alert.status == RESOLVED
        with self._lock:
            kept = self._kept.get(alert.key)
            if kept is not None and kept.alert.status != alert.status:
                # The condition ended or opened again, so this is another alert, after that one.
                kept = self._kept[alert.key] = _after(kept, alert)
            if kept is not None and kept.taken is None and kept.tried is not None:
                kept.closed = over
                if not kept.instead:
                    kept.alert = alert
                return kept.tried
            if kept is not None and kept.taken is not None and not self._is_due(kept):
                return kept.taken
            if kept is not None and kept.taken is None and kept.instead:
                kept.closed = over
            else:
                before = () if kept is None or kept.taken is not None else kept.before
                kept = self._kept[alert.key] = _Kept(alert, closed=over, before=before)
        return self._try(kept)

    def now_open(
        self,
        group: Hashable,
        keys: Collection[str],
        *,
        whole: bool,
        unchecked: Collection[str] = (),
    ) -> None:
        """`keys` are the alerts found open among `group`'s. When the group was looked at `whole`,
        any other of its alerts is over, and `end_of_pass` sends its resolved alert, unless one was
        raised here; otherwise nothing is known of the others. Nor is it of those in `unchecked`,
        which a whole look couldn't check, so they stay as they were."""
        before = self._open.pop(group, frozenset())
        found = frozenset(keys) | (before & frozenset(unchecked) if whole else before)
        if found:
            self._open[group] = found
        with self._lock:
            for key in before - found:
                kept = self._kept.get(key)
                if kept is not None and kept.alert.status != RESOLVED:
                    over = replace(kept.alert, status=RESOLVED, message=NO_LONGER_FOUND)
                    self._kept[key] = _after(kept, over)

    def owe(self, alert: Alert) -> None:
        """Try `alert`, for something that happened once, in every pass until alert-hub takes
        it."""
        with self._lock:
            self._kept[alert.key] = _Kept(alert, failed=True, closed=True)

    def end_of_pass(self) -> None:
        """Try each alert not taken that this pass didn't try, and check the path when the last
        thing sent on it wasn't taken, or nothing was sent yet."""
        for kept in self._not_taken():
            if kept.tried is None:
                answer = self._try(kept)
                if answer.answer is not Send.SENT:
                    LOG.error("an alert couldn't be sent", key=kept.alert.key, reason=answer.reason)
        with self._lock:
            for kept in self._kept.values():
                kept.tried = None
        if self._check is not None and self._path_is_due():
            answer = self._ask(self._check)
            if answer.answer is Send.SENT:
                LOG.info("the path to alert-hub was checked")
            else:
                LOG.error("the path to alert-hub failed its check", reason=answer.reason)

    def path(self) -> Result:
        """Passed when alert-hub took the last thing sent and every alert raised; failed when it
        didn't, until it takes something; couldn't check while nothing has been sent, or an answer
        hasn't come yet."""
        return run_check(PATH_CHECK, self._path)

    def _path(self) -> Found:
        last, waited_for = self._last, self._not_taken()
        if self._failed or any(kept.failed for kept in waited_for):
            return Found(1, "path to alert-hub", problems=(NOT_TAKEN,))
        if last is None:
            raise CouldntCheckError(NOT_CHECKED)
        if isinstance(last, NotAnsweredYet) or any(kept.unanswered for kept in waited_for):
            raise CouldntCheckError(NOT_ANSWERED)
        return Found(1, "path to alert-hub")

    def _not_taken(self) -> list[_Kept]:
        with self._lock:
            return [kept for kept in self._kept.values() if kept.taken is None]

    def _path_is_due(self) -> bool:
        if self._last is None or self._last.answer is not Send.SENT:
            return True
        return self._has_passed(self._check_every, self._last_at)

    def _is_due(self, kept: _Kept) -> bool:
        return kept.at is None or self._has_passed(self.every, kept.at)

    def _has_passed(self, period: timedelta, since: datetime) -> bool:
        """So too when `since` is later than now, by a clock that was wrong."""
        return not timedelta(0) <= self._clock() - since < period

    def _try(self, kept: _Kept) -> SendAnswer:
        while kept.before:
            answer = self._try(kept.before[0])
            if answer.answer is not Send.SENT:
                return self._not_taken_yet(kept, answer)
            kept.before = kept.before[1:]
        alert = kept.alert
        answer = self._ask(alert)
        if answer.answer is Send.REFUSED and not kept.instead:
            LOG.error("an alert was refused as it was written", key=alert.key, reason=answer.reason)
            kept.alert = replace(alert, title=REFUSED_TITLE, message=INSTEAD)
            kept.instead = True
            answer = self._ask(kept.alert)
        if answer.answer is not Send.SENT:
            return self._not_taken_yet(kept, answer)
        with self._lock:
            kept.taken, kept.at = answer, self._clock()
            if kept.closed and self._kept.get(alert.key) is kept:
                del self._kept[alert.key]
        LOG.info("an alert was sent", key=alert.key)
        return answer

    def _not_taken_yet(self, kept: _Kept, answer: SendAnswer) -> SendAnswer:
        with self._lock:
            kept.tried = answer
            if isinstance(answer, NotAnsweredYet):
                kept.unanswered = True
            else:
                kept.failed = True
        return answer

    def _ask(self, alert: Alert) -> SendAnswer:
        try:
            answer = self._sender.send(alert)
        except Exception as error:
            # Not swallowed: couldn't send, named by the error's type, and tried again next pass.
            answer = SendAnswer(
                Send.COULDNT_SEND, reason=f"the sender raised: {type(error).__name__}"
            )
        self._last, self._last_at = answer, self._clock()
        if not isinstance(answer, NotAnsweredYet):
            self._failed = answer.answer is not Send.SENT
        return answer


def _after(kept: _Kept, alert: Alert) -> _Kept:
    """`alert`, on the key of `kept`, which alert-hub has to take first if it hasn't. The new one
    holds the whole order, so each is sent once, and waits for the next pass if `kept` was tried in
    this one."""
    after = _Kept(alert, closed=alert.status == RESOLVED)
    if kept.taken is None:
        after.before, kept.before = (*kept.before, kept), ()
        after.tried, after.failed, after.unanswered = kept.tried, kept.failed, kept.unanswered
    return after


class SentOrOwed:
    """`sender`, whose alert is given to the runner's `book` to try again when it isn't taken.
    Each alert here is for something that happened once, such as a server error."""

    def __init__(self, sender: SendsAlerts, book: AlertBook) -> None:
        self._sender = sender
        self._book = book

    def send(self, alert: Alert) -> SendAnswer:
        try:
            answer = self._sender.send(alert)
        except Exception:
            # Not swallowed: raised on, once the alert is owed.
            self._book.owe(alert)
            raise
        if answer.answer is not Send.SENT:
            self._book.owe(alert)
        return answer
