"""Rule 23: a secret never appears in the record. Every record refuses an entry that holds one.

Each secret's shape comes from `sds.record.secret_samples`, joined from pieces when the tests run.
No failure message here shows one.
"""

from dataclasses import fields, is_dataclass, replace
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest

from sds.checks.result import Answer as CheckAnswer
from sds.checks.secret_shapes import kinds_in, redacted
from sds.identity_and_secrets.values import Fingerprint
from sds.members_and_directives.readiness import AddedBy, ReadyFor
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.calls import ModelCall, ModuleCall, PersonCall
from sds.orchestrator.entries import (
    Answer,
    CaseForTheWarden,
    Held,
    Moved,
    Outcome,
    StageLine,
    Stopped,
    WhyLeft,
    WhyRotate,
)
from sds.orchestrator.stages import Stage
from sds.propose.refusals import Refusal
from sds.propose.what_it_may_touch import ItemKind
from sds.record.bodies import KINDS, MEMBER_KINDS
from sds.record.errors import CantBeKeptError, SecretInEntryError
from sds.record.member_entries import Reported
from sds.record.member_parts import (
    ONBOARDING,
    Change,
    HouseRuleSwitched,
    HowOnboarded,
    VersionLimitChanged,
    VersionLimitSet,
)
from sds.record.onboarding_entries import OnboardingProposed
from sds.record.rows import MEMBER_ROWS, row_of
from sds.record.samples import (
    INSTANCE,
    NOON,
    about_member,
    every_kind,
    onboarding_correction,
    reported_about,
)
from sds.record.secret_samples import SECRET_SAMPLES
from sds.record.secret_screen import texts_in
from tests.orchestrator.conftest import InMemoryRecord
from tests.record.conftest import InMemoryMemberRecord

# What a row holds that no entry's text gives: names of kinds, and the values of enumerations.
FIXED = (
    {ONBOARDING}
    | {kind.__name__ for kind in (*KINDS, *MEMBER_KINDS, PersonCall, ModelCall, ModuleCall)}
    | {
        member.value
        for enumeration in (
            Stage,
            Outcome,
            ActorKind,
            ItemKind,
            CaseForTheWarden,
            Answer,
            WhyLeft,
            HowOnboarded,
            ReadyFor,
            AddedBy,
            CheckAnswer,
            WhyRotate,
            Refusal,
        )
        for member in enumeration
    }
)
SHAPES = range(len(SECRET_SAMPLES))


def shape_id(number):
    return f"{SECRET_SAMPLES[number][0]}, {number}"


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def either(request):
    if request.param == "in memory":
        return InMemoryRecord()
    return request.getfixturevalue("record")


def texts_of(value):
    """Every string an entry holds, at any depth: its own, its actor's, its call's, its reply's.

    A fingerprint's hex isn't one: it's checked as hex when it's made, so it can't hold a shape.
    """
    if type(value) is str:
        yield value
    elif isinstance(value, Fingerprint):
        return
    elif is_dataclass(value):
        for field in fields(value):
            yield from texts_of(getattr(value, field.name))
    elif isinstance(value, tuple):
        for part in value:
            yield from texts_of(part)


def hexes_of(value):
    """The hex of each fingerprint an entry holds, at its top level."""
    if is_dataclass(value):
        for field in fields(value):
            if isinstance(part := getattr(value, field.name), Fingerprint):
                yield part.sha256


def times_of(entry):
    """Each time an entry holds, as a body writes it. A time can't hold a shape."""
    held = (getattr(entry, field.name) for field in fields(entry))
    return {part.isoformat() for part in held if isinstance(part, datetime)}


def keys_of(value):
    if isinstance(value, dict):
        for key, part in value.items():
            yield key
            yield from keys_of(part)
    elif isinstance(value, list | tuple):
        for part in value:
            yield from keys_of(part)


