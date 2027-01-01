"""Rule 23, the takeover's part: no setting's value, password, connection string, or row is in the
output, the kept file, the backup's manifest, or a command line, whatever the answer. Docker
keeps none of what the throwaway database prints."""

import json

import pytest

from sds.landlord.docker_proof import NewProof, ProvingDocker
from tests.landlord.take_over.conftest import APPS, CONTENT, IMAGE, SECRET


@pytest.mark.parametrize("answer", ["passed", "failed", "couldn't check"])
def test_rule_23_a_known_value_is_nowhere_the_command_writes(taking, capfd, answer):
    if answer == "failed":
        taking.docker.after_restore = lambda copy: taking.on(copy, "TRUNCATE public.people")
    if answer == "couldn't check":
        # A password that holds an `@`, so where the host starts isn't certain.
        given = {"key": "OTHER_URL", "value": f"postgres://u:p@{SECRET}@db.example.test/x"}
        taking.coolify.replies[f"{APPS}/envs"].append(given)
        del taking.coolify.replies[f"{APPS}/storages"]
    assert taking.run().answer.value == answer
    captured = capfd.readouterr()
    [manifest] = [body for key, body in taking.objects.items() if key.endswith(".json")]
    kept = "".join(p.read_text() for p in taking.state.rglob("*") if p.is_file())
    told = captured.out + captured.err + kept + manifest.decode() + str(taking.docker.executed)
    assert "made-up-owner/shop" in told
    assert SECRET not in told
    assert CONTENT not in told
    assert "://u:" not in told
    assert not [secret for secret in taking.storage.secrets_seen if secret in told]


def test_rule_23_a_throwaway_databases_output_is_never_kept_by_docker(docker_api):
    docker_api.replies.append((201, b"{}"))
    ProvingDocker(docker_api.path).create_proof("proof-x", NewProof(IMAGE, {}, {}, 1, 1))
    assert json.loads(docker_api.asked[0][2])["HostConfig"]["LogConfig"] == {"Type": "none"}
