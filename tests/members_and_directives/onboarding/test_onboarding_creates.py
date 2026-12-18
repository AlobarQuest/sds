"""What onboarding asks the landlord to create, from the footprint file's `[creates]`: the client's
Change Manager always, and the member's app and databases the file names. A refusal never repeats
a value."""

import pytest

from sds.identity_and_secrets.landlord_create_app import AppAsk
from sds.identity_and_secrets.landlord_create_change_manager import ChangeManagerAsk
from sds.identity_and_secrets.landlord_create_database import DatabaseAsk
from sds.members_and_directives.onboarding_file import (
    OnboardingFileError,
    creates_from,
    onboarding_from,
)
from tests.members_and_directives.onboarding.conftest import (
    APP,
    CHANGE_MANAGER,
    CHANGE_MANAGER_HOST,
    CLIENT,
    CREATES,
    DATABASE,
    ENTRY,
    FOOTPRINT,
    NOW,
    WARDEN,
)


def creates(text):
    footprint = onboarding_from(text, CLIENT, WARDEN, NOW)
    return creates_from(text, footprint, CHANGE_MANAGER, CHANGE_MANAGER_HOST)


def test_the_file_gives_change_managers_the_apps_and_each_databases_ask():
    asks = creates(FOOTPRINT)
    assert asks.change_manager == ChangeManagerAsk(
        CHANGE_MANAGER, "instance-net", 8000, 500, 256, (CHANGE_MANAGER_HOST,)
    )
    assert asks.app == AppAsk(
        APP, "repository-resource-1", "main", "apps-net", 3000, 500, 256, ("app.example.test",)
    )
    assert asks.databases == (DatabaseAsk(DATABASE, "apps-net", 250, 256),)
    assert asks.names == frozenset({APP, DATABASE})


def test_the_apps_domains_are_each_host_its_footprint_reads_it_at_once():
    text = FOOTPRINT.replace(
        'health_host = "app.example.test"', 'health_host = "health.app.example.test"'
    )
    asks = creates(text)
    assert asks.app is not None
    assert asks.app.domains == ("app.example.test", "health.app.example.test")


def test_with_no_app_or_databases_onboarding_creates_change_manager_alone():
    text = ENTRY + "\n" + CREATES.split("app = ")[0]
    asks = creates(text)
    assert (asks.app, asks.databases, asks.names) == (None, (), frozenset())


WITHOUT_DATABASES = ENTRY + "\n" + CREATES


@pytest.mark.parametrize(
    "text",
    [
        ENTRY,
        ENTRY + '\ncreates = "made-up-text"\n',
        FOOTPRINT.replace('apps_network = "apps-net"\n', ""),
        FOOTPRINT + 'made-up-text = "x"\n',
        FOOTPRINT.replace("port = 8000", 'port = "made-up-text"'),
        FOOTPRINT.replace("port = 8000", "port = 70000"),
        FOOTPRINT.replace('branch = "main"', 'branch = "made-up-text..x"'),
        FOOTPRINT.replace("cpu_millicores = 250, ", ""),
        FOOTPRINT.split("[deploys]")[0] + "\n" + CREATES,
        WITHOUT_DATABASES,
    ],
)
def test_a_creates_table_of_another_shape_is_refused_without_repeating_it(text):
    with pytest.raises(OnboardingFileError) as refused:
        creates(text)
    assert "made-up-text" not in str(refused.value)
