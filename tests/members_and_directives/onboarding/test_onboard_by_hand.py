"""The hand-add command: what it refuses, what it can't add, and its one log line for each."""

import json

import pytest

from sds.members_and_directives.onboard_by_hand import NOT_ADDED, ON_THE_RECORD, REFUSED, main
from sds.record.member_entries import MemberName
from tests.members_and_directives.onboarding.conftest import FOOTPRINT
from tests.record.conftest import InMemoryMemberRecord

MEMBER = MemberName(client="client-a", name="app-a")


class Unreachable(InMemoryMemberRecord):
    def add(self, entry):
        raise OSError("made-up-row-text")


def last_line(capsys):
    return json.loads(capsys.readouterr().out.strip().splitlines()[-1])


def test_the_entry_on_the_record_is_logged_with_who_added_it(run, capsys):
    assert run() == ON_THE_RECORD
    line = last_line(capsys)
    assert (line["member"], line["by"]) == ("app-a", "Made-up Warden")


def test_an_entry_that_differs_from_the_one_kept_is_refused_and_changes_nothing(run, record):
    assert run() == ON_THE_RECORD
    kept = record.entries(MEMBER)
    assert run(FOOTPRINT.replace("npm = true", "npm = false")) == REFUSED
    assert record.entries(MEMBER) == kept


def test_a_record_that_cant_be_added_to_is_not_added_and_its_text_isnt_logged(run, capsys):
    assert run(adds_to=Unreachable()) == NOT_ADDED
    assert "made-up-row-text" not in capsys.readouterr().out


def test_the_same_footprint_added_by_another_person_is_refused_and_changes_nothing(run, record):
    assert run() == ON_THE_RECORD
    kept = record.entries(MEMBER)
    assert run(by="Another Made-up Warden") == REFUSED
    assert record.entries(MEMBER) == kept


def test_a_footprint_file_that_cant_be_read_is_refused_naming_the_file(
    tmp_path, settings_file, record, approval, capsys
):
    argv = ["--settings", str(settings_file), "--footprint", str(tmp_path / "none.toml")]
    code = main([*argv, "--by", "Made-up Warden"], member_record_of=lambda settings: record)
    assert code == REFUSED
    assert last_line(capsys)["reason"] == "the footprint file can't be read: FileNotFoundError"
    assert record.kept == approval


@pytest.mark.parametrize("by", ["", "  "])
def test_no_persons_name_is_refused(run, record, approval, by):
    assert run(by=by) == REFUSED
    assert record.kept == approval


def test_a_settings_file_refused_is_refused(run, record, approval, settings_file):
    settings_file.write_text("")
    assert run() == REFUSED
    assert record.kept == approval


def test_a_footprint_the_client_hasnt_approved_is_refused_and_nothing_is_added(run, capsys):
    unapproved = InMemoryMemberRecord()
    assert run(adds_to=unapproved) == REFUSED
    assert "hasn't approved" in last_line(capsys)["event"]
    assert unapproved.kept == []


def test_a_footprint_other_than_the_one_approved_is_refused_and_nothing_is_added(run, record):
    kept = record.entries(MEMBER)
    assert run(FOOTPRINT.replace('"build"]', '"lint"]')) == REFUSED
    assert record.entries(MEMBER) == kept
