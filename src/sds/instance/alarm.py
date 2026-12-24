"""The work alarm: which work needs an alert now, and one firing alert for each (rules 21 and 25).

The caller names the work. For each, the alarm asks the orchestrator's `past_limit`, and reads the
step the caller gives, if any: a refused or stopped step is an alert, and so is a step that says the
work came to the Warden, that it's stuck (D-127), that its change is held, rolled back or with
nothing rolled back (rule 36, D-154 addition 3), that it waits for the client's approval at Decide
(rule 2), or that its proposal version expired there unanswered (rule 21). Each condition it finds
is sent once, as a firing alert, through the caller's `SendsAlerts`. The key and the severity come
from the caller, from the work and the condition, so a pass run again gives the sender the same
alerts. The instance's sender is a book of them (`sds.instance.alert_book`), which sends one that's
still open again only after a set time, and alert-hub counts it as a repeat. Held work's key also
takes the whole periods of the caller's period, the setting `RAISE_HELD_AGAIN_AFTER`, since its
round's `Held`: within one period a pass sends the same alert, and after each period it's a new one,
so held work is raised to the Warden again and never waits silently (rule 21).

A launch Make left for the landlord's time limit (D-165) is raised from the record, not from the
step: the work goes on, so the step that left it is soon not the latest. It's read from where the
work stands (`Place.launches_left`) on every pass, whatever the step and whether or not the work is
past its limit, as one alert for each round with a launch left. Its key takes the round, so a pass
run again sends the same alert for one work, stage, and round, and alert-hub counts it as a repeat.
For work at its end nothing else can need an alert, so `AT_ITS_END` gives its launches left, and
`launches_left` raises them with no read of the work.

The alarm reads the record and asks nothing else. It never steps the work, and it doesn't read the
Warden's stop: an alarm reports and doesn't act. It adds nothing to the record.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Final, NoReturn, Protocol

from sds.instance.held_reraise import check_period, periods_held
from sds.modules.alert_hub.alert import Alert
from sds.modules.alert_hub.answers import Send, SendAnswer
from sds.orchestrator.conveyor import Orchestrator, Step, StepKind
from sds.orchestrator.entries import Entry, Expired, LaunchLeft, check_time
from sds.orchestrator.limits import PastLimit
from sds.orchestrator.place import Place, asks_the_client_at_decide, where_it_stands
from sds.orchestrator.says_why import named
from sds.orchestrator.stage_contract import Given
from sds.orchestrator.stages import Stage
from sds.record.work_list import Gist
from sds.watch_and_report.revert import not_back


class Condition(Enum):
    PAST_LIMIT = "past its limit"
    REFUSED = "refused"
    STOPPED = "stopped"
    CAME_TO_THE_WARDEN = "came to the Warden"
    STUCK = "stuck"
    HELD = "held"
    WAITING_FOR_THE_CLIENT = "waiting for the client's approval"
    EXPIRED = "expired unanswered"
    LAUNCH_LEFT = "a launch was left"


STEP_CONDITIONS: Final = {
    StepKind.REFUSED: Condition.REFUSED,
    StepKind.STOPPED: Condition.STOPPED,
    StepKind.CAME_TO_THE_WARDEN: Condition.CAME_TO_THE_WARDEN,
    StepKind.STUCK: Condition.STUCK,
    StepKind.CHANGE_HELD: Condition.HELD,
    StepKind.EXPIRED: Condition.EXPIRED,
}


# The stages where work may wait for other work.
SAYS_WHY: Final = frozenset({Stage.MAKE, Stage.RELEASE})


class Answer(Enum):
    ALERTED = "alerted"
    NOTHING_TO_RAISE = "nothing to raise"
    COULDNT_CHECK = "couldn't check"
    COULDNT_SEND = "couldn't send"

    def __bool__(self) -> NoReturn:
        raise TypeError("an alarm's answer has more than two values; compare it with `is`")


@dataclass(frozen=True)
class WorkAnswer:
    """What one work came to in a pass, for one condition.

    Alerted, that alert-hub has the alert, now or from an earlier pass, gives the condition and its
    key. Couldn't send gives the condition and a reason, and
    the key when the caller gave one. Couldn't check gives a reason. Nothing to raise gives neither.
    """

    work: str
    answer: Answer
    condition: Condition | None = None
    key: str | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.answer, Answer):
            raise ValueError(f"not an answer: {type(self.answer).__name__}")
        raised = self.answer in (Answer.ALERTED, Answer.COULDNT_SEND)
        if (self.condition is not None) is not raised:
            raise ValueError("alerted and couldn't send give a condition, and only they do")
        if self.answer is Answer.ALERTED and self.key is None:
            raise ValueError("alerted gives the key it sent")
        if self.key is not None and not raised:
            raise ValueError("only alerted and couldn't send give a key")
        has_reason = self.answer in (Answer.COULDNT_CHECK, Answer.COULDNT_SEND)
        if has_reason is not bool(self.reason.strip()):
            raise ValueError("couldn't check and couldn't send give a reason, and only they do")


class StepNotInRecordError(Exception):
    """The caller's step says the work stopped, came to the Warden, is stuck, is held, or waits for
    the client, and the record doesn't."""


