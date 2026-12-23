"""Rule 21, for the record's one runner: a second runner waits, so nothing is asked or paid for
twice; a runner that loses the lock acts no further; one asked to end lets the lock go once its work
has stopped; and nothing that waits for the lock waits silently."""

import threading

import pytest
from sqlalchemy.exc import OperationalError
from structlog.testing import capture_logs

from sds.instance.acting import Acting, NotTheRunnerError, RunnersRecord
from sds.instance.alarm import Condition
from sds.instance.alert_keys import WorkAlerts
from sds.instance.one_runner import LONG_WAIT, OneRunner
from sds.instance.runner import Runner
from sds.instance.runner_alerts import RunnerAlert
from sds.orchestrator.conveyor import StepKind
from sds.orchestrator.entries import Expired, ModelSendStarted, ModelSent, Moved, Replied, StageLine
from sds.orchestrator.place import where_it_stands
from sds.orchestrator.stages import Stage
from sds.propose.proposal_version import fingerprint
from sds.record.engine import open_engine
from sds.record.samples import VERSION
from tests.instance.conftest import INSTANCE
from tests.instance.run.conftest import UNOPENED
from tests.instance.run.long_work.conftest import long_flow
from tests.instance.run.one_runner.conftest import COST, LONGEST
from tests.make.change.conftest import DONE, WRITE, Model

__all__ = ["long_flow"]

NOT_TAKEN = RunnerAlert.LOCK_NOT_TAKEN.title


def cost_of(shared):
    place = where_it_stands(shared.work, shared.record.entries(shared.work))
    assert place is not None
    return place.cost


def test_rule_21_two_runners_make_one_model_call_and_its_cost_is_kept(shared, process):
    first, second = process().start(), process()
    assert shared.gate.entered.wait(LONGEST)
    second.start()
    assert second.lock.refused.wait(LONGEST)

    first.ending.set()
    # Its call is still under way, so the lock is still the first's.
    second.lock.refused.clear()
    assert second.lock.refused.wait(LONGEST)
    assert not second.lock.taken.is_set()

    shared.gate.opened.set()
    first.ends()
    assert second.lock.taken.wait(LONGEST)
    second.close()

    assert (len(first.asked), len(second.asked)) == (1, 0)
    assert (first.raised, second.raised) == ([], [])
    assert len(shared.of(Replied)) == 1
    assert cost_of(shared) == COST


def test_rule_21_a_runner_whose_connection_is_cut_adds_nothing_and_the_next_one_goes_on(
    shared, process, database
):
    first = process().start()
    assert shared.gate.entered.wait(LONGEST)
    kept = list(shared.record.kept)

    database.server.run(f"SELECT pg_terminate_backend({first.lock.process_id()})")
    first.ends()
    [raised] = first.raised
    assert type(raised) is NotTheRunnerError

    # The call it had out answers now: its reply isn't kept, and it asks nothing more.
    shared.gate.opened.set()
    first.background.wait_until_idle()
    with pytest.raises(NotTheRunnerError):
        first.wired.orchestrator.record.add(kept[0])
    with pytest.raises(NotTheRunnerError):
        first.acting.check()
    assert shared.record.kept == kept
    assert len(first.asked) == 1

    second = process().start()
    assert second.lock.taken.wait(LONGEST)
    second.close()
    assert second.raised == []


class PassesTime(threading.Event):
    """An `ending` whose wait takes no time, and which is set after `waits` of them."""

    def __init__(self, waits):
        super().__init__()
        self.left = waits
        self.waited = []

    def wait(self, timeout=None):
        self.waited.append(timeout)
        self.left -= 1
        if self.left <= 0:
            self.set()
        return self.is_set()


class Answers:
    """A lock that gives, or raises, each of `answers` in turn, and then the last of them."""

    def __init__(self, *answers):
        self.answers = list(answers)

    def held(self):
        return True

    def take(self):
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer


def waiting(wired, clock, sender, lock, poll):
    """A runner that waits for `lock`, on a database it never opens."""
    return OneRunner(
        wired,
        clock,
        lock=lock,
        acting=Acting(lock),
        engine=open_engine(UNOPENED),
        sender=sender,
        poll=poll,
    )


def test_rule_21_a_record_that_cant_be_asked_for_its_lock_is_raised_and_asked_again(
    wired, clock, sender, hub
):
    ending = PassesTime(3)
    lock = Answers(OperationalError("made-up", None, Exception("zz-secret")))

    waiting(wired, clock, sender, lock, poll=1.0).run(ending)

    assert ending.waited == [wired.every] * 3
    # Still open, so it's sent once until the set time has passed.
    assert [alert["title"] for alert in hub.sent] == [NOT_TAKEN]
    assert "OperationalError" in hub.sent[0]["message"]
    assert "zz-secret" not in str(hub.sent)


def test_rule_21_an_alert_about_the_lock_that_couldnt_be_sent_is_tried_again(
    wired, clock, sender, hub
):
    hub.raises = OSError("made-up")
    lock = Answers(OperationalError("made-up", None, Exception("zz-secret")))

    waiting(wired, clock, sender, lock, poll=1.0).run(PassesTime(3))

    assert [alert["title"] for alert in hub.sent] == [NOT_TAKEN] * 3


