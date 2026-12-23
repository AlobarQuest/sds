"""Rule 21, across a release of SDS: the landlord is released first, so it takes each ask as the
last release's instance sends it, and work under way asks again and is answered.

`asks.json` keeps one ask or more of the last release's for each path, each for a name no client
has. `docs/operations/release-of-sds.md` says when they're written again."""

import json
from pathlib import Path

import pytest

from sds.landlord.answers import MALFORMED
from sds.landlord.server import ASK_PATHS

KEPT = json.loads(Path(__file__).with_name("asks.json").read_text())
ASKS = [(path, ask) for path, asks in KEPT.items() for ask in asks]
# Refused for its name, or, for a create, for a client that this list gives no hosting.
READ = {403, 503}


def test_rule_21_an_ask_of_the_last_release_is_kept_for_each_path():
    assert set(KEPT) == ASK_PATHS
    assert all(KEPT.values())


@pytest.mark.parametrize(("path", "ask"), ASKS, ids=[path for path, _ in ASKS])
def test_rule_21_the_landlord_takes_each_ask_of_the_last_release(landlord, path, ask):
    """An ask the landlord can't read is malformed, as the same ask with one more key is. This one
    is read whole, and answered for what it names."""
    assert landlord.ask(path, ask)[0] in READ
    assert landlord.ask(path, ask | {"zz-more": "x"})[0] == MALFORMED