class SendsAlerts(Protocol):
    """What sends one alert: `sds.modules.alert_hub.sender.AlertSender`, or one that reads its
    token at each send (`sds.instance.instance_secrets.TokenAtEachSend`)."""

    def send(self, alert: Alert) -> SendAnswer: ...


class AlertSetup(Protocol):
    """How alerts are set up, which the model hasn't settled, so the caller decides.

    Each is a function of the work and the condition. A key also takes `count`, which depends on
    the condition: for held work, the whole periods since its round's `Held`, which the key holds
    as its raised-again segment (`sds.modules.alert_hub.alert.raised_again`); for a launch left,
    the round it was left in, so each round's has its own key and the condition fixes the stage,
    Make; for every other condition, None, and the key holds no time or counter.
    """

    def key(self, work: str, condition: Condition, count: int | None) -> str: ...

    def severity(self, work: str, condition: Condition) -> str: ...


@dataclass(frozen=True)
class Raised:
    work: str
    condition: Condition
    title: str
    message: str
    count: int | None = None


def _at_its_end(work: str, entries: Sequence[Entry]) -> tuple[LaunchLeft, ...] | None:
    place = where_it_stands(work, entries)
    return None if place is None or not place.at_its_end else place.launches_left


# None for work that isn't at its end (`Place.at_its_end`).
AT_ITS_END: Final = Gist("the launches left of a work at its end", _at_its_end)


