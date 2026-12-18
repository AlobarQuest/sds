"""Rule 23: the owner's password goes from its file to the connection, and never onto the command
line or into a log line."""

from sds.record.delete_work import PASSED, parser
from tests.record.delete_work.conftest import OWNER_PASSWORD


def test_rule_23_the_password_comes_from_its_file_and_is_in_no_log_line(
    two_works, deleting, monkeypatch
):
    database, (work, _) = two_works
    given = []
    monkeypatch.setattr(
        "sds.record.delete_work.put_password",
        lambda password, parameters: given.append(password.reveal()),
    )
    code, logged = deleting(database, work)
    assert code == PASSED
    assert set(given) == {OWNER_PASSWORD}
    assert OWNER_PASSWORD not in str(logged)


def test_rule_23_the_command_takes_no_password_on_its_command_line():
    options = {option for action in parser()._actions for option in action.option_strings}
    assert options == {"-h", "--help", "--settings", "--password-file", "--work"}
