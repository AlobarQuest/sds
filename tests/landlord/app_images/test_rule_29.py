"""Rule 29, for an app the landlord builds: what the last release reads has nothing new in it. The
created resource's record keeps its exact keys, and the source is in a folder of its own."""

from sds.identity_and_secrets.landlord_replies import Refusal
from sds.landlord.created import RECORD_KEYS, read_records
from tests.landlord.conftest import COMMIT


def test_rule_29_the_created_record_keeps_the_keys_the_last_release_takes(built, tmp_path):
    record = read_records(built.launches.journal).whole["a-new-app"]
    assert set(record) == RECORD_KEYS == {"client", "kind", "uuid", "cpu_millicores", "memory_mib"}
    [source] = tmp_path.rglob("app-sources/*.json")
    assert source.name == "client-a.a-new-app.json"


def test_rule_29_a_builds_refusal_is_a_word_the_last_release_has(built):
    built.code.files["Dockerfile"] = ("100644", b"FROM a\nRUN --network=none true\n")
    assert built.answer(COMMIT) == (403, {"refused": Refusal.BUILD_FAILED.value})
