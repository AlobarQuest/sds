"""Each client's landlord credential's age, which the landlord watches itself (house rule 2; rules
21 and 24): one past the limit, and one whose time isn't known, is an alert until that client has
a new credential. Every name, time, and credential here is made up."""

import json
import threading
from datetime import UTC, datetime, timedelta

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.secret_ages import ROTATION_AGE
from sds.landlord.credential_times import credential_ages, times_beside
from sds.landlord.credentials import read_hashes, write_hashes
from sds.landlord.issue_credential import main
from sds.landlord.launch_network import probe_on_schedule
from sds.landlord.readiness import health_of
from tests.landlord.health.conftest import TAKEN
from tests.landlord.health.conftest import health_of as health_answer

NOW = datetime(2026, 12, 23, 9, tzinfo=UTC)
OLD, YOUNG = NOW - ROTATION_AGE, NOW - ROTATION_AGE + timedelta(seconds=1)


@pytest.fixture
def hashes(tmp_path):
    return tmp_path / "made" / "hashes.json"


@pytest.fixture
def issued(hashes):
    """Makes a client's credential at a time, as the Warden does."""
    hashes.parent.mkdir()
    count = iter(range(100))

    def issue(client, at):
        to = hashes.parent / f"credential-{next(count)}"
        given = ["--hashes", str(hashes), "--client", client, "--to", str(to)]
        return main(given, now=lambda: at)

    return issue


def ages(hashes, now=NOW):
    return credential_ages(hashes, ROTATION_AGE, now)


def test_a_credential_within_its_age_passes(hashes, issued):
    issued("client-a", YOUNG)
    issued("client-b", NOW)

    assert ages(hashes).answer is Answer.PASSED


def test_one_at_its_age_fails_naming_its_client_alone_and_no_hash(hashes, issued):
    issued("client-a", OLD)
    issued("client-b", YOUNG)

    found = ages(hashes)
    assert found.answer is Answer.FAILED
    assert "client-a" in found.reason and "client-b" not in found.reason
    assert not any(hashed in found.reason for hashed in read_hashes(hashes).values())


def test_a_new_credential_resolves_it_for_that_client_alone(hashes, issued):
    issued("client-a", OLD)
    issued("client-b", OLD)

    issued("client-a", NOW)
    found = ages(hashes)
    assert found.answer is Answer.FAILED
    assert "client-b" in found.reason and "client-a" not in found.reason

    issued("client-b", NOW)
    assert ages(hashes).answer is Answer.PASSED


def test_one_made_before_the_times_were_kept_couldnt_check_until_it_has_a_new_one(hashes, issued):
    issued("client-a", NOW)
    times_beside(hashes).unlink()
    issued("client-b", NOW)

    found = ages(hashes)
    assert found.answer is Answer.COULDNT_CHECK
    assert "client-a" in found.reason and "client-b" not in found.reason

    issued("client-a", NOW)
    assert ages(hashes).answer is Answer.PASSED


def test_one_the_last_landlord_made_doesnt_take_the_time_of_the_one_before_it(hashes, issued):
    issued("client-a", NOW)
    write_hashes(hashes, {"client-a": "0" * 64})

    assert ages(hashes).answer is Answer.COULDNT_CHECK


@pytest.mark.parametrize(
    "kept", [None, 5, "", "yesterday", "2026-12-23T08:00:00", (NOW + timedelta(1)).isoformat()]
)
def test_a_time_that_cant_be_read_or_hasnt_come_couldnt_check(hashes, issued, kept):
    issued("client-a", NOW)
    issued("client-b", NOW)
    times = times_beside(hashes)
    of_a = read_hashes(hashes)["client-a"]
    times.write_text(json.dumps(json.loads(times.read_text()) | {of_a: kept}))

    found = ages(hashes)
    assert found.answer is Answer.COULDNT_CHECK
    assert "client-a" in found.reason and "client-b" not in found.reason


@pytest.mark.parametrize("which", ["hashes", "times"])
def test_a_file_that_cant_be_read_couldnt_check(hashes, issued, which):
    issued("client-a", NOW)
    (hashes if which == "hashes" else times_beside(hashes)).write_text("not json")

    assert ages(hashes).answer is Answer.COULDNT_CHECK


def test_times_that_cant_be_read_hold_back_no_new_credential(hashes, issued, capsys):
    issued("client-a", NOW)
    issued("client-b", NOW)
    times_beside(hashes).write_text("not json")

    assert issued("client-a", NOW) == 0
    assert "isn't known now" in capsys.readouterr().err
    found = ages(hashes)
    assert found.answer is Answer.COULDNT_CHECK
    assert "client-b" in found.reason and "client-a" not in found.reason


def test_a_time_that_cant_be_stored_makes_no_credential(hashes, issued, capsys):
    issued("client-a", NOW)
    before = hashes.read_text()
    times_beside(hashes).unlink()
    times_beside(hashes).mkdir()

    assert issued("client-a", NOW) != 0
    assert hashes.read_text() == before
    assert not (hashes.parent / "credential-1").exists()


def test_two_made_at_once_both_keep_their_times(hashes, issued):
    both = [threading.Thread(target=issued, args=(f"client-{each}", NOW)) for each in "ab"]
    for one in both:
        one.start()
    for one in both:
        one.join()

    assert ages(hashes).answer is Answer.PASSED
    assert len(json.loads(times_beside(hashes).read_text())) == 2


def test_the_hashes_hold_what_the_last_landlord_reads(hashes, issued):
    issued("client-a", NOW)

    [(client, hashed)] = json.loads(hashes.read_text()).items()
    assert client == "client-a" and type(hashed) is str and len(hashed) == 64


def test_with_no_credential_made_there_is_none_to_watch(hashes):
    assert ages(hashes).answer is Answer.PASSED


def test_the_heartbeat_sends_an_age_past_its_limit_and_the_health_shows_it_and_stays_ready(
    checked, heartbeat, address, tmp_path
):
    probe_on_schedule(checked.launches)
    now = checked.launches.now()
    beats, sender = heartbeat(TAKEN, TAKEN, TAKEN)

    def said(at):
        """What the health answer gives, and what the heartbeat sent, once both clients have one
        made `at`."""
        for client in ("client-a", "client-b"):
            to = tmp_path / f"{client}-{at.isoformat()}"
            given = ["--hashes", str(checked.paths["hashes"]), "--client", client, "--to", str(to)]
            assert main(given, now=lambda: at) == 0
        return beat()

    def beat():
        before = len(sender.sent)
        beats.beat(health_of(checked.served))
        status, answer = health_answer(checked)
        return status, answer["credential_ages"], [each.url for each in sender.sent[before:]]

    assert beat() == (200, "passed", [address])
    times_beside(checked.paths["hashes"]).unlink()
    assert beat() == (200, "couldn't check", [])
    assert said(now - ROTATION_AGE) == (200, "failed", [f"{address}/fail"])
    assert said(now) == (200, "passed", [address])
