"""Rule 18, for every ask there is: the landlord does it only for the asking client. `asks_of` has a
case for each path the landlord answers. A case is one client's own ask, which the landlord takes,
and each of the other client's names that's then put in it, one at a time: every one is the one
refusal, with nothing done at any vendor or in the landlord's own state. Each client asks with the
other's names. A new ask fails here until it has its case.

Every ask names a resource or a launch today. One that names nothing needs its own shape of case,
which shows that it acts for the asking client alone."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

import pytest

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.identity_and_secrets.landlord_backup import BACKUP_PATH
from sds.identity_and_secrets.landlord_create_app import CREATE_APP_PATH
from sds.identity_and_secrets.landlord_create_change_manager import CREATE_CHANGE_MANAGER_PATH
from sds.identity_and_secrets.landlord_create_database import CREATE_DATABASE_PATH
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.identity_and_secrets.landlord_launch import REMOVE_PATH, START_PATH
from sds.identity_and_secrets.landlord_launch_read import READ_PATH
from sds.identity_and_secrets.landlord_launch_run import CLOSE_PATH, RUN_PATH, RunAsk
from sds.identity_and_secrets.landlord_launch_write import WRITE_PATH, WriteAsk
from sds.identity_and_secrets.landlord_logs import LOGS_PATH
from sds.identity_and_secrets.landlord_migrate import APP_KEY, MIGRATE_PATH
from sds.identity_and_secrets.landlord_place import PLACE_PATH
from sds.identity_and_secrets.landlord_replies import is_the_refusal
from sds.identity_and_secrets.landlord_restart import RESTART_PATH
from sds.identity_and_secrets.landlord_role_password import ROLE_PASSWORD_PATH
from sds.identity_and_secrets.landlord_set import SET_PATH
from sds.landlord.server import ASK_PATHS
from sds.modules.github.branch_writer import Written
from tests.landlord.backups.conftest import backup_body
from tests.landlord.conftest import COMMIT, start_body
from tests.landlord.creates.conftest import app_body, change_manager_body, database_body
from tests.landlord.hosting_asks.conftest import logs_body, restart_body
from tests.landlord.migrate.conftest import migrate_body
from tests.landlord.role_password.conftest import VERIFIER
from tests.landlord.two_clients.conftest import FIRST, SECOND

LAUNCH = "launch"
VARIABLE = {"name": "MADE_UP", "value": "made-up"}
SECRET = {"name": "made-up-secret", "value": "made-up"}


class Names:
    """What's one client's, by the landlord's names."""

    def __init__(self, client: str, letter: str) -> None:
        self.repository = f"{letter}-web"
        self.app = f"{letter}-web-app"
        self.database = f"{letter}-database"
        self.record = f"{client}-record"
        self.apps_network = f"{client}-apps"
        self.instance_network = f"{client}-instance"
        self.app_domains = [f"web-{letter}.example.test"]
        self.change_manager_domains = [f"change-manager-{letter}.example.test"]


NAMES = {FIRST: Names(FIRST, "a"), SECOND: Names(SECOND, "b")}
OTHER = {FIRST: SECOND, SECOND: FIRST}


@dataclass(frozen=True)
class Case:
    """The asking client's own ask, and by its key each of the other client's names that's tried in
    it. For an ask that names a launch, `own` gives its body for the launch, and what's tried is the
    other client's launch."""

    own: Mapping[str, object] | Callable[[str], dict[str, object]]
    theirs: dict[str, tuple[object, ...]] = field(default_factory=dict)


def of_a_launch(own: Callable[[str], dict[str, object]]) -> Case:
    return Case(own, {LAUNCH: ()})


def created(body: Callable[..., dict[str, object]], other: Names, **own: object) -> Case:
    names = (other.app, other.database, other.repository, other.record, other.apps_network)
    theirs: dict[str, tuple[object, ...]] = {
        "resource": names,
        "network": (other.apps_network, other.instance_network),
    }
    if "domains" in own:
        theirs["domains"] = (other.app_domains, other.change_manager_domains)
    if "repository" in own:
        theirs["repository"] = (other.repository,)
    return Case(body(**own), theirs)


