"""Rule 23 for work held with nothing rolled back: no text SDS writes or sends about it names the
setting the release changed, let alone its value, or anything the health reply said. The hold, the
held step, the close's account, and the refusals of the lift and the retry are read here."""

from sds.intake.answers import STORED
from sds.modules.health import call as health
from sds.orchestrator.entries import Closed, Held
from tests.orchestrator.watch_and_report.nothing_rolled_back.conftest import (
    SETTING,
    held_as_is,
    lift,
)
from tests.orchestrator.watch_and_report.stuck.conftest import close, wardens_retry
from tests.watch_and_report.conftest import HOST

OUTSIDE = (SETTING, HOST, "/health", health.FAILED_READ)


def holds_none(text):
    assert all(each not in text for each in OUTSIDE)


def test_rule_23_the_hold_and_the_held_step_name_no_setting():
    watching = held_as_is()
    [hold] = watching.flow.of(Held)
    holds_none(repr(hold))
    holds_none(hold.said)
    holds_none(watching.flow.step().reason)


def test_rule_23_the_refusals_name_no_setting():
    watching = held_as_is()
    holds_none(lift(watching).reason)
    holds_none(wardens_retry(watching).reason)


def test_rule_23_the_close_names_no_setting():
    watching = held_as_is()
    assert close(watching) == STORED
    [closed] = watching.flow.of(Closed)
    holds_none(repr(closed))
