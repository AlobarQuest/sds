"""The client's cancel after the Warden's lift, while the work still stands at Watch and report and
before the conveyor moves it to Make (HQ decision D-156): it's refused by name as the hold lifted,
and the record adds nothing, in memory and on PostgreSQL. Held work not yet lifted is still
cancelled.

The record's PostgreSQL setup is `tests/record/conftest.py`'s, taken as it is.
"""

import secrets
from dataclasses import replace

from sds.intake.answers import STORED, Refusal
from sds.orchestrator.cancelling import CantCancel
from sds.orchestrator.entries import Cancelled
from tests.record.conftest import database, server

__all__ = ["database", "server"]

HOLD_LIFTED = f"{Refusal.CANT_CANCEL.value}: {CantCancel.HOLD_LIFTED.value}"


def test_a_cancel_after_the_lift_before_the_move_is_refused_as_the_hold_lifted(
    held, flow, lift, cancel
):
    assert lift() == STORED
    kept = list(flow.record.kept)
    assert cancel().reason == HOLD_LIFTED
    assert flow.record.kept == kept


def test_on_postgresql_a_cancel_after_the_lift_is_refused_and_the_record_adds_nothing(
    held, flow, lift, cancel, database
):
    """The work is held and lifted in memory, and its entries are copied to PostgreSQL in their
    order, under a name of the test's own, since the database is shared."""
    assert lift() == STORED
    flow.work = f"work-{secrets.token_hex(6)}"
    record = database.record()
    for entry in flow.record.kept:
        record.add(replace(entry, work=flow.work))
    kept = record.entries(flow.work)
    assert cancel(record=record).reason == HOLD_LIFTED
    assert record.entries(flow.work) == kept


def test_held_work_not_yet_lifted_is_still_cancelled(held, flow, cancel):
    assert cancel() == STORED
    assert len(flow.of(Cancelled)) == 1
