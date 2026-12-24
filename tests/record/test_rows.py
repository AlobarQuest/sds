"""Each kind of entry comes back whole, and what can't be read back raises by name."""

from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta, timezone, tzinfo
from zoneinfo import ZoneInfo

import pytest

import sds.orchestrator.entries
import sds.orchestrator.exposures
import sds.record.record_backups
import sds.record.works_deleted
from sds.orchestrator.calls import Call, Reply
from sds.orchestrator.entries import (
    Accepted,
    Called,
    Entry,
    Moved,
    Replied,
    StageLine,
    Stopped,
)
from sds.record.bodies import KINDS
from sds.record.errors import (
    CantBeKeptError,
    NotAddedError,
    UnknownKindError,
    UnreadableEntryError,
)
from sds.record.rows import is_same_entry
from sds.record.samples import NOON, every_kind

NUMBERS = range(len(every_kind("any")))


def first(kind, work):
    return next(entry for entry in every_kind(work) if type(entry) is kind)


def test_every_kind_the_orchestrator_has_is_known_and_is_in_the_samples():
    has = {
        value
        for module in (
            sds.orchestrator.entries,
            sds.orchestrator.exposures,
            sds.record.record_backups,
            sds.record.works_deleted,
        )
        for value in vars(module).values()
        if isinstance(value, type) and issubclass(value, Entry) and value is not Entry
    }
    assert set(KINDS) == has == {type(entry) for entry in every_kind("any")}


@pytest.mark.parametrize("number", NUMBERS)
def test_an_entry_comes_back_as_it_was_added(record, work, number):
    entries = every_kind(work)[: number + 1]
    for entry in entries:
        record.add(entry)
    added, kept = entries[number], record.entries(work)[number]
    assert type(kept) is type(added)
    assert kept == added
    assert kept.at == added.at
    assert kept.at.utcoffset() == added.at.utcoffset()
    assert kept.at.tzinfo == added.at.tzinfo
    assert repr(kept) == repr(added)


def test_a_passed_key_comes_back_as_a_key(record, work):
    for entry in every_kind(work):
        record.add(entry)
    keys = [key for e in record.entries(work) if type(e) is Called for key in e.call.passes]
    assert len(keys) == 2
    for key in keys:
        assert type(key).__name__ == "EntryKey"
        assert key.stage is sds.orchestrator.entries.Stage.MAKE


ZONES = [
    UTC,
    ZoneInfo("UTC"),
    timezone(timedelta(0), "a name that says nothing more"),
    timezone(timedelta(hours=-11, minutes=-30)),
    timezone(timedelta(hours=14)),
    timezone(timedelta(hours=-3, microseconds=-1)),
    ZoneInfo("Australia/Lord_Howe"),
    ZoneInfo("America/New_York"),
]


@pytest.mark.parametrize("zone", ZONES, ids=str)
@pytest.mark.parametrize(
    "moment", [NOON, datetime(1, 1, 3, tzinfo=UTC), datetime(9999, 12, 29, tzinfo=UTC)]
)
def test_a_time_comes_back_with_its_zone(record, work, zone, moment):
    entry = replace(first(Moved, work), at=moment.astimezone(zone))
    record.add(entry)
    (kept,) = record.entries(work)
    assert (kept.at, kept.at.utcoffset()) == (entry.at, entry.at.utcoffset())
    assert kept.at.tzinfo == entry.at.tzinfo
    assert kept.at.replace(tzinfo=None) == entry.at.replace(tzinfo=None)


@pytest.mark.parametrize("fold", [0, 1])
def test_a_time_the_clock_shows_twice_comes_back_as_the_one_it_was(record, work, fold):
    at = datetime(2026, 11, 1, 1, 30, fold=fold, tzinfo=ZoneInfo("America/New_York"))
    record.add(replace(first(Moved, work), at=at))
    (kept,) = record.entries(work)
    assert kept.at.utcoffset() == at.utcoffset()


class OwnZone(tzinfo):
    def utcoffset(self, dt):
        return timedelta(hours=1)


@pytest.mark.parametrize(
    "at",
    [
        datetime(2026, 1, 1, tzinfo=OwnZone()),
        datetime(2026, 1, 1, tzinfo=timezone(timedelta(microseconds=-1))),
        datetime(2026, 3, 8, 2, 30, tzinfo=ZoneInfo("America/New_York")),
        datetime(1, 1, 1, tzinfo=timezone(timedelta(hours=1))),
        datetime(9999, 12, 31, 23, tzinfo=timezone(timedelta(hours=-5))),
    ],
)
def test_a_time_that_would_not_come_back_is_refused(record, work, at):
    with pytest.raises(CantBeKeptError, match=f"{work}: Moved at Intake, round 1"):
        record.add(replace(first(Moved, work), at=at))
    assert record.entries(work) == ()


@dataclass(frozen=True, kw_only=True)
class Another(Moved):
    pass


@dataclass(frozen=True, kw_only=True)
class MoreThanMoved(Moved):
    more: str = "more"


@dataclass(frozen=True, kw_only=True)
class OwnCall(Call):
    secret: str = "a-secret"


@pytest.mark.parametrize("kind", [Another, MoreThanMoved, Entry])
def test_an_entry_of_an_unknown_kind_is_refused(record, work, kind):
    moved = first(Moved, work)
    values = dict(work=work, stage=moved.stage, round=1, by=moved.by, at=moved.at)
    entry = kind(**values) if kind is not Entry else object()
    with pytest.raises(UnknownKindError):
        record.add(entry)
    assert record.entries(work) == ()


