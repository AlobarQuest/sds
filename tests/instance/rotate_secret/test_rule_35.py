"""Rule 35: the Warden's stop outranks everything, so an ask starts nothing while it isn't clear,
and a rotation it holds is said to be stopped. One that had ended is said to stand as it does."""

from contextlib import contextmanager

import pytest

from sds.identity_and_secrets.rotation_record import Stands
from sds.instance.rotate_secret import SHOWN
from sds.orchestrator.stop import Switch

NOT_CLEAR = pytest.mark.parametrize("switch", [Switch.STOPPED, Switch.UNREADABLE])


@NOT_CLEAR
def test_rule_35_an_ask_under_the_stop_starts_nothing_and_says_so(parts, ask, switch):
    parts.stop.switch = switch

    done = ask()

    assert (done.code, parts.record.kept) == (SHOWN, [])
    assert (done.shown.stands, done.shown.work) == (Stands.STOPPED, "")
    assert "the Warden" in done.shown.why


@NOT_CLEAR
def test_rule_35_a_rotation_the_stop_holds_is_said_to_be_stopped(flow, parts, ask, show, switch):
    flow.work = ask().shown.work
    parts.stop.switch = switch
    assert show(flow.work).shown.stands is Stands.STOPPED

    parts.stop.switch = Switch.CLEAR
    flow.run()
    parts.stop.switch = switch
    assert show(flow.work).shown.stands is Stands.ROTATED


def test_rule_35_a_stop_set_while_the_ask_waits_for_its_turn_starts_nothing(parts, ask):
    @contextmanager
    def turn():
        parts.stop.switch = Switch.STOPPED
        yield

    parts.rotation_turn = turn

    assert ask().shown.stands is Stands.STOPPED
    assert parts.record.kept == []
