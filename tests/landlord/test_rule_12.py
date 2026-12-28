"""Rule 12: one client's landlord credential can be rotated alone. The tool that issues a credential
also rotates one: the new one is good, the old one isn't, and every other client's is untouched."""

import json
from datetime import UTC, datetime

from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.landlord.credential_times import read_times, times_beside
from sds.landlord.issue_credential import main


def test_rule_12_rotating_one_clients_credential_leaves_every_other_clients_alone(
    landlord, tmp_path
):
    old = landlord.credentials["client-a"]
    hashes = landlord.paths["hashes"]
    before = json.loads(hashes.read_text())
    placed = tmp_path / "rotated"

    assert main(["--hashes", str(hashes), "--client", "client-a", "--to", str(placed)]) == 0

    new = placed.read_text()
    ask = {"resource": "a-web"}
    assert landlord.ask(GITHUB_TOKEN_PATH, ask, credential=new)[0] == 200
    assert landlord.ask(GITHUB_TOKEN_PATH, ask, credential=old)[0] == 401
    assert landlord.ask(GITHUB_TOKEN_PATH, {"resource": "b-web"}, client="client-b")[0] == 200
    after = json.loads(hashes.read_text())
    assert after["client-b"] == before["client-b"]
    assert after["client-a"] != before["client-a"]


def test_rule_12_rotating_one_clients_credential_changes_only_that_clients_time(tmp_path):
    hashes = tmp_path / "hashes.json"
    first, later = datetime(2026, 12, 1, tzinfo=UTC), datetime(2026, 12, 16, tzinfo=UTC)

    def issue(client, file, at):
        given = ["--hashes", str(hashes), "--client", client, "--to", str(tmp_path / file)]
        assert main(given, now=lambda: at) == 0
        return json.loads(hashes.read_text())

    issue("testclient", "first", first)
    before = issue("secondclient", "second", first)

    after = issue("testclient", "rotated", later)

    times = read_times(times_beside(hashes))
    assert after["secondclient"] == before["secondclient"]
    assert times[after["secondclient"]] == first.isoformat()
    assert times[after["testclient"]] == later.isoformat()
