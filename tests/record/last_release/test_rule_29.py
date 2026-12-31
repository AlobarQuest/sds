"""Rule 29, the way back: the last release reads whatever this code adds to the record, so a new
kind of entry or a new field is read one release before it's written."""

import dataclasses
import re
from datetime import UTC, datetime

import pytest

from sds.checks.release_list import RELEASE_LIST, releases_from
from sds.checks.result import Answer
from sds.identity_and_secrets.inventory import ROTATED
from sds.intake.answers import Taken
from sds.intake.wardens_ask import ask_for_a_rotation, name_of
from sds.members_and_directives.onboarding_proposal import MORE_PARTS, PARTS, ToCreate
from sds.members_and_directives.people import Client
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.entries import WhyRotate
from sds.record.errors import UnreadableEntryError
from sds.record.last_release import (
    CODE,
    LIST,
    MEMBER,
    READ_AHEAD,
    LastRelease,
    check_the_last_release,
    entry_ahead,
    read,
    samples,
    the_last_release,
    the_list,
    written,
)
from sds.record.onboarding_entries import OnboardingProposed
from sds.record.samples import READINESS, onboarded, onboarding_proposed, take_overs_proposed
from tests.orchestrator.conftest import InMemoryRecord

FIRST_THAT_READS_THE_ASK = "cffa504edf86533eb3a00998e383ce7877af6cd4"
LAST = LastRelease("c3" * 20, "0002_member_entries", {"Held": frozenset({"commit"})})


def checked(writes, code, migration="0002_member_entries"):
    writes = {kind: frozenset(fields) for kind, fields in writes.items()}
    return check_the_last_release(LAST, writes, migration, code)


def test_rule_29_the_last_release_reads_whatever_this_code_writes():
    result = check_the_last_release(the_last_release())
    assert result.answer is Answer.PASSED, result


def test_rule_29_a_field_the_last_release_doesnt_read_is_failed(tmp_path):
    assert checked({"Held": {"commit"}}, tmp_path).answer is Answer.PASSED
    result = checked({"Held": {"commit", "commit.color"}}, tmp_path)
    assert result.answer is Answer.FAILED
    assert "Held.commit.color is written" in result.reason


@pytest.mark.parametrize("path", ["release.py", "record/work_deletion.py"])
@pytest.mark.parametrize("made", ["Lent(work='w')", "Lent.of(1)", "entries.Lent.of(1)"])
def test_rule_29_a_kind_the_last_release_doesnt_read_is_failed_once_the_code_makes_one(
    tmp_path, made, path
):
    """Reading it first is how it ships, so the record's two readers may make it, and no other file
    of the record."""
    writes = {"Held": {"commit"}, "Lent": {"to"}}
    (tmp_path / "record").mkdir()
    (tmp_path / "record" / "samples.py").write_text(made)
    (tmp_path / "record" / "bodies.py").write_text(made)
    (tmp_path / path).write_text("isinstance(1, Lent)")
    assert checked(writes, tmp_path).answer is Answer.PASSED
    (tmp_path / path).write_text(f"def add(record):\n    record.add({made})\n")
    result = checked(writes, tmp_path)
    assert result.answer is Answer.FAILED
    assert f"{path} writes Lent" in result.reason


@pytest.mark.parametrize(
    ("migration", "answer"),
    [
        ("0003_next", Answer.PASSED),
        ("0004_two", Answer.FAILED),
        ("0001_baseline", Answer.FAILED),
        ("no_number", Answer.COULDNT_CHECK),
    ],
)
def test_rule_29_a_release_adds_one_migration_at_most(tmp_path, migration, answer):
    assert checked({"Held": {"commit"}}, tmp_path, migration).answer is answer


def test_rule_29_a_field_read_ahead_goes_on_the_list_only_when_its_read():
    body = {"happened": "a backup ran", "kind": "k", "values": []}
    assert read([("Reported", body)])["Reported"] == written()["Reported"]
    with pytest.raises(UnreadableEntryError):
        read([("Reported", body | {"color": "red"})])