@pytest.mark.parametrize("call", [Call(name="a", ask="?"), OwnCall(name="a", ask="?"), "a-secret"])
def test_a_call_of_an_unknown_kind_is_refused(record, work, call):
    entry = replace(first(Called, work), call=Call(name="a", ask="?"))
    object.__setattr__(entry, "call", call)
    with pytest.raises((CantBeKeptError, AttributeError)) as refused:
        record.add(entry)
    assert "a-secret" not in str(refused.value)
    assert record.entries(work) == ()


WRONG = [
    (StageLine, {"names": ["a-secret"]}),
    (StageLine, {"names": (b"a-secret",)}),
    (StageLine, {"facts": (("a-secret",),)}),
    (StageLine, {"facts": (("a-secret", 1),)}),
    (StageLine, {"facts": ("ab",)}),
    (Stopped, {"reason": b"a-secret"}),
    (Stopped, {"reason": {"a-secret": float("nan")}}),
    (Stopped, {"reason": None}),
    (Called, {"stands_in_for": ("a-secret",)}),
]


@pytest.mark.parametrize(("kind", "wrong"), WRONG)
def test_an_entry_that_would_not_come_back_equal_is_refused(record, work, kind, wrong):
    entry = replace(first(kind, work), **wrong)
    with pytest.raises(CantBeKeptError, match=f"{work}: {kind.__name__} at") as refused:
        record.add(entry)
    assert "a-secret" not in str(refused.value)
    assert record.entries(work) == ()


@pytest.mark.parametrize("text", ["a\x00b", "a\ud800b"])
def test_a_name_the_database_cannot_hold_is_refused_by_name(record, work, text):
    moved = first(Moved, work)
    with pytest.raises(NotAddedError, match="Moved at Intake, round 1"):
        record.add(replace(moved, work=f"{work}{text}"))
    with pytest.raises(NotAddedError, match="Moved at Intake, round 1"):
        record.add(replace(moved, by=replace(moved.by, name=text)))


def test_a_round_the_database_cannot_hold_is_refused_by_name(record, work):
    with pytest.raises(NotAddedError, match="Moved at Intake"):
        record.add(replace(first(Moved, work), round=2**63))
    record.add(replace(first(Moved, work), round=2**63 - 1))


UNREADABLE = [
    {"kind": "Another"},
    {"kind": "moved"},
    {"kind": "Entry"},
    {"stage": "Nowhere"},
    {"round": 0},
    {"name": "more"},
    {"zone": ""},
    {"zone": "Nowhere/Nothing"},
    {"zone": "America"},
    {"zone": "+25:00"},
    {"zone": "+0000"},
    {"body": "[]"},
    {"body": "null"},
    {"body": '{"more": "a-secret"}'},
    {"by_kind": "a model"},
    {"kind": "Stopped"},
    {"kind": "Stopped", "body": '{"reason": 5}'},
    {"kind": "Stopped", "body": '{"reason": null}'},
    {"kind": "Stopped", "body": '{"reason": "a", "more": "a-secret"}'},
    {"kind": "StageLine", "body": '{"outcome": "a-secret", "line": "a", "names": [], "facts": []}'},
    {"kind": "StageLine", "body": '{"outcome": "done", "line": "a", "names": [1], "facts": []}'},
    {
        "kind": "StageLine",
        "body": '{"outcome": "done", "line": "a", "names": [], "facts": [["a"]]}',
    },
    {"kind": "StageLine", "body": '{"outcome": "done", "line": "a", "names": {}, "facts": []}'},
    {"kind": "Called", "body": '{"call": {"kind": "Call"}, "stands_in_for": null}'},
    {
        "kind": "Called",
        "name": "a",
        "body": '{"call": {"kind": "ModelCall", "ask": "?", "passes": [{}]}, '
        '"stands_in_for": null}',
    },
    {
        "kind": "Called",
        "name": "a",
        "body": '{"call": {"kind": "OwnCall", "ask": "?", "passes": []}, "stands_in_for": null}',
    },
]


@pytest.mark.parametrize("wrong", UNREADABLE, ids=str)
def test_a_row_that_cannot_be_read_whole_raises_and_is_not_left_out(
    database, record, insert, work, wrong
):
    with database.engine("running").begin() as connection:
        insert(connection, work, **wrong)
    with pytest.raises(UnreadableEntryError, match=f"{work}: entry 1") as refused:
        record.entries(work)
    assert "a-secret" not in str(refused.value)
    assert refused.value.__cause__ is None
    with pytest.raises(UnreadableEntryError):
        record.add(first(Accepted, work))
    assert len(database.rows(work)) == 1


def test_work_that_is_not_here_has_no_entries(record, work):
    assert record.entries(work) == ()


def test_an_entry_is_not_the_same_when_only_its_time_is_not():
    moved = first(Moved, "a")
    assert is_same_entry(moved, replace(moved))
    assert not is_same_entry(moved, replace(moved, at=moved.at + timedelta(microseconds=1)))
    assert not is_same_entry(
        moved, replace(moved, at=moved.at.astimezone(timezone(timedelta(hours=1))))
    )
    assert not is_same_entry(moved, replace(moved, at=moved.at.astimezone(ZoneInfo("UTC"))))


def test_a_reply_holds_any_text(record, work):
    """What a model says isn't SDS's to choose, so it's kept whatever it is."""
    entries = every_kind(work)
    for entry in entries:
        record.add(entry)
    (kept,) = [e for e in record.entries(work) if type(e) is Replied and e.name == "write"]
    assert kept.reply == Reply(kept.by, "words \x00 \ud800 {}", cost=2**70)