def test_rule_21_an_alert_about_the_lock_is_tried_again_while_another_runner_holds_it(
    wired, clock, sender, hub
):
    hub.raises = OSError("made-up")
    lock = Answers(OperationalError("made-up", None, Exception("zz-secret")), False)

    waiting(wired, clock, sender, lock, poll=float(wired.every)).run(PassesTime(4))

    assert [alert["title"] for alert in hub.sent] == [NOT_TAKEN] * 4


def test_rule_21_a_wait_for_another_runner_is_raised_only_once_its_long(wired, clock, sender, hub):
    waiting(wired, clock, sender, Answers(False), poll=LONG_WAIT / 4).run(PassesTime(4))
    assert hub.sent == []

    waiting(wired, clock, sender, Answers(False), poll=LONG_WAIT / 4).run(PassesTime(10))
    assert [alert["title"] for alert in hub.sent] == [NOT_TAKEN]


@pytest.fixture
def expired(record, clock):
    """Work whose proposal version expired at Decide, added by a runner that ended before the next
    step."""
    record.add(Moved(work="work-a", stage=Stage.DECIDE, round=1, by=INSTANCE, at=clock()))
    record.add(
        Expired(
            work="work-a",
            stage=Stage.DECIDE,
            round=1,
            by=INSTANCE,
            at=clock(),
            number=1,
            fingerprint=fingerprint(VERSION),
        )
    )
    return "work-a"


def one_pass_long(wired, clock):
    """A runner whose loop ends after each pass."""
    return Runner(wired, clock, wait=lambda seconds: True)


def a_pass(runner):
    """One pass of the runner's loop."""
    runner.run(threading.Event())


def expiry_alerts(hub, wired):
    key = WorkAlerts(wired.instance).key("work-a", Condition.EXPIRED, None)
    return [alert for alert in hub.sent if alert["key"] == key]


def test_rule_21_the_next_runner_sends_an_expiry_alert_that_wasnt_known_to_be_sent(
    wired, record, clock, hub, expired
):
    hub.raises = OSError("made-up")
    a_pass(one_pass_long(wired, clock))
    assert [type(entry) for entry in record.entries(expired)] == [Moved, Expired]

    hub.raises = None
    hub.sent.clear()
    following = one_pass_long(wired, clock)
    a_pass(following)
    assert len(expiry_alerts(hub, wired)) == 1

    # Sent, so the work goes on to its end and the alert isn't sent again.
    a_pass(following)
    assert len(expiry_alerts(hub, wired)) == 1


def test_rule_21_an_expiry_this_runner_added_isnt_passed_over_until_its_alert_is_sent(
    wired, record, clock, hub
):
    a_pass(one_pass_long(wired, clock))
    clock.now += wired.orchestrator.limits.of(Stage.DECIDE) * 2
    hub.raises = OSError("made-up")
    runner = one_pass_long(wired, clock)
    a_pass(runner)
    [work] = {entry.work for entry in record.kept if type(entry) is Expired}
    lines = [entry for entry in record.kept if type(entry) is StageLine]
    a_pass(runner)
    assert [entry for entry in record.kept if type(entry) is StageLine] == lines

    hub.raises = None
    a_pass(runner)
    a_pass(runner)

    decided = [entry for entry in record.kept if type(entry) is StageLine]
    assert (work, Stage.DECIDE) in {(entry.work, entry.stage) for entry in decided}


def test_rule_21_an_expiry_added_by_a_step_that_raised_is_still_raised(wired, record, clock, hub):
    runner = Runner(wired, clock)
    runner.one_pass()
    clock.now += wired.orchestrator.limits.of(Stage.DECIDE) * 2
    real = record.add

    def add(entry):
        real(entry)
        if type(entry) is Expired:
            raise OSError("made-up: the answer was lost")

    record.add = add
    hub.sent.clear()
    runner.one_pass()
    runner.one_pass()

    assert "Work expired unanswered at Decide" in str([alert["title"] for alert in hub.sent])


def test_rule_21_a_model_attempt_ends_between_sends_when_its_runner_is_asked_to(long_flow, clock):
    """Its settled send is counted, no send is left unsettled, and it's no failure."""
    model = Model(WRITE, DONE, cost=COST)
    flow = long_flow(model)
    ending = threading.Event()
    acting = Acting(Answers(True))
    acting.begin(ending)
    kept = flow.record
    flow.record = RunnersRecord(kept, acting, lambda: flow.now)
    flow.start_the_process(model)
    flow.record = kept
    model.send = flow.gate.holds(model.send)
    flow.start_an_attempt()

    ending.set()
    flow.finish_the_attempt()
    with capture_logs() as logs:
        flow.runner.finish()

    assert len(model.sent) == 1
    assert (len(flow.of(ModelSendStarted)), len(flow.of(ModelSent))) == (1, 1)
    assert flow.place().cost == COST
    assert [log["log_level"] for log in logs] == ["info"]


def test_rule_21_a_limit_counts_from_the_arrivals_own_time_in_a_long_pass(shared, wired):
    """A pass that takes hours before a work arrives doesn't use up the work's limit there."""
    limit = shared.limits.of(Stage.MAKE)
    timed = shared.orchestrator
    while shared.visits()[-1:] != [(Stage.MAKE, 1)]:
        assert timed.step(shared.work, shared.now).kind is not StepKind.WAITING
        shared.now += limit / 2
    arrived = shared.of(Moved)[-1].at

    assert timed.past_limit(shared.work, arrived + limit) is None
    past = timed.past_limit(shared.work, arrived + limit * 2)
    assert past is not None and past.since == arrived