def already_written(ahead):
    """The kinds in `ahead` whose body holds no field this code doesn't write already."""
    writes = written()
    return [kind for kind, body in ahead if read([(kind, body)])[kind] == writes[kind]]


def test_rule_29_what_this_code_reads_ahead_is_read_and_isnt_written_yet():
    """One that's written comes off `READ_AHEAD`, which may hold nothing."""
    assert already_written([("Reported", {"happened": "x", "kind": "k", "values": []})]) == [
        "Reported"
    ]
    assert already_written(READ_AHEAD) == []


@pytest.mark.parametrize("part", MORE_PARTS)
def test_rule_29_the_last_release_reads_each_part_an_onboarding_proposed_writes(part):
    """Each is written, so a last release that didn't read it fails the check."""
    whole, _ = take_overs_proposed(MEMBER)
    proposed = OnboardingProposed.of(
        dataclasses.replace(onboarded(MEMBER), databases=whole.databases),
        READINESS,
        ToCreate(app=None, databases=()),
        onboarding_proposed(MEMBER).fingerprint,
        whole.take_over,
    )
    assert proposed.content().keys() == {*PARTS, *MORE_PARTS}
    last = the_last_release()
    unread = {field for field in last.reads["OnboardingProposed"] if field.split(".")[0] == part}
    fewer = last.reads["OnboardingProposed"] - unread
    result = check_the_last_release(
        dataclasses.replace(last, reads={**last.reads, "OnboardingProposed": fewer})
    )
    assert result.answer is Answer.FAILED
    for field in unread:
        assert f"OnboardingProposed.{field} is written" in result.reason


def filled_parts(value):
    """The place of each part of a dataclass, and of each inside it, and whether it's filled."""
    for field in dataclasses.fields(value):
        held = getattr(value, field.name)
        yield (type(value).__name__, field.name), held is not None and held != ()
        for each in held if isinstance(held, tuple) else (held,):
            if dataclasses.is_dataclass(each) and not isinstance(each, type):
                yield from filled_parts(each)


def test_rule_29_the_last_release_reads_a_rotation_the_warden_asked_for():
    """The list names fields, not a field's values, so it doesn't see that this reason, or the
    Warden as who gives it, is newer than the field. So the last release is held here to be the
    first that reads both, or a later one: the approved releases are in order."""
    client, record = Client("client-made-up", "a made-up login"), InMemoryRecord()
    at = datetime(2026, 12, 31, 9, tzinfo=UTC)
    ask = {"secret": ROTATED[0], "ask": name_of(at), "by": "a made-up Warden", "at": at}
    assert ask_for_a_rotation(record, client, whose=client.name, **ask).taken is Taken.STORED
    [wrote] = record.kept
    assert (wrote.why, wrote.by.kind) == (WhyRotate.THE_WARDEN_ASKED, ActorKind.WARDEN)

    root = CODE.parents[1]
    approved = [each.commit for each in releases_from((root / RELEASE_LIST).read_bytes())]
    assert the_last_release().commit in approved[approved.index(FIRST_THAT_READS_THE_ASK) :]


def test_rule_29_every_part_of_every_kind_is_filled_in_a_sample():
    """What's written is read off the samples, so a part none fills would go unchecked. A part
    that's read and not written yet is filled in `READ_AHEAD`, and in no sample."""
    filled = {}
    for entry in (*samples(), *(entry_ahead(kind, body) for kind, body in READ_AHEAD)):
        for place, is_filled in filled_parts(entry):
            filled[place] = filled.get(place, False) or is_filled
    assert [place for place, is_filled in filled.items() if not is_filled] == []


def test_rule_29_the_list_is_as_its_command_writes_it():
    last = the_last_release()
    assert re.fullmatch("[0-9a-f]{40}", last.commit)
    head, _, _ = LIST.read_text().partition("commit = ")
    assert the_list(last.commit).startswith(f'{head}commit = "{last.commit}"\nmigration = "')
