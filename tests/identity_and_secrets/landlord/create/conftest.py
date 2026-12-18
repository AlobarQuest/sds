"""The create asks' callers, over the stand-in landlord, and one made-up ask of each kind."""

from typing import Any

import pytest

from sds.identity_and_secrets.landlord_create_app import CREATE_APP_PATH, AppAsk
from sds.identity_and_secrets.landlord_create_caller import CreateCaller
from sds.identity_and_secrets.landlord_create_change_manager import (
    CREATE_CHANGE_MANAGER_PATH,
    ChangeManagerAsk,
)
from sds.identity_and_secrets.landlord_create_database import CREATE_DATABASE_PATH, DatabaseAsk
from tests.identity_and_secrets.landlord.conftest import HOST, TIMEOUT


def app_ask(**changed: Any) -> AppAsk:
    given: dict[str, Any] = {
        "resource": "a-new-app",
        "repository": "a-web",
        "branch": "main",
        "network": "client-a-apps",
        "port": 3000,
        "cpu_millicores": 500,
        "memory_mib": 256,
        "domains": ("web-a.example.test",),
    }
    return AppAsk(**(given | changed))


def database_ask(**changed: Any) -> DatabaseAsk:
    given: dict[str, Any] = {
        "resource": "a-new-database",
        "network": "client-a-apps",
        "cpu_millicores": 500,
        "memory_mib": 512,
    }
    return DatabaseAsk(**(given | changed))


def change_manager_ask(**changed: Any) -> ChangeManagerAsk:
    given: dict[str, Any] = {
        "resource": "a-change-manager",
        "network": "client-a-instance",
        "port": 8000,
        "cpu_millicores": 500,
        "memory_mib": 256,
        "domains": ("change-manager-a.example.test",),
    }
    return ChangeManagerAsk(**(given | changed))


# Each ask's path, a made-up ask of its kind, and the caller's method that asks it.
KINDS = {
    "app": (CREATE_APP_PATH, app_ask, CreateCaller.create_app),
    "database": (CREATE_DATABASE_PATH, database_ask, CreateCaller.create_database),
    "change manager": (
        CREATE_CHANGE_MANAGER_PATH,
        change_manager_ask,
        CreateCaller.create_change_manager,
    ),
}


@pytest.fixture
def creates(placed, landlord_outbound):
    return CreateCaller(HOST, placed, landlord_outbound, timeout=TIMEOUT)
