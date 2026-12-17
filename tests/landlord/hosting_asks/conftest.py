"""A landlord that restarts apps and reads logs, served as `tests.landlord.conftest` serves one,
with small caps on logs and a database created for each client. Nothing here is real."""

from typing import Any

import pytest

from sds.identity_and_secrets.landlord_logs import LINES_KEY
from sds.identity_and_secrets.landlord_replies import RESOURCE
from sds.identity_and_secrets.landlord_restart import ASK_ID_KEY
from sds.landlord.created import DATABASE, created_record
from sds.landlord.settings import LogsCaps
from tests.landlord.conftest import FakeHosting, FakeTokens, running_landlord

CAPS = LogsCaps(most_lines=3, most_bytes=64)
ASK_ID = "0b6f2c1e-made-up-ask"
REFUSAL = {"refused": "not_on_the_list"}


@pytest.fixture
def hosted(tmp_path):
    with running_landlord(tmp_path, FakeTokens(), FakeHosting(), logs_caps=CAPS) as running:
        journal = running.launches.journal
        journal.write_created("a-database", created_record("client-a", DATABASE, "dbuuida1", 1, 1))
        journal.write_created("b-database", created_record("client-b", DATABASE, "dbuuidb1", 1, 1))
        yield running


def restart_body(**changed: Any) -> dict[str, Any]:
    """client-a's ask to restart its app, with `changed` in place of its values."""
    return {RESOURCE: "a-web-app", ASK_ID_KEY: ASK_ID} | changed


def logs_body(**changed: Any) -> dict[str, Any]:
    """client-a's ask to read its app's logs, with `changed` in place of its values."""
    return {RESOURCE: "a-web-app", LINES_KEY: 2} | changed


def take_off_the_list(running, client: str) -> None:
    """Removes each of `client`'s tables from the running landlord's list."""
    tables = running.paths["clients"].read_text().split("\n\n")
    kept = [table for table in tables if f"[clients.{client}" not in table]
    running.paths["clients"].write_text("\n\n".join(kept))
