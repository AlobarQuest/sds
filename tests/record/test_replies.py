"""A reply is checked on the path, wherever it comes from."""

from dataclasses import replace

import pytest

from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import ModelCall, ModuleCall, PersonCall, Reply
from sds.orchestrator.entries import ConflictError
from sds.orchestrator.stages import Stage
from sds.record.errors import CantBeKeptError, RefusedReplyError
from sds.record.samples import CLIENT, INSTANCE, MODEL, MODULE, WARDEN, called, replied

CALLS = {
    "client": (PersonCall(name="a", ask="?", of=ActorKind.PERSON_AT_THE_CLIENT), None, {CLIENT}),
    "warden": (PersonCall(name="a", ask="?", of=ActorKind.WARDEN), None, {WARDEN}),
    "model": (ModelCall(name="a", ask="?"), None, {MODEL}),
    "module": (ModuleCall(name="a", ask="?", module="m"), None, {MODULE}),
    "by hand": (ModuleCall(name="a", ask="?", module="m"), "m", {CLIENT, WARDEN}),
}


@pytest.mark.parametrize("by", [CLIENT, WARDEN, MODULE, MODEL], ids=lambda by: by.name)
@pytest.mark.parametrize("name", CALLS)
def test_only_who_was_called_can_reply(record, work, name, by):
    call, stands_in_for, may = CALLS[name]
    record.add(called(work, call, stands_in_for))
    entry = replied(work, "a", Reply(by, "yes"), stands_in_for)
    if by in may:
        record.add(entry)
        assert record.entries(work)[-1] == entry
        return
    with pytest.raises(RefusedReplyError, match=f"{work}: Replied at Make, round 1"):
        record.add(entry)
    assert len(record.entries(work)) == 1


BUILD = ModuleCall(
    name="a", ask="?", module="m", may_act_on=("app", "database"), may_delete=("app",)
)


@pytest.mark.parametrize(
    "wrong",
    [
        {"acted_on": ("a-secret",)},
        {"deleted": ("database",)},
        {"deleted": ("a-secret",)},
        {"cost": -1},
    ],
    ids=str,
)
def test_a_reply_its_call_does_not_allow_is_refused_and_not_repeated(record, work, wrong):
    record.add(called(work, BUILD))
    with pytest.raises(RefusedReplyError) as refused:
        record.add(replied(work, "a", replace(Reply(MODULE), **wrong)))
    assert "a-secret" not in str(refused.value)
    assert refused.value.__cause__ is None
    assert len(record.entries(work)) == 1


@pytest.mark.parametrize(
    "wrong",
    [
        {"data": b"a-secret"},
        {"data": None},
        {"acted_on": ["app"]},
        {"cost": True},
        {"cost": "a-secret"},
    ],
    ids=str,
)
def test_a_reply_that_cant_be_a_row_is_refused_and_not_repeated(record, work, wrong):
    """The secret screen reads the row, so it refuses these before the reply check."""
    record.add(called(work, BUILD))
    with pytest.raises(CantBeKeptError) as refused:
        record.add(replied(work, "a", replace(Reply(MODULE), **wrong)))
    assert "a-secret" not in str(refused.value)
    assert refused.value.__cause__ is None
    assert len(record.entries(work)) == 1


class LooksLikeAReply:
    by = MODULE
    data = "a-secret"


def test_something_that_is_not_a_reply_is_refused(record, work):
    record.add(called(work, BUILD))
    entry = replied(work, "a", Reply(MODULE))
    object.__setattr__(entry, "reply", LooksLikeAReply())
    with pytest.raises(CantBeKeptError) as refused:
        record.add(entry)
    assert "a-secret" not in str(refused.value)


@pytest.mark.parametrize(
    "other",
    [
        {"call_name": "a-secret"},
        {"round": 2},
        {"stage": Stage.VERIFY},
        {"work": "work that isn't here"},
    ],
    ids=str,
)
def test_a_reply_to_no_call_is_refused_and_not_repeated(record, work, other):
    record.add(called(work, BUILD))
    with pytest.raises(RefusedReplyError, match="no call") as refused:
        record.add(replace(replied(work, "a", Reply(MODULE, "a-secret")), **other))
    assert "a-secret" not in str(refused.value)
    assert len(record.entries(work)) == 1


def test_a_call_in_other_work_is_not_this_works(record, work):
    record.add(called(f"{work}-other", BUILD))
    with pytest.raises(RefusedReplyError):
        record.add(replied(work, "a", Reply(MODULE)))


@pytest.mark.parametrize(("stands_in_for", "stood_in_for"), [("m", None), (None, "m"), ("m", "n")])
def test_a_reply_says_what_its_call_says_it_stands_in_for(
    record, work, stands_in_for, stood_in_for
):
    call = BUILD if stands_in_for else PersonCall(name="a", ask="?", of=ActorKind.WARDEN)
    record.add(called(work, call, stands_in_for))
    with pytest.raises(RefusedReplyError):
        record.add(replied(work, "a", Reply(WARDEN), stood_in_for))
    assert len(record.entries(work)) == 1


def test_a_second_different_reply_is_a_conflict(record, work):
    record.add(called(work, BUILD))
    record.add(replied(work, "a", Reply(MODULE, "one")))
    with pytest.raises(ConflictError) as refused:
        record.add(replied(work, "a", Reply(MODULE, "a-secret")))
    assert "a-secret" not in str(refused.value)
    record.add(replied(work, "a", Reply(MODULE, "one")))
    assert len(record.entries(work)) == 2


def test_an_instance_cannot_reply():
    with pytest.raises(ValueError, match="can't be by"):
        replied("work", "a", Reply(INSTANCE))