def holding(value, old, new) -> Any:
    """The value with every string that's `old` made `new`, wherever it is."""
    if type(value) is str:
        return new if value == old else value
    if is_dataclass(value) and not isinstance(value, type):
        changed = {
            field.name: holding(getattr(value, field.name), old, new) for field in fields(value)
        }
        return replace(value, **changed)
    if isinstance(value, tuple):
        parts = [holding(part, old, new) for part in value]
        return type(value)(*parts) if hasattr(value, "_fields") else tuple(parts)
    return value


def refusal_of(record, entry):
    """The refusal's message, or None when the entry was taken."""
    __tracebackhide__ = True  # pytest shows a frame's arguments, and the entry holds a secret
    try:
        record.add(entry)
    except SecretInEntryError as error:
        return str(error)
    except Exception as error:
        # Its traceback would show the entry's frames, and their arguments hold the secret.
        raise AssertionError(f"it raised {type(error).__name__}, not a refusal") from None
    return None


def test_rule_23_every_string_a_row_holds_is_one_these_tests_put_a_secret_in():
    for entry in every_kind("work"):
        row = row_of(entry)
        # An entry's name is one of its fields, or always empty for its kind. A row's keys are
        # named by the record's code.
        checked = {*hexes_of(entry), *times_of(entry)}
        given = {*texts_of(entry), *checked, entry.name, row["zone"], *keys_of(row)}
        free = set(texts_in(row)) - given - FIXED
        assert free == set(), type(entry).__name__


@pytest.mark.parametrize("shape", SHAPES, ids=shape_id)
def test_rule_23_a_secret_in_any_string_of_any_entry_is_refused(either, work, shape):
    kind, value = SECRET_SAMPLES[shape]
    for entry in every_kind(work):
        for text in dict.fromkeys(texts_of(entry)):
            if _checked_when_made(entry, text):
                with pytest.raises(ValueError):
                    holding(entry, text, f"{text} {value}")
                continue
            held = holding(entry, text, f"{text} {value}")
            where = f"{type(entry).__name__}, after {text!r}"
            refused = refusal_of(either, held)
            assert refused is not None, f"{where}: it isn't refused"
            repeats = value in refused
            assert not repeats, f"{where}: its refusal repeats the secret"
            assert kind in refused, f"{where}: its refusal doesn't name the shape"
            kept = any(either.entries(name) for name in (work, held.work))
            assert not kept, f"{where}: something was added"


def _checked_when_made(entry, text):
    """Whether the entry itself refuses any other text in place of `text`: a hold's revert commit
    is 40 lowercase hex (D-154). A retry's name at Watch and report isn't: one that isn't a stop's
    name names a stuck entry there (D-158), so the record's screen refuses the secret."""
    return isinstance(entry, Held) and text == entry.commit


def _checked_when_made_about_member(entry, text):
    """Whether the entry itself refuses any other text in place of `text`: a member's part is
    checked as it's made, all but its member's names, its actor's, what an onboarding proposed says
    is missing, unread, or the branch of the app it creates, a version limit's dependency, which is
    any name, and why a house rule is switched."""
    if type(entry) is Reported:
        return False
    free = (entry.member.client, entry.member.name, entry.by.name)
    if type(entry) is OnboardingProposed:
        free += tuple(texts_of((*entry.missing, *entry.readiness, *(entry.unread or ()))))
        app = None if entry.creates is None else entry.creates.app
        free += () if app is None else (app.branch,)
    if isinstance(entry, VersionLimitSet | VersionLimitChanged):
        free += (entry.dependency,)
    if type(entry) is HouseRuleSwitched:
        free += (entry.reason,)
    return text not in free


def test_rule_23_an_entry_with_no_secret_is_added(either, work):
    entries = every_kind(work)
    for entry in entries:
        either.add(entry)
    assert either.entries(work) == entries


