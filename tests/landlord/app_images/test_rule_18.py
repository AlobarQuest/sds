"""Rule 18, for an app the landlord builds: only its own client's ask builds or deploys it, from the
repository its list gives that client."""

import json

import pytest

from sds.landlord.app_sources import own_app
from tests.landlord.conftest import COMMIT


def test_rule_18_another_clients_ask_builds_and_changes_nothing(built):
    assert built.answer(client="client-b") == (403, {"refused": "not_on_the_list"})
    assert built.docker.builds == [] and built.hosting.changes == []
    assert own_app(built.launches.journal, "client-b", "a-new-app") is None


def test_rule_18_an_app_from_a_repository_no_longer_the_clients_is_refused(built):
    clients = built.running.paths["clients"]
    clients.write_text(clients.read_text().replace("made-up-owner/a-web", "made-up-owner/other"))
    assert built.deploy() == 403
    assert built.docker.builds == [] and built.hosting.changes == []


def test_rule_18_a_commit_off_the_branch_its_kept_source_names_is_refused(built):
    built.code.off_branch.add(COMMIT)
    assert built.answer() == (403, {"refused": "commit_not_on_branch"})
    assert built.code.compared == [("made-up-owner/a-web", "main", COMMIT)]
    assert built.hosting.branches_read == []
    assert built.docker.builds == []


@pytest.mark.parametrize("damage", ["not an object", "a key more", "a wrong repository"])
def test_rule_18_an_app_whose_source_is_damaged_is_never_taken_as_coolifys(built, tmp_path, damage):
    [path] = tmp_path.rglob("app-sources/*.json")
    record = json.loads(path.read_text())
    texts = {
        "not an object": "[]",
        "a key more": json.dumps(record | {"more": "x"}),
        "a wrong repository": json.dumps(record | {"repository": "no-owner"}),
    }
    path.write_text(texts[damage])
    assert built.deploy() == 503
    assert built.hosting.deployed == [] and built.hosting.changes == []
