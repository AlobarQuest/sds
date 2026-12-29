"""Rule 18, for every ask there is: the landlord does it only for the asking client. `ASKS` has a
case for each path the landlord answers. A case is the second client's own ask, which the landlord
takes, and each of the first client's names that's then put in it, one at a time: every one is the
one refusal, with nothing done at any vendor or in the landlord's own state. A new ask fails here
until it has its case.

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
APP, DATABASE, REPOSITORY = "a-web-app", "a-database", "a-web"
RECORD = f"{FIRST}-record"
VARIABLE = {"name": "MADE_UP", "value": "made-up"}
SECRET = {"name": "made-up-secret", "value": "made-up"}


@dataclass(frozen=True)
class Case:
    """The second client's own ask, and by its key each of the first client's names that's tried in
    it. For an ask that names a launch, `own` gives its body for the launch, and what's tried is the
    first client's launch."""

    own: Mapping[str, object] | Callable[[str], dict[str, object]]
    theirs: dict[str, tuple[object, ...]] = field(default_factory=dict)


def of_a_launch(own: Callable[[str], dict[str, object]]) -> Case:
    return Case(own, {LAUNCH: ()})


def created(body: Callable[..., dict[str, object]], kind: str, **own: object) -> Case:
    """A create on the second client's network of `kind`."""
    own |= {"network": f"{SECOND}-{kind}"}
    names = (APP, DATABASE, REPOSITORY, RECORD, f"{FIRST}-apps")
    theirs = {"resource": names, "network": (f"{FIRST}-apps", f"{FIRST}-instance")}
    if "domains" in own:
        theirs["domains"] = (["web-a.example.test"], ["change-manager-a.example.test"])
    if "repository" in own:
        theirs["repository"] = (REPOSITORY,)
    return Case(body(**own), theirs)


ASKS = {
    GITHUB_TOKEN_PATH: Case({"resource": "b-web"}, {"resource": (REPOSITORY,)}),
    DEPLOY_PATH: Case({"resource": "b-web-app", "commit": COMMIT}, {"resource": (APP,)}),
    SET_PATH: Case({"resource": "b-web-app"} | VARIABLE, {"resource": (APP,)}),
    PLACE_PATH: Case({"resource": "b-web-app"} | SECRET, {"resource": (APP,)}),
    RESTART_PATH: Case(restart_body(resource="b-web-app"), {"resource": (APP,)}),
    LOGS_PATH: Case(logs_body(resource="b-web-app"), {"resource": (APP, DATABASE, RECORD)}),
    BACKUP_PATH: Case(backup_body(resource="b-database"), {"resource": (DATABASE, RECORD)}),
    MIGRATE_PATH: Case(
        migrate_body(app="b-web-app", resource="b-database"),
        {APP_KEY: (APP,), "resource": (DATABASE, RECORD)},
    ),
    ROLE_PASSWORD_PATH: Case(
        {"resource": f"{SECOND}-record", "verifier": VERIFIER}, {"resource": (RECORD,)}
    ),
    CREATE_APP_PATH: created(app_body, "apps", repository="b-web", domains=["web-b.example.test"]),
    CREATE_DATABASE_PATH: created(database_body, "apps"),
    CREATE_CHANGE_MANAGER_PATH: created(
        change_manager_body, "instance", domains=["change-manager-b.example.test"]
    ),
    START_PATH: Case(start_body(repository="b-web"), {"repository": (REPOSITORY,)}),
    RUN_PATH: of_a_launch(lambda launch: RunAsk(launch, 1, ("made-up",), 60).body()),
    WRITE_PATH: of_a_launch(
        lambda launch: WriteAsk(launch, 1, (Written("a", b"a", "100644"),)).body()
    ),
    READ_PATH: of_a_launch(lambda launch: {LAUNCH: launch}),
    CLOSE_PATH: of_a_launch(lambda launch: {LAUNCH: launch}),
    REMOVE_PATH: of_a_launch(lambda launch: {LAUNCH: launch}),
}


@pytest.fixture
def launches(both):
    """Each client's own launch."""
    return {FIRST: both.start(FIRST, REPOSITORY), SECOND: both.start(SECOND, "b-web")}


def test_rule_18_every_ask_has_its_case_and_each_tries_the_other_clients_names():
    assert set(ASKS) == ASK_PATHS
    assert all(case.theirs for case in ASKS.values())


@pytest.mark.parametrize("path", sorted(ASKS))
def test_rule_18_an_ask_that_names_what_is_another_clients_is_refused_with_nothing_done(
    both, launches, path
):
    case = ASKS[path]
    if callable(case.own):
        own, theirs = case.own(launches[SECOND]), {LAUNCH: (launches[FIRST],)}
    else:
        own, theirs = case.own, case.theirs
    before = both.done()

    for key, names in theirs.items():
        assert key in own
        for name in names:
            status, reply = both.ask(path, {**own, key: name}, SECOND)
            assert (status, is_the_refusal(reply)) == (403, True), (key, name, reply)
            assert both.done() == before, (key, name)

    # The same ask with its own names is taken, so the other client's name alone was refused.
    status, reply = both.ask(path, own, SECOND)
    assert status in {200, 202}, reply