class Alarm:
    def __init__(
        self,
        orchestrator: Orchestrator,
        sender: SendsAlerts,
        setup: AlertSetup,
        held_every: int,
    ) -> None:
        """`held_every` is the setting `RAISE_HELD_AGAIN_AFTER`'s value, in seconds. A value it
        doesn't allow raises, naming it."""
        self._orchestrator = orchestrator
        self._sender = sender
        self._setup = setup
        self._held_every = check_period(held_every)

    def run(
        self, now: datetime, works: Iterable[str], steps: Mapping[str, Step] | None = None
    ) -> tuple[WorkAnswer, ...]:
        """One pass over `works`, each named once, in the order given.

        `steps` gives the latest step for any of `works`. A step for other work, a time with no
        time zone, or `works` given as one text, refuses the whole pass before anything is sent.
        One work that can't be checked or sent gives its answer, and the pass goes on.
        """
        check_time(now)
        if isinstance(works, str):
            raise ValueError("works is a sequence of work ids, not one id")
        named = tuple(dict.fromkeys(works))
        steps = dict(steps or {})
        others = sorted(set(steps) - set(named))
        if others:
            raise ValueError(f"a step for work the pass wasn't given: {', '.join(others)}")
        for step in steps.values():
            condition_of(step)
        answers: list[WorkAnswer] = []
        for work in named:
            answers += self._answer(work, now, steps.get(work))
        return tuple(answers)

    def _answer(self, work: str, now: datetime, step: Step | None) -> list[WorkAnswer]:
        try:
            raised = self.raised(work, now, step)
        except Exception as error:
            # Not swallowed: the work gives couldn't check, named by the error's type and the
            # reasons it says in SDS's own words. The message is left out, as it can hold a secret.
            reason = f"the work couldn't be checked: {named(error)}"
            return [WorkAnswer(work, Answer.COULDNT_CHECK, reason=reason)]
        if not raised:
            return [WorkAnswer(work, Answer.NOTHING_TO_RAISE)]
        return [self._send(one) for one in raised]

    def raised(self, work: str, now: datetime, step: Step | None) -> tuple[Raised, ...]:
        """What needs an alert now: past its limit, then the step's condition, then each launch
        left. Raises when the record or the limit can't be read."""
        found: list[Raised] = []
        past = self._orchestrator.past_limit(work, now)
        if past is not None:
            found.append(_past_limit(past, step))
        if step is not None:
            condition = condition_of(step)
            if condition is Condition.EXPIRED:
                found.append(_expired(work, self._orchestrator.record.entries(work)))
            elif condition is not None:
                found.append(self._from_step(work, now, step, condition))
        place = where_it_stands(work, self._orchestrator.record.entries(work))
        if place is None:
            raise LookupError("the work hasn't entered the flow")
        return (*found, *_launches_left(work, place.launches_left))

    def launches_left(self, work: str, left: Sequence[LaunchLeft]) -> tuple[WorkAnswer, ...]:
        """The alerts for work at its end that `left` these launches (`AT_ITS_END`)."""
        return tuple(self._send(one) for one in _launches_left(work, left))

    def _from_step(self, work: str, now: datetime, step: Step, condition: Condition) -> Raised:
        """A stop, work that came to the Warden, stuck work, held work, and work that waits for the
        client are said from the record, which the record screened, and a step the record doesn't
        hold raises. A refusal isn't in the record, so it's said from the step. A wait for the
        client names the work and the stage only, never the call's ask. Stuck work names the call
        whose reply holds why, never the reply's words, and a rollback that left the app not known
        to be back also says what SDS knows the app runs (D-162). Held work says its `Held`
        entry's words: the commit the app is back on, or that nothing was rolled back, and nothing
        from any reply or setting; and it counts the periods since its `Held`."""
        entries = self._orchestrator.record.entries(work)
        place = where_it_stands(work, entries)
        if place is None:
            raise LookupError("the work hasn't entered the flow")
        if condition is Condition.STOPPED:
            if place.stopped is None:
                raise StepNotInRecordError("the step says stopped, and the record doesn't")
            stage = place.stopped.stage.value
            title = f"Work stopped at {stage}: {work}"
            message = f"{work} stopped at {stage}: {place.stopped.reason}"
        elif condition is Condition.CAME_TO_THE_WARDEN:
            came = place.came_to_the_warden
            if came is None:
                raise StepNotInRecordError(
                    "the step says it came to the Warden; the record doesn't"
                )
            stage = came.stage.value
            title = f"Work came to the Warden at {stage}: {work}"
            message = f"{work} came to the Warden at {stage}: {came.said}"
        elif condition is Condition.STUCK:
            title, message = _stuck(work, place, entries)
        elif condition is Condition.HELD:
            return _held(work, place, now, self._held_every)
        elif condition is Condition.WAITING_FOR_THE_CLIENT:
            waits = place.unanswered
            if waits is None or not asks_the_client_at_decide(waits):
                raise StepNotInRecordError(
                    "the step says it waits for the client; the record doesn't"
                )
            stage = waits.stage.value
            title = f"Work waiting for the client's approval at {stage}: {work}"
            message = f"{work} waits at {stage} for the client's approval."
        else:
            stage = place.stage.value
            title = f"Work refused at {stage}: {work}"
            message = f"What happens next to {work} at {stage} is refused: {step.reason}"
        return Raised(work, condition, title, message)

    def _send(self, raised: Raised) -> WorkAnswer:
        work, condition = raised.work, raised.condition
        try:
            key = self._setup.key(work, condition, raised.count)
            severity = self._setup.severity(work, condition)
        except Exception as error:
            # Not swallowed: the work gives couldn't send, named by the error's type.
            reason = f"the caller gave no key or severity: {type(error).__name__}"
            return WorkAnswer(work, Answer.COULDNT_SEND, condition, reason=reason)
        alert = Alert(
            key=key,
            severity=severity,
            status="firing",
            title=raised.title,
            message=raised.message,
        )
        try:
            sent = self._sender.send(alert)
        except Exception as error:
            # Not swallowed: the sender gives an answer for every failure it knows of, so this is
            # one it doesn't. The work gives couldn't send, named by the error's type.
            reason = f"the sender raised: {type(error).__name__}"
            return WorkAnswer(work, Answer.COULDNT_SEND, condition, key, reason)
        if sent.answer is Send.SENT:
            return WorkAnswer(work, Answer.ALERTED, condition, key)
        return WorkAnswer(
            work, Answer.COULDNT_SEND, condition, key, f"{sent.answer.value}: {sent.reason}"
        )


