"""Rule 29, the way back: the last release reads whatever this code adds to the record, so a new
kind of entry or a new field is read one release before it's written."""

import ast
import dataclasses
import re

import pytest

from sds.checks.result import Answer
from sds.members_and_directives.onboarding_proposal import MORE_PARTS, PARTS, ToCreate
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
from sds.record.samples import READINESS, onboarded, onboarding_proposed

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


WRITTEN_PARTS = tuple(part for part in MORE_PARTS if part != "take_over")


@pytest.mark.parametrize("part", WRITTEN_PARTS)
def test_rule_29_the_last_release_reads_each_part_an_onboarding_proposed_writes(part):
    """Each is written, so a last release that didn't read it fails the check."""
    proposed = OnboardingProposed.of(
        onboarded(MEMBER),
        READINESS,
        ToCreate(app=None, databases=()),
        onboarding_proposed(MEMBER).fingerprint,
    )
    assert proposed.content().keys() == {*PARTS, *WRITTEN_PARTS}
    last = the_last_release()
    unread = {field for field in last.reads["OnboardingProposed"] if field.split(".")[0] == part}
    fewer = last.reads["OnboardingProposed"] - unread
    result = check_the_last_release(
        dataclasses.replace(last, reads={**last.reads, "OnboardingProposed": fewer})
    )
    assert result.answer is Answer.FAILED
    for field in unread:
        assert f"OnboardingProposed.{field} is written" in result.reason


def test_rule_29_no_code_writes_what_an_onboarding_takes_over():
    """The last release refuses an onboarding proposed with a `take_over` part, so the part is read
    a release before it's written. Only its reader makes one."""
    assert "take_over" not in the_last_release().reads["OnboardingProposed"]
    assert "take_over" not in written()["OnboardingProposed"]
    assert "take_over" in read()["OnboardingProposed"]
    makes = {
        str(path.relative_to(CODE))
        for path in CODE.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text()))
        if isinstance(node, ast.Call)
        and (
            (isinstance(node.func, ast.Name) and node.func.id == "TakeOver")
            or any(given.arg == "take_over" for given in node.keywords)
        )
    }
    assert makes == {"record/bodies.py", "record/take_over_body.py"}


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
