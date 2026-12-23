"""Coolify's version: the landlord acts for no one until it has read one SDS is tested on. Until
then every ask is couldn't check, and its readiness says which it is."""

import json
import threading

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.landlord import GITHUB_TOKEN_PATH
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.identity_and_secrets.outbound import Reply
from sds.landlord.coolify_version import TESTED_VERSIONS, CoolifysVersion
from sds.landlord.vendors import VendorFailed
from tests.landlord.conftest import COMMIT, FakeSender, log_lines, start_body
from tests.landlord.test_coolify import HOST, coolify

ASKS = {
    GITHUB_TOKEN_PATH: {"resource": "a-web"},
    DEPLOY_PATH: {"resource": "a-web-app", "commit": COMMIT},
    "/v1/launch/start": start_body(),
}


def readiness(landlord):
    status, body = landlord.ask("/health/ready", None, method="GET", credential="")
    assert status == 503
    return json.loads(body)["coolify"]


def test_the_versions_sds_is_tested_on():
    assert TESTED_VERSIONS == {"4.7.13"}


@pytest.mark.parametrize(
    ("runs", "answer"), [("4.7.14", "failed"), ("4.7.1", "failed"), (None, "couldn't check")]
)
def test_an_untested_or_unread_version_refuses_every_ask(landlord, docker, capfd, runs, answer):
    landlord.hosting.runs = runs
    for path, body in ASKS.items():
        assert landlord.ask(path, body) == (503, b"")
        assert "Coolify" in log_lines(capfd.readouterr())[-1]["reason"]
    assert (landlord.tokens.asked, landlord.hosting.deployed, docker.created) == ([], [], [])
    assert readiness(landlord) == answer
    assert landlord.ask("/health", None, method="GET", credential="")[0] == 200


def test_a_version_read_later_is_enough_and_a_tested_one_is_read_once(landlord):
    landlord.hosting.runs = None
    assert landlord.ask(GITHUB_TOKEN_PATH, ASKS[GITHUB_TOKEN_PATH])[0] == 503
    landlord.hosting.runs, landlord.hosting.versions_read = "4.7.13", 0
    for _ in range(2):
        assert landlord.ask(GITHUB_TOKEN_PATH, ASKS[GITHUB_TOKEN_PATH])[0] == 200
    assert (landlord.hosting.versions_read, readiness(landlord)) == (1, "passed")


def test_an_ask_with_no_credential_it_knows_never_has_it_read(landlord):
    assert landlord.ask(GITHUB_TOKEN_PATH, {}, credential="made-up")[0] == 401
    assert landlord.hosting.versions_read == 0


def test_an_ask_never_waits_for_another_asks_read_of_it():
    reading, done = threading.Event(), threading.Event()

    def slow():
        reading.set()
        assert done.wait(10)
        return "4.7.13"

    version = CoolifysVersion(slow)
    first = threading.Thread(target=version.look)
    first.start()
    try:
        assert reading.wait(10)
        assert version.look().answer is Answer.COULDNT_CHECK
    finally:
        done.set()
        first.join(10)
    assert version.look().answer is Answer.PASSED


def test_its_schedule_logs_what_it_found_until_its_a_tested_one(capfd):
    versions = ["4.7.14", "4.7.13"]
    version = CoolifysVersion(lambda: versions.pop(0))
    for _ in range(3):
        version.look_on_schedule()
    found = [line["answer"] for line in log_lines(capfd.readouterr())]
    assert (found, versions) == (["failed", "passed"], [])


def test_the_adapter_reads_the_version_coolify_gives_as_text():
    sender = FakeSender(Reply(200, b"4.7.13"))
    assert coolify(sender).version() == "4.7.13"
    assert (sender.sent[0].method, sender.sent[0].url) == ("GET", f"https://{HOST}/api/v1/version")


@pytest.mark.parametrize(
    "reply",
    [
        Reply(200, b""),
        Reply(200, b"<html>sign in</html>"),
        Reply(200, b"4.7.13 made up"),
        Reply(200, "4.7.\u0661".encode()),
        Reply(200, b"\xff"),
        Reply(200, b"4." + b"7" * 100),
        Reply(401, b"4.7.13"),
    ],
)
def test_a_reply_that_isnt_one_version_is_vendor_failed(reply):
    with pytest.raises(VendorFailed):
        coolify(FakeSender(reply)).version()
