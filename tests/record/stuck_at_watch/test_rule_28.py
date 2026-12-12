"""Rule 28, for work stuck at Watch and report (D-154 addition 2, D-158): the record keeps the stuck
entry and the Warden's retry that names it, in memory and on PostgreSQL, and refuses a stuck entry
there that names no reply in its place, adding nothing."""

import pytest

from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Called, Replied, Retried, Stuck
from sds.orchestrator.stages import Stage
from sds.record.errors import RefusedStuckError
from sds.record.rows import entry_of, is_same_entry, row_of
from sds.record.samples import INSTANCE, MODULE, NOON, WARDEN, every_kind
from tests.orchestrator.conftest import InMemoryRecord

AT_WATCH = {"stage": Stage.WATCH_AND_REPORT, "round": 2, "at": NOON}


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def either(request):
    if request.param == "in memory":
        return InMemoryRecord()
    return request.getfixturevalue("record")


def _refusal(work, **changes):
    place = {"work": work} | AT_WATCH | changes
    call = ModuleCall(name="revert", ask="write the revert", module="module-1")
    return (
        Called(**place, by=INSTANCE, call=call),
        Replied(**place, by=MODULE, call_name="revert", reply=Reply(MODULE, "the refusal")),
    )


def _stuck(work):
    return Stuck(work=work, **AT_WATCH, by=INSTANCE, call_name="revert")


def _retried(work):
    return Retried(work=work, **AT_WATCH, by=WARDEN, call_name="revert")


def test_rule_28_the_record_keeps_the_stuck_entry_and_the_retry(either, work):
    entries = (*_refusal(work), _stuck(work), _retried(work))
    for entry in entries:
        either.add(entry)
    assert tuple(either.entries(work)) == entries


@pytest.mark.parametrize(
    "elsewhere",
    [{}, {"stage": Stage.RELEASE}, {"round": 1}],
    ids=["no reply", "a reply at Release", "a reply in another round"],
)
def test_rule_28_a_stuck_entry_naming_no_reply_in_its_place_is_refused(either, work, elsewhere):
    before = _refusal(work, **elsewhere) if elsewhere else ()
    for entry in before:
        either.add(entry)
    with pytest.raises(RefusedStuckError):
        either.add(_stuck(work))
    assert tuple(either.entries(work)) == before


@pytest.mark.parametrize("entry", [_stuck, _retried], ids=["stuck", "retried"])
def test_rule_28_each_comes_back_whole_from_its_row(work, entry):
    kept = entry(work)
    assert is_same_entry(entry_of(row_of(kept) | {"number": 1}), kept)


def test_rule_28_the_samples_every_record_keeps_hold_them(work):
    at_watch = [
        entry
        for entry in every_kind(work)
        if isinstance(entry, (Stuck, Retried))
        and entry.stage is Stage.WATCH_AND_REPORT
        and not (isinstance(entry, Retried) and entry.names_a_stop)
    ]
    assert [type(entry) for entry in at_watch] == [Stuck, Retried]
    stuck, retried = at_watch
    assert (stuck.round, stuck.name) == (retried.round, retried.name)
