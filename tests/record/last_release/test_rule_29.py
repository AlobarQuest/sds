"""Rule 29, the way back: the last release reads whatever this code adds to the record, so a new
kind of entry or a new field is read one release before it's written."""

import dataclasses
import re

import pytest

from sds.checks.result import Answer
from sds.members_and_directives.onboarding_proposal import PARTS
from sds.record.errors import UnreadableEntryError
from sds.record.last_release import (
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
from sds.record.samples import READINESS, onboarded, onboarding_with_what_isnt_written_yet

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


@pytest.mark.parametrize("made", ["Lent(work='w')", "Lent.of(1)", "entries.Lent.of(1)"])
def test_rule_29_a_kind_the_last_release_doesnt_read_is_failed_once_the_code_makes_one(
    tmp_path, made
):
    """Reading it first is how it ships, so the record's own files may name it."""
    writes = {"Held": {"commit"}, "Lent": {"to"}}
    (tmp_path / "record").mkdir()
    (tmp_path / "record" / "samples.py").write_text(made)
    (tmp_path / "release.py").write_text("isinstance(1, Lent)")
    assert checked(writes, tmp_path).answer is Answer.PASSED
    (tmp_path / "release.py").write_text(f"def add(record):\n    record.add({made})\n")
    result = checked(writes, tmp_path)
    assert result.answer is Answer.FAILED
    assert "release.py writes Lent" in result.reason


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


def test_rule_29_what_this_code_reads_ahead_is_read_and_isnt_written_yet():
    """One that's written comes off `READ_AHEAD`."""
    reads, writes = read(), written()
    assert all(reads[kind] - writes[kind] for kind, _body in READ_AHEAD)


def test_rule_29_an_onboarding_proposed_reads_its_next_parts_and_leaves_them_unwritten():
    ahead = onboarding_with_what_isnt_written_yet(MEMBER)
    assert entry_ahead("OnboardingProposed", ahead.content()) == ahead
    proposed = OnboardingProposed.of(onboarded(MEMBER), READINESS)
    assert (proposed.creates, proposed.unread, proposed.replaces) == (None, None, None)
    assert proposed.content().keys() == set(PARTS)


def filled_parts(value):
    """The place of each part of a dataclass, and of each inside it, and whether it's filled."""
    for field in dataclasses.fields(value):
        held = getattr(value, field.name)
        yield (type(value).__name__, field.name), held is not None and held != ()
        for each in held if isinstance(held, tuple) else (held,):
            if dataclasses.is_dataclass(each) and not isinstance(each, type):
                yield from filled_parts(each)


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
