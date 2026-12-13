"""Rule 28, for work stuck or waiting at Make (D-165): the record keeps the stuck entry, the
Warden's retry that names it, and a retry that names a reply, in memory and on PostgreSQL, and
refuses a stuck entry there that names no reply in its place, adding nothing."""

import pytest

from sds.orchestrator.calls import ModuleCall, Reply
from sds.orchestrator.entries import Called, Replied, Retried, Stuck
from sds.orchestrator.stages import Stage
from sds.record.errors import RefusedStuckError
from sds.record.rows import entry_of, is_same_entry, row_of
from sds.record.samples import INSTANCE, MODULE, NOON, WARDEN, every_kind
from tests.orchestrator.conftest import InMemoryRecord

AT_MAKE = {"stage": Stage.MAKE, "round": 2, "at": NOON}


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def either(request):
    if request.param == "in memory":
        return InMemoryRecord()
    return request.getfixturevalue("record")


def _reply(work, name="install", **changes):
    place = {"work": work} | AT_MAKE | changes
    call = ModuleCall(name=name, ask="install the dependencies", module="module-1")
    return (
        Called(**place, by=INSTANCE, call=call),
        Replied(**place, by=MODULE, call_name=name, reply=Reply(MODULE, "the refusal")),
    )


def _stuck(work):
    return Stuck(work=work, **AT_MAKE, by=INSTANCE, call_name="install")


def _retried(work, name="install"):
    return Retried(work=work, **AT_MAKE, by=WARDEN, call_name=name)


def test_rule_28_the_record_keeps_the_stuck_entry_and_both_retries(either, work):
    entries = (
        *_reply(work),
        _stuck(work),
        _retried(work),
        *_reply(work, "launch"),
        _retried(work, "launch"),
    )
    for entry in entries:
        either.add(entry)
    assert tuple(either.entries(work)) == entries


@pytest.mark.parametrize(
    "elsewhere",
    [{}, {"stage": Stage.RELEASE}, {"round": 1}],
    ids=["no reply", "a reply at Release", "a reply in another round"],
)
def test_rule_28_a_stuck_entry_at_make_naming_no_reply_in_its_place_is_refused(
    either, work, elsewhere
):
    before = _reply(work, **elsewhere) if elsewhere else ()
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
    samples = every_kind(work)
    at_make = [
        entry
        for entry in samples
        if isinstance(entry, (Stuck, Retried)) and entry.stage is Stage.MAKE
    ]
    assert [type(entry) for entry in at_make] == [Stuck, Retried, Retried]
    stuck, of_stuck, of_reply = at_make
    assert (stuck.round, stuck.name) == (of_stuck.round, of_stuck.name)
    assert any(
        isinstance(entry, Replied)
        and (entry.stage, entry.round, entry.name) == (Stage.MAKE, of_reply.round, of_reply.name)
        for entry in samples
    )
    assert not any(
        isinstance(entry, Stuck) and (entry.round, entry.name) == (of_reply.round, of_reply.name)
        for entry in samples
        if entry.stage is Stage.MAKE
    )
