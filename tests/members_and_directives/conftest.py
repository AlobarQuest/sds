"""What the tests declare. This piece declares no product feature or kind of change."""

import pytest

from sds.members_and_directives.coverage import Known
from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import Directive, KindOfChange
from sds.members_and_directives.features import Feature, Service
from sds.members_and_directives.house_rules import HOUSE_RULES
from sds.members_and_directives.people import Client, Member


@pytest.fixture
def client():
    return Client("Client A", "a login at the client's identity provider")


@pytest.fixture
def other_client():
    return Client("Client B", "a login at the client's identity provider")


@pytest.fixture
def member(client):
    return Member("app-a", client)


@pytest.fixture
def other_member(other_client):
    return Member("app-b", other_client)


@pytest.fixture
def features():
    return Declared(
        "feature",
        [
            Feature("test alerting", Service.RUN, mandatory=True),
            Feature("test uptime report", Service.RUN, mandatory=False),
        ],
    )


@pytest.fixture
def kinds():
    return Declared(
        "kind of change",
        [KindOfChange("test routine update"), KindOfChange("test restart")],
    )


@pytest.fixture
def routine_update(kinds):
    return kinds.named("test routine update")


@pytest.fixture
def restart(kinds):
    return kinds.named("test restart")


@pytest.fixture
def nothing_known():
    """Everything read, and nothing covers anything."""
    return Known(
        directives=(),
        house_rule_kinds={rule.number: frozenset() for rule in HOUSE_RULES},
        turned_off=(),
    )


@pytest.fixture
def directive(member, kinds):
    return Directive(member, "test routine update", kinds)