@pytest.mark.parametrize("shape", SHAPES, ids=shape_id)
def test_rule_23_the_refusal_names_the_entry_and_never_its_work(either, work, shape):
    """What follows a shape's match, such as a private key's text, isn't repeated either."""
    kind, value = SECRET_SAMPLES[shape]
    held = f"{work} {value} and-what-follows-it"
    entry = Stopped(work=held, stage=Stage.MAKE, round=3, by=INSTANCE, at=NOON, reason="x")
    refused = refusal_of(either, entry)
    assert refused is not None
    repeats = work in refused or "what-follows" in refused
    assert not repeats
    assert refused == f"Stopped at {Stage.MAKE.value}, round 3 holds a secret's shape: {kind}"


@pytest.mark.parametrize("shape", SHAPES, ids=shape_id)
def test_rule_23_an_entry_that_cant_be_a_row_doesnt_repeat_its_secret(either, work, shape):
    _, value = SECRET_SAMPLES[shape]
    line = StageLine(
        work=f"{work} {value} and-what-follows-it",
        stage=Stage.MAKE,
        round=1,
        by=INSTANCE,
        at=NOON,
        outcome=Outcome.DONE,
        line="done",
    )
    object.__setattr__(line, "names", (1,))
    with pytest.raises(CantBeKeptError) as refused:
        either.add(line)
    repeats = work in str(refused.value) or "what-follows" in str(refused.value)
    assert not repeats
    assert refused.value.__cause__ is None


def test_rule_23_a_secret_at_a_taken_key_is_refused_as_a_secret(either, work):
    _, value = SECRET_SAMPLES[0]
    stopped = Stopped(work=work, stage=Stage.MAKE, round=1, by=INSTANCE, at=NOON, reason="x")
    either.add(stopped)
    refused = refusal_of(either, replace(stopped, reason=f"x {value}"))
    assert refused is not None
    unchanged = either.entries(work) == (stopped,)
    assert unchanged


AT = datetime(2026, 1, 1, tzinfo=UTC)


def test_rule_23_a_repeat_of_a_kept_secret_is_refused_in_memory(work):
    """A screen after the repeat check would take this as a repeat and return."""
    _, value = SECRET_SAMPLES[0]
    record = InMemoryRecord()
    entry = Moved(work=f"{work} {value}", stage=Stage.INTAKE, round=1, by=INSTANCE, at=AT)
    record.kept.append(entry)
    refused = refusal_of(record, entry)
    assert refused is not None


def test_rule_23_a_repeat_of_a_kept_secret_is_refused_on_postgresql(database, record, work, insert):
    _, value = SECRET_SAMPLES[0]
    held = f"{work} {value}"
    with database.engine("owner").begin() as connection:
        insert(connection, held)
    entry = Moved(work=held, stage=Stage.INTAKE, round=1, by=INSTANCE, at=AT)
    refused = refusal_of(record, entry)
    assert refused is not None
    assert len(record.entries(held)) == 1


@pytest.fixture(params=["in memory", "on PostgreSQL"])
def either_about_members(request):
    if request.param == "in memory":
        return InMemoryMemberRecord()
    return request.getfixturevalue("member_record")


def test_rule_23_every_string_a_member_row_holds_is_one_these_tests_put_a_secret_in(member):
    for entry in about_member(member):
        row = MEMBER_ROWS.row_of(entry)
        given = {*texts_of(entry), *hexes_of(entry), row["zone"], *keys_of(row)}
        if isinstance(entry, OnboardingProposed | Change):
            given.add(entry.name)
        free = set(texts_in(row)) - given - FIXED
        assert free == set(), entry.name


@pytest.mark.parametrize("shape", SHAPES, ids=shape_id)
def test_rule_23_a_secret_in_any_string_of_an_entry_about_a_member_is_refused(
    either_about_members, member, shape
):
    kind, value = SECRET_SAMPLES[shape]
    for entry in (*about_member(member), onboarding_correction(member)):
        for text in dict.fromkeys(texts_of(entry)):
            if _checked_when_made_about_member(entry, text):
                with pytest.raises(ValueError):
                    holding(entry, text, f"{text} {value}")
                continue
            held = holding(entry, text, f"{text} {value}")
            where = f"{entry.name}, after {text!r}"
            refused = refusal_of(either_about_members, held)
            assert refused is not None, f"{where}: it isn't refused"
            repeats = value in refused
            assert not repeats, f"{where}: its refusal repeats the secret"
            assert refused == f"{type(entry).__name__} holds a secret's shape: {kind}", where
            kept = any(either_about_members.entries(name) for name in (member, held.member))
            assert not kept, f"{where}: something was added"