def _launches_left(work: str, launches: Sequence[LaunchLeft]) -> tuple[Raised, ...]:
    """One alert for each round whose launch Make left, said from its `LaunchLeft` entry: the work,
    the stage, the round, and why, in SDS's own words, and nothing from any reply."""
    return tuple(
        Raised(
            work,
            Condition.LAUNCH_LEFT,
            f"Launch left at {left.stage.value}: {work}, round {left.round}",
            f"{work} {left.said}.",
            left.round,
        )
        for left in launches
    )


def condition_of(step: Step) -> Condition | None:
    """The condition a step raises, or None for a step that isn't an alert. A step that's an
    alert of a kind the alarm doesn't know refuses."""
    if type(step) is not Step:
        raise ValueError(f"not a step: {type(step).__name__}")
    if not step.alert:
        return None
    if step.waits_for_the_client:
        return Condition.WAITING_FOR_THE_CLIENT
    condition = STEP_CONDITIONS.get(step.kind)
    if condition is None:
        raise ValueError(f"a step that's an alert of a kind the alarm doesn't know: {step.kind}")
    return condition


def _stuck(work: str, place: Place, entries: Sequence[Entry]) -> tuple[str, str]:
    """The title and message for stuck work, from its `Stuck` entry, and, at Watch and report, what
    SDS knows the app runs when the rollback hasn't put it back, in SDS's fixed words
    (`sds.watch_and_report.revert.not_back`, D-162)."""
    if place.stuck is None:
        raise StepNotInRecordError("the step says stuck, and the record doesn't")
    stage = place.stuck.stage
    message = f"{work} is {place.stuck.said}"
    if stage is Stage.WATCH_AND_REPORT:
        given = Given(work=work, stage=stage, round=place.stuck.round, entries=tuple(entries))
        runs = not_back(given, place.stuck.call_name)
        if runs is not None:
            message = f"{message}; {runs}"
    return f"Work stuck at {stage.value}: {work}", message


def _expired(work: str, entries: Sequence[Entry]) -> Raised:
    """The alert for work whose proposal version expired unanswered at Decide, from its latest
    `Expired` entry: the version's number and nothing else from the record."""
    expired = [entry for entry in entries if isinstance(entry, Expired)]
    if not expired:
        raise StepNotInRecordError("the step says expired, and the record doesn't")
    number = expired[-1].number
    return Raised(
        work,
        Condition.EXPIRED,
        f"Work expired unanswered at Decide: {work}",
        f"{work}'s proposal version {number} expired at Decide with no answer from the client, "
        "so the work ends and nothing changes.",
    )


def _held(work: str, place: Place, now: datetime, every: timedelta) -> Raised:
    """Held work's alert, from its `Held` entry, with the whole periods of `every` since it."""
    if place.held is None:
        raise StepNotInRecordError("the step says held, and the record doesn't")
    stage = place.held.stage.value
    return Raised(
        work,
        Condition.HELD,
        f"Work held at {stage}: {work}",
        f"{work} is {place.held.said}",
        periods_held(place.held.at, now, every),
    )


def _past_limit(past: PastLimit, step: Step | None) -> Raised:
    """Said from when the limit counts from, the work's arrival or the Warden's last retry that
    counts, and from the limit, never from the time of the pass, so each pass sends the same
    alert while the work waits for the same thing. Where work waits for other work, at Make and at
    Release, it also says why, in the step's own words, since what ends the wait may be the Warden's
    act on the other (`sds.orchestrator.beside_a_rollback`, `beside_a_rotation`)."""
    stage = past.stage.value
    why = ""
    if step is not None and step.kind is StepKind.WAITING and past.stage in SAYS_WHY:
        why = f" Now, {step.reason}."
    return Raised(
        past.work,
        Condition.PAST_LIMIT,
        f"Work past its time limit at {stage}: {past.work}",
        f"{past.work}'s time at {stage} counts from {past.since.isoformat()}, and its limit there "
        f"is {past.limit}.{why}",
    )