def asks_of(client: str) -> dict[str, Case]:
    """The case of each path, asked by `client`."""
    own, other = NAMES[client], NAMES[OTHER[client]]
    app: dict[str, tuple[object, ...]] = {"resource": (other.app,)}
    databases: dict[str, tuple[object, ...]] = {"resource": (other.database, other.record)}
    return {
        GITHUB_TOKEN_PATH: Case({"resource": own.repository}, {"resource": (other.repository,)}),
        DEPLOY_PATH: Case({"resource": own.app, "commit": COMMIT}, app),
        SET_PATH: Case({"resource": own.app} | VARIABLE, app),
        PLACE_PATH: Case({"resource": own.app} | SECRET, app),
        RESTART_PATH: Case(restart_body(resource=own.app), app),
        LOGS_PATH: Case(
            logs_body(resource=own.app), {"resource": (other.app, other.database, other.record)}
        ),
        BACKUP_PATH: Case(backup_body(resource=own.database), databases),
        MIGRATE_PATH: Case(
            migrate_body(app=own.app, resource=own.database), {APP_KEY: (other.app,)} | databases
        ),
        ROLE_PASSWORD_PATH: Case(
            {"resource": own.record, "verifier": VERIFIER}, {"resource": (other.record,)}
        ),
        CREATE_APP_PATH: created(
            app_body,
            other,
            network=own.apps_network,
            repository=own.repository,
            domains=own.app_domains,
        ),
        CREATE_DATABASE_PATH: created(database_body, other, network=own.apps_network),
        CREATE_CHANGE_MANAGER_PATH: created(
            change_manager_body,
            other,
            network=own.instance_network,
            domains=own.change_manager_domains,
        ),
        START_PATH: Case(
            start_body(repository=own.repository), {"repository": (other.repository,)}
        ),
        RUN_PATH: of_a_launch(lambda launch: RunAsk(launch, 1, ("made-up",), 60).body()),
        WRITE_PATH: of_a_launch(
            lambda launch: WriteAsk(launch, 1, (Written("a", b"a", "100644"),)).body()
        ),
        READ_PATH: of_a_launch(lambda launch: {LAUNCH: launch}),
        CLOSE_PATH: of_a_launch(lambda launch: {LAUNCH: launch}),
        REMOVE_PATH: of_a_launch(lambda launch: {LAUNCH: launch}),
    }


ASKS = {client: asks_of(client) for client in OTHER}


@pytest.fixture
def launches(both):
    """Each client's own launch."""
    return {client: both.start(client, names.repository) for client, names in NAMES.items()}


@pytest.mark.parametrize("client", OTHER)
def test_rule_18_every_ask_has_its_case_and_each_tries_the_other_clients_names(client):
    assert set(ASKS[client]) == ASK_PATHS
    assert all(case.theirs for case in ASKS[client].values())


@pytest.mark.parametrize("client", OTHER)
@pytest.mark.parametrize("path", sorted(ASK_PATHS))
def test_rule_18_an_ask_that_names_what_is_another_clients_is_refused_with_nothing_done(
    both, launches, path, client
):
    case = ASKS[client][path]
    if callable(case.own):
        own, theirs = case.own(launches[client]), {LAUNCH: (launches[OTHER[client]],)}
    else:
        own, theirs = case.own, case.theirs
    before = both.done()

    for key, names in theirs.items():
        assert key in own
        for name in names:
            status, reply = both.ask(path, {**own, key: name}, client)
            assert (status, is_the_refusal(reply)) == (403, True), (key, name, reply)
            assert both.done() == before, (key, name)

    # The same ask with its own names is taken, so the other client's name alone was refused.
    status, reply = both.ask(path, own, client)
    assert status in {200, 202}, reply
