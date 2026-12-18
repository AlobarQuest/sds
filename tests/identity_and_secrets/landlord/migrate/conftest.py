"""The migration run's caller, over the stand-in landlord, which answers each ask with the reply a
test gives it. Nothing here is real."""

import pytest

from sds.identity_and_secrets.landlord_migrate import MigrateCaller, MigrationRun
from sds.identity_and_secrets.landlord_replies import Asker
from tests.identity_and_secrets.landlord.conftest import HOST, TIMEOUT

DATABASE = "client-a-database"
ASK_ID = "0b6f2c1e-made-up-migration"
RUN = MigrationRun(
    app="client-a-app", database=DATABASE, command="migrate", commit="c" * 40, ask_id=ASK_ID
)
ASKED = {
    "app": "client-a-app",
    "resource": DATABASE,
    "command": "migrate",
    "commit": "c" * 40,
    "ask_id": ASK_ID,
}


def ran(**changed):
    """The landlord's reply to `RUN`, with `changed` in place."""
    return {"resource": DATABASE, "ask_id": ASK_ID, "exit_code": 0} | changed


@pytest.fixture
def migrations(placed, landlord_outbound):
    return MigrateCaller(Asker(HOST, placed, landlord_outbound, timeout=TIMEOUT))