def test_rule_23_an_entry_about_a_member_with_no_secret_is_added(either_about_members, member):
    entries = about_member(member)
    for entry in entries:
        either_about_members.add(entry)
    assert either_about_members.entries(member) == entries


@pytest.mark.parametrize("shape", SHAPES, ids=shape_id)
def test_rule_23_an_entry_about_a_member_that_cant_be_a_row_doesnt_repeat_its_secret(
    either_about_members, member, shape
):
    _, value = SECRET_SAMPLES[shape]
    held = replace(member, client=f"{member.client} {value} and-what-follows-it")
    at = datetime(1, 1, 1, tzinfo=timezone(timedelta(hours=1)))
    entry = replace(reported_about(held)[0], at=at)
    with pytest.raises(CantBeKeptError) as refused:
        either_about_members.add(entry)
    repeats = member.client in str(refused.value) or "what-follows" in str(refused.value)
    assert not repeats
    assert str(refused.value) == "Reported can't be kept"
    assert refused.value.__cause__ is None


def test_rule_23_a_repeat_of_a_kept_secret_about_a_member_is_refused_on_postgresql(
    database, member_record, member, insert_member
):
    _, value = SECRET_SAMPLES[0]
    held = replace(member, name=f"member {value}")
    with database.engine("owner").begin() as connection:
        insert_member(connection, held)
    (kept,) = member_record.entries(held)
    refused = refusal_of(member_record, kept)
    assert refused is not None
    assert len(database.member_rows(held)) == 1


LANDLORD_KIND = "SDS landlord credential"


def landlord_credential(body="A" * 43):
    """A value of the landlord credential's shape, built when the tests run."""
    return "sds" + "l_" + body


def test_rule_23_an_entry_holding_a_landlord_credential_is_refused_naming_its_kind(either, work):
    value = landlord_credential()
    entry = Stopped(
        work=work, stage=Stage.MAKE, round=1, by=INSTANCE, at=NOON, reason=f"it said {value}"
    )
    refused = refusal_of(either, entry)
    assert refused is not None
    assert LANDLORD_KIND in refused
    assert value not in refused
    assert len(either.entries(work)) == 0


def test_rule_23_redacted_replaces_a_landlord_credential_with_its_kind():
    value = landlord_credential("b2" * 21 + "w")
    said = redacted(f"Bearer {value}, and more")
    assert said == f"Bearer <{LANDLORD_KIND}>, and more"
    assert value not in said


@pytest.mark.parametrize(
    "text",
    [
        "sds" + "x_" + "A" * 43,
        "sds" + "L_" + "A" * 43,
        landlord_credential("A" * 42),
        landlord_credential("A" * 44),
        landlord_credential("A" * 42) + "=",
        "a" + landlord_credential(),
        "-" + landlord_credential(),
        landlord_credential() + "_",
    ],
    ids=[
        "another prefix",
        "a prefix in capitals",
        "42 characters",
        "44 characters",
        "padded",
        "after a letter",
        "after a dash",
        "before an underscore",
    ],
)
def test_rule_23_text_that_only_looks_close_isnt_a_landlord_credential(text):
    assert LANDLORD_KIND not in kinds_in(text)
    assert LANDLORD_KIND not in kinds_in(f"say {text} again")


@pytest.mark.parametrize("around", ["{}", " {} ", '"{}"', "token={}", "MYKEY_{}", "MYKEY{}"])
def test_rule_23_a_landlord_credential_anywhere_in_text_is_found(around):
    assert LANDLORD_KIND in kinds_in(around.format(landlord_credential()))
