"""Onboarding's entry from the footprint file: its keys, their types, and a footprint that does or
doesn't deploy. A refusal never repeats a value."""

import pytest

from sds.members_and_directives.footprint import Migrations
from sds.members_and_directives.onboarding_file import (
    OnboardingFileError,
    checks_hold_secrets_from,
    onboarding_from,
)
from sds.orchestrator.actors import Actor, ActorKind
from sds.record.member_entries import MemberName
from sds.record.member_parts import AppAt, HowOnboarded
from tests.members_and_directives.onboarding.conftest import ENTRY as FOOTPRINT
from tests.members_and_directives.onboarding.conftest import NOW

BY = Actor(ActorKind.WARDEN, "Made-up Warden")
NO_DEPLOY = FOOTPRINT.split("[deploys]")[0]


def read(text):
    return onboarding_from(text, "client-a", BY, NOW)


def test_the_file_gives_onboardings_entry_for_the_clients_member():
    entry = read(FOOTPRINT)
    assert entry.member == MemberName(client="client-a", name="app-a")
    assert (entry.by, entry.at, entry.how) == (BY, NOW, HowOnboarded.BY_THE_COMMAND)
    assert entry.features == ()
    assert (entry.owner, entry.repository, entry.resource) == (
        "example-owner",
        "example-app",
        "repository-resource-1",
    )
    assert (entry.npm, entry.commands) == (True, ("test", "build"))
    assert entry.deploys == AppAt(
        app="app-resource-1",
        running_commit_host="app.example.test",
        running_commit_path="/commit",
        health_host="app.example.test",
        health_path="/health",
    )


def test_no_deploys_table_doesnt_deploy_and_no_commands_or_databases_are_none():
    entry = read(NO_DEPLOY.replace('commands = ["test", "build"]\n', ""))
    assert (entry.deploys, entry.commands, entry.databases) == (None, (), ())


def test_the_files_databases_are_the_entrys_in_order():
    entry = read(NO_DEPLOY + 'databases = ["db-resource-2", "db-resource-1"]\n')
    assert entry.databases == ("db-resource-2", "db-resource-1")


def test_the_files_migrations_are_the_entrys():
    text = FOOTPRINT.replace("npm = true", 'npm = true\ndatabases = ["db-resource-1"]')
    entry = read(
        text + '\n[migrations]\ncommand = "migrate"\npath = "db/migrations"\n'
        'databases = ["db-resource-1"]\n'
    )
    assert entry.migrations == Migrations("migrate", "db/migrations", ("db-resource-1",))
    assert read(FOOTPRINT).migrations is None


@pytest.mark.parametrize(("said", "holds"), [("false", False), ("true", True)])
def test_the_wardens_answer_about_the_checks_secrets_is_read(said, holds):
    assert checks_hold_secrets_from(NO_DEPLOY.replace("false", said)) is holds


@pytest.mark.parametrize(
    "text",
    [
        "made-up-text = [",
        NO_DEPLOY + 'migrations = "made-up-text"\n',
        NO_DEPLOY + '[migrations]\ncommand = "migrate"\npath = "db/migrations"\n',
        NO_DEPLOY + '[migrations]\ncommand = 7\npath = "db"\ndatabases = []\n',
        NO_DEPLOY + 'made-up-text = "x"\n',
        NO_DEPLOY.replace('member = "app-a"\n', ""),
        NO_DEPLOY.replace('"example-owner"', "7"),
        NO_DEPLOY.replace("npm = true", 'npm = "made-up-text"'),
        NO_DEPLOY.replace("checks_hold_production_secrets = false\n", ""),
        NO_DEPLOY.replace("secrets = false", 'secrets = "made-up-text"'),
        NO_DEPLOY.replace('["test", "build"]', '"made-up-text"'),
        NO_DEPLOY + 'databases = "made-up-text"\n',
        NO_DEPLOY + 'databases = ["made up text"]\n',
        NO_DEPLOY + 'deploys = "made-up-text"\n',
        FOOTPRINT.replace('health_path = "/health"\n', ""),
        FOOTPRINT + 'made-up-text = "x"\n',
        NO_DEPLOY.replace('member = "app-a"', 'member = " "'),
    ],
)
def test_a_file_of_another_shape_is_refused_without_repeating_it(text):
    with pytest.raises(OnboardingFileError) as refused:
        read(text)
    assert "made-up-text" not in str(refused.value)


@pytest.mark.parametrize("key", ["running_commit_host", "health_host"])
@pytest.mark.parametrize("host", [f"{'a' * 64}.example.test", f"{'a.' * 126}test"])
def test_a_host_longer_than_dns_takes_is_refused_in_plain_words(key, host):
    with pytest.raises(OnboardingFileError) as refused:
        read(FOOTPRINT.replace(f'{key} = "app.example.test"', f'{key} = "{host}"'))
    assert str(refused.value) == (
        f"the file's deploys.{key} is too long to be a host's: it can have 253 characters, and 63"
        " in each part between dots"
    )


def test_a_host_as_long_as_dns_takes_is_read():
    host = ".".join(["a" * 63, "b" * 63, "c" * 63, "d" * 61])
    entry = read(FOOTPRINT.replace("app.example.test", host))
    assert entry.deploys is not None
    assert len(entry.deploys.health_host) == 253
