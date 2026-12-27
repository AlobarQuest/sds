"""The landlord's kept list of a made-up app that already runs, and the member's file that takes it
over. Every name and value here is made up."""

import json
from datetime import timedelta

import pytest

from sds.checks.json_text import compact_text
from sds.identity_and_secrets.values import fingerprint_of
from sds.members_and_directives.onboard import Step
from tests.members_and_directives.onboarding.conftest import (
    ANOTHER_DATABASE,
    APP,
    CLIENT,
    DATABASE,
    NO_CREATES,
    NOW,
    answer,
    deployed,
)

APP_ID, DATABASE_ID, ANOTHER_ID = "app-uuid-1", "database-uuid-1", "database-uuid-2"
TAKES_OVER = f"""{NO_CREATES}
[takes_over]
app = "{APP_ID}"
databases = {{ {DATABASE} = "{DATABASE_ID}" }}
"""
"""The member's file, which takes over its app and its database."""
TAKES_TWO = TAKES_OVER.replace(f'["{DATABASE}"]', f'["{DATABASE}", "{ANOTHER_DATABASE}"]').replace(
    f'"{DATABASE_ID}" }}', f'"{DATABASE_ID}", {ANOTHER_DATABASE} = "{ANOTHER_ID}" }}'
)
"""The same file, with a second database."""


def listed_database(uuid):
    return {
        "uuid": uuid,
        "engine": "PostgreSQL",
        "version": "16.4",
        "image": "postgres@sha256:" + "ef" * 32,
        "networks": ["coolify"],
    }


def proof(uuid, answer="passed", reason=""):
    return {"database": uuid, "answer": answer, "reason": reason, "backup": {}, "tables": {"a": 1}}


def kept_list(databases=(DATABASE_ID,)):
    """What the landlord keeps, as an object to change freely."""
    return {
        "client": CLIENT,
        "app": APP_ID,
        "time": "2026-12-18T09:00:00+00:00",
        "answer": "passed",
        "reason": "",
        "list": {
            "client": CLIENT,
            "app": {"uuid": APP_ID, "name": "Example shop"},
            "source": {"repository": "example-owner/example-app", "branch": "main"},
            "domains": ["https://app.example.test"],
            "settings": ["CACHE_URL", "DATABASE_URL"],
            "other_database_hosts": {"cache.example.test": ["CACHE_URL"]},
            "settings_whose_host_couldnt_be_checked": [],
            "storage": [
                {"kind": "volume", "name": "up", "mount_path": "/app/up", "host_path": None}
            ],
            "networks": {"joined": ["coolify"], "hosting": ["coolify"]},
            "databases": [listed_database(each) for each in databases],
        },
        "proofs": [proof(each) for each in databases],
    }


def text_of(kept):
    """The file's text, with the fingerprint of the list it holds."""
    return json.dumps(kept | {"fingerprint": fingerprint_of(compact_text(kept["list"])).sha256})


@pytest.fixture
def kept():
    return kept_list()


KEPT = text_of(kept_list())


def move_shown(record, **changed):
    """What the landlord prints of the app's move for the takeover that `record`'s last answer
    approved, a minute before `NOW`, as an object to change freely."""
    proposed = record.kept[-2]
    return {
        "client": CLIENT,
        "state": "moved",
        "list_fingerprint": proposed.take_over.list_fingerprint.sha256,
        "proposal_fingerprint": proposed.fingerprint.sha256,
        "app": {"name": APP, "uuid": APP_ID},
        "databases": [{"name": DATABASE, "uuid": DATABASE_ID}],
        "printed_at": (NOW - timedelta(minutes=1)).isoformat(),
    } | changed


@pytest.fixture
def runs(app, deploys):
    """The app that's taken over runs, and answers at its addresses. Release never deployed it."""
    deployed(app, deploys)
    deploys.deployed = False


@pytest.fixture
def approved(run, runs, record, landlord):
    """The client approved the takeover. The landlord's asks from then on are kept."""
    assert run(TAKES_OVER, kept=KEPT).step is Step.PROPOSED
    answer(record)
    landlord.asked.clear()


@pytest.fixture
def taken(run, approved, record):
    """The member is onboarded with the app that was taken over."""
    outcome = run(TAKES_OVER, kept=KEPT, moved=json.dumps(move_shown(record)))
    assert outcome.step is Step.ONBOARDED, outcome.reason
