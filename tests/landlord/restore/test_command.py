"""The restore as a person runs it: what it's given is checked before anything is reached, and each
answer has its own exit code and is said in words."""

import pytest

from sds.checks.result import Answer, Result
from sds.landlord import restore as command
from tests.landlord.conftest import log_lines
from tests.landlord.test_settings import GOOD

KEY = "client-a-record/20261215T200000Z.made-up-backup.dump"
ARGUMENTS = {
    "--client": "client-a",
    "--backup": KEY,
    "--container": "recorduuida1",
    "--database": "sds_record_proof",
}
BACKUPS = {
    "SDS_LANDLORD_R2_HOST": "made-up-account.r2.cloudflarestorage.com",
    "SDS_LANDLORD_BACKUP_BUCKETS": "/made-up/buckets.toml",
}


def run(environment, **changed):
    given = ARGUMENTS | {f"--{name}": value for name, value in changed.items()}
    arguments = [each for pair in given.items() if pair[1] is not None for each in pair]
    return command.main(arguments, environment)


def said(capsys):
    [line] = log_lines(capsys.readouterr())
    return line["answer"], line["reason"]


@pytest.mark.parametrize(
    ("result", "code"),
    [
        (Result("the restore", Answer.PASSED), 0),
        (Result("the restore", Answer.FAILED, "made-up reason"), 1),
        (Result("the restore", Answer.COULDNT_CHECK, "made-up reason"), 3),
    ],
)
def test_each_answer_has_its_exit_code_and_its_words(monkeypatch, capsys, result, code):
    asked = []
    monkeypatch.setattr(command, "restore", lambda *given: asked.append(given[-1]) or result)
    assert run(GOOD | BACKUPS) == code
    assert said(capsys) == (result.answer.value, result.reason)
    assert asked == [command.Asked("client-a", KEY, "recorduuida1", "sds_record_proof")]


@pytest.mark.parametrize(
    "changed",
    [
        {"database": "host=db.example.test"},
        {"database": "postgresql://db.example.test/x"},
        {"database": "x; DROP DATABASE y"},
        {"container": "../containers/other"},
        {"client": "Client A"},
        {"backup": "client-a-record/by-hand.dump"},
        {"backup": KEY.replace(".dump", ".manifest.json")},
        {"backup": None},
    ],
)
def test_what_isnt_of_its_shape_is_couldnt_check_and_nothing_is_reached(
    monkeypatch, capsys, changed
):
    monkeypatch.setattr(command, "restore", lambda *given: pytest.fail("it was reached"))
    assert run(GOOD | BACKUPS, **changed) == 3
    assert said(capsys)[0] == "couldn't check"


def test_with_no_backups_set_or_bad_settings_its_couldnt_check(capsys):
    assert run(GOOD) == 3
    assert "no backups set" in said(capsys)[1]
    assert run({}) == 3
    assert "SDS_LANDLORD_STATE" in said(capsys)[1]
