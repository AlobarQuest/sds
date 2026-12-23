"""Rule 21, for Change Manager's credential: a put-back that didn't work, and a check that can't be
made for too long, are each raised once while they're open, tried again at the next run, and closed
once the check passes."""

import threading
from functools import partial

import pytest

from sds.identity_and_secrets.landlord_replies import REFUSED_KEY, REFUSED_STATUS, Refusal
from sds.identity_and_secrets.put_back import PutBackAnswer
from sds.instance import wiring
from sds.instance.credential_lane import NOT_IN_TIME
from sds.instance.off_the_loop import Background
from sds.instance.runner_alerts import RunnerAlert
from sds.instance.runner_health import LaneState, RunnerState
from tests.identity_and_secrets.landlord.conftest import reply
from tests.instance.run.alerts.conftest import titled
from tests.instance.run.conftest import MADE_UP_CREDENTIAL, let_the_work_off_the_loop_finish

TITLE = RunnerAlert.CREDENTIAL_NOT_KNOWN_TO_WORK.title
REFUSED = reply(REFUSED_STATUS, {REFUSED_KEY: Refusal.NOT_ON_THE_LIST.value})
NO_ANSWER = reply(500, {})
LONGEST = 10


@pytest.mark.parametrize(
    ("trouble", "said"),
    [
        (REFUSED, PutBackAnswer.REFUSED),
        (NO_ANSWER, PutBackAnswer.COULDNT_PLACE),
        ("lost", PutBackAnswer.STILL_REFUSED),
        ("down", PutBackAnswer.UNSURE),
    ],
    ids=["refused", "couldn't check", "still refused", "unsure"],
)
def test_rule_21_a_put_back_that_didnt_work_is_raised_once_and_tried_at_each_run(
    joined, run, container, landlord, change_manager, hub, trouble, said
):
    def goes_wrong():
        if trouble == "lost":
            container.replaced()
        elif trouble == "down":
            change_manager.down = True

    landlord.after = goes_wrong
    once = run(joined())
    for tries in (1, 2, 3):
        change_manager.down = False
        if trouble in (REFUSED, NO_ANSWER):
            landlord.answer(trouble)
        elif trouble == "down":
            container.replaced()
        once()
        assert len(landlord.places) == tries
        [alert] = titled(hub, TITLE)
        assert said.value in alert["message"]

    landlord.after, change_manager.down = lambda: None, False
    once()
    container.replaced()
    landlord.after = goes_wrong
    if trouble in (REFUSED, NO_ANSWER):
        landlord.answer(trouble)
    once()
    assert len(titled(hub, TITLE)) == 2


def test_rule_21_a_check_that_couldnt_check_past_its_limit_is_raised_once(
    joined, run, container, change_manager, landlord, hub
):
    container.place(container.file.name, MADE_UP_CREDENTIAL)
    change_manager.down = True
    once = run(joined())
    for _ in range(4):
        once()
    assert titled(hub, TITLE) == []
    once()
    once()
    [alert] = titled(hub, TITLE)
    assert NOT_IN_TIME in alert["message"]
    assert landlord.places == []

    change_manager.down = False
    once()
    change_manager.down = True
    for _ in range(5):
        once()
    assert len(titled(hub, TITLE)) == 2


def test_rule_21_an_open_alert_isnt_closed_by_a_check_that_couldnt_check(
    joined, run, landlord, change_manager, hub
):
    once = run(joined())
    landlord.answer(REFUSED)
    once()
    change_manager.down = True
    once()
    change_manager.down = False
    landlord.answer(REFUSED)
    once()
    assert len(titled(hub, TITLE)) == 1


def test_rule_21_a_check_that_hangs_holds_up_no_pass_and_the_heartbeat_covers_it(
    joined, passes, change_manager, monkeypatch, beat
):
    monkeypatch.setattr(wiring, "Background", partial(Background, grace=0.05))
    entered, gate = threading.Event(), threading.Event()

    def hangs():
        entered.set()
        assert gate.wait(LONGEST)

    change_manager.asked = hangs
    wired = joined()
    [name] = [lane.name for lane in wired.reporters]
    try:
        passes(wired).run(2)
        assert entered.wait(LONGEST)
        assert wired.health.look().runner is RunnerState.IN_TIME
        assert wired.health.look().lanes == {**wired.health.look().lanes, name: LaneState.FIRST}
        assert beat(wired) is None
    finally:
        gate.set()
        let_the_work_off_the_loop_finish()
    assert wired.health.look().lanes[name] is LaneState.IN_TIME
