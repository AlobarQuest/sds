"""`sds-onboard`: each run's one log line and exit code, what it refuses before it does anything,
and the instance's parts it builds."""

from datetime import UTC, datetime

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.landlord_create_caller import CreateCaller
from sds.identity_and_secrets.landlord_create_reply import couldnt_create
from sds.identity_and_secrets.values import SecretValue
from sds.instance import onboard_member
from sds.instance.onboard_member import (
    AWAITING_THE_CLIENT,
    COULDNT_CHECK,
    ON_THE_RECORD,
    REFUSED,
    main,
    the_instances_onboarding,
)
from sds.instance.outside import PostgresRecordOfWork
from sds.instance.the_instances_settings import read_the_instances_settings
from sds.members_and_directives.onboarding_file import onboarding_from
from sds.modules.github.pushed_checks import STOPPED, Ran
from sds.modules.github.repository_token import RepositoryToken
from sds.record.member_parts import Onboarded
from tests.members_and_directives.onboarding.conftest import (
    APP,
    CHANGE_MANAGER,
    DATABASE,
    FOOTPRINT,
    HOLDS_SECRETS,
    MEMBER,
    NOW,
    PERSON,
    WARDEN,
    answer,
)


def test_a_first_run_proposes_and_gives_where_the_client_approves(onboarding):
    code, line = onboarding()
    assert code == AWAITING_THE_CLIENT
    assert line["event"] == "the onboarding is proposed: the client approves it in Change Manager"
    assert line["approve_at"] == "https://change-manager.example.test/onboarding/app-a"
    assert (line["member"], line["by"]) == ("app-a", PERSON)


def test_once_approved_a_run_puts_onboardings_entry_on_the_record(onboarding, record):
    onboarding()
    answer(record)
    code, line = onboarding()
    assert (code, line["event"]) == (ON_THE_RECORD, "onboarding's entry is on the record")
    assert type(record.entries(MEMBER)[-1]) is Onboarded


def test_a_run_names_what_left_the_footprint(onboarding, record):
    onboarding()
    answer(record)
    onboarding()
    text = FOOTPRINT.replace(f'databases = ["{DATABASE}"]\n', "")
    text = text.replace(f"databases = {{ {DATABASE}", "# databases = {")
    code, line = onboarding(text)
    assert code == AWAITING_THE_CLIENT
    assert line["left_the_footprint"] == [f"the database {DATABASE}"]


def test_change_manager_is_asked_for_by_the_name_the_settings_give(onboarding, landlord):
    onboarding()
    [(kind, ask)] = landlord.asked
    assert (kind, ask.resource) == ("change manager", CHANGE_MANAGER)


def test_a_create_that_couldnt_be_checked_exits_couldnt_check_with_its_reason(onboarding, landlord):
    landlord.answers[CHANGE_MANAGER] = couldnt_create("no answer: TimeoutError")
    code, line = onboarding()
    assert code == COULDNT_CHECK
    assert line["reason"] == "the landlord couldn't create the client's Change Manager: " + (
        "no answer: TimeoutError"
    )


def test_a_footprint_file_that_fails_its_checks_is_refused_and_nothing_is_asked(
    onboarding, landlord, record
):
    code, line = onboarding(FOOTPRINT.replace("port = 3000", 'port = "made-up-text"'))
    assert code == REFUSED
    assert "made-up-text" not in line["reason"]
    assert (landlord.asked, record.kept) == ([], [])


def test_a_host_longer_than_dns_takes_is_refused_in_plain_words_and_nothing_is_asked(
    onboarding, landlord
):
    code, line = onboarding(FOOTPRINT.replace("app.example.test", f"{'a' * 64}.example.test"))
    assert code == REFUSED
    assert "is too long to be a host's" in line["reason"]
    assert "a" * 64 not in line["reason"]
    assert landlord.asked == []


def test_a_file_with_no_answer_about_the_checks_secrets_is_refused_and_nothing_is_asked(
    onboarding, landlord, record
):
    code, line = onboarding(FOOTPRINT.replace("checks_hold_production_secrets = false\n", ""))
    assert code == REFUSED
    assert "checks_hold_production_secrets" in line["reason"]
    assert (landlord.asked, record.kept) == ([], [])


def test_the_log_line_gives_the_wardens_answer_about_the_checks_secrets(onboarding):
    assert onboarding()[1]["checks_hold_production_secrets"] is False
    assert onboarding(HOLDS_SECRETS)[1]["checks_hold_production_secrets"] is True


def test_a_footprint_file_that_cant_be_read_is_refused_naming_the_errors_type(
    tmp_path, settings_file, capsys
):
    argv = ["--settings", str(settings_file), "--footprint", str(tmp_path / "none.toml")]
    assert main([*argv, "--by", PERSON]) == REFUSED
    assert "the footprint file can't be read: FileNotFoundError" in capsys.readouterr().out


@pytest.mark.parametrize("by", ["", "  "])
def test_no_wardens_name_is_refused(onboarding, landlord, by):
    assert onboarding(by=by)[0] == REFUSED
    assert landlord.asked == []


def test_a_settings_file_refused_is_refused(onboarding, settings_file, landlord):
    settings_file.write_text("")
    assert onboarding()[0] == REFUSED
    assert landlord.asked == []


def test_the_instances_parts_are_built_without_reaching_anything(settings_file):
    settings = read_the_instances_settings(settings_file)
    parts = the_instances_onboarding(settings, lambda: datetime.now(UTC))
    assert type(parts.landlord) is CreateCaller


def test_the_instances_readers_push_no_branch_while_the_wardens_stop_cant_be_read(
    settings_file, monkeypatch
):
    """No stop file is placed here, and nothing is sent."""
    monkeypatch.setattr(RepositoryToken, "token", lambda _: SecretValue("made-up-token-for-tests"))
    settings = read_the_instances_settings(settings_file)
    parts = the_instances_onboarding(settings, lambda: datetime.now(UTC))
    readers = parts.readers(onboarding_from(FOOTPRINT, "client-a", WARDEN, NOW))
    assert readers is not None
    assert readers.pushed_checks("a" * 40, ()) == Ran(Answer.COULDNT_CHECK, reason=STOPPED)


def test_the_instances_readers_ask_its_record_of_work_for_the_members_own_deploys(
    settings_file, monkeypatch
):
    monkeypatch.setattr(RepositoryToken, "token", lambda _: SecretValue("made-up-token-for-tests"))
    asked = []

    def deployed_before(works, member, app):
        asked.append((type(works), member, app))
        return True

    monkeypatch.setattr(onboard_member, "deployed_before", deployed_before)
    settings = read_the_instances_settings(settings_file)
    parts = the_instances_onboarding(settings, lambda: datetime.now(UTC))
    readers = parts.readers(onboarding_from(FOOTPRINT, "client-a", WARDEN, NOW))
    assert readers is not None
    assert readers.deployed(APP) is True
    assert asked == [(PostgresRecordOfWork, MEMBER, APP)]
