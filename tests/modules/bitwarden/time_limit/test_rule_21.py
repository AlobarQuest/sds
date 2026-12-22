"""Rule 21, the Bitwarden adapter's part: the real SDK's call to a server that never answers, or
answers a byte at a time, is couldn't check at the time limit, and nothing else waits for it."""

import base64
import gc
import secrets
import subprocess
import sys
import threading
import time
import uuid
from functools import partial

import pytest

from sds.identity_and_secrets.store import Read, read
from sds.identity_and_secrets.values import SecretValue
from sds.modules.bitwarden.sdk import real_sdk
from sds.modules.bitwarden.stoppable import StoppableSdk
from tests.fakes.slow_server.conftest import ADDRESS, Beating, SlowServer
from tests.identity_and_secrets.placed_file.conftest import source_of
from tests.modules.bitwarden.conftest import made

__all__ = ["made"]

LIMIT = 2.0
SOON = 10.0
# The start of a TLS record that says 16,384 bytes follow, so a client reads on for all of them.
A_RECORD = b"\x16\x03\x03\x40\x00\x02"

# Stands where the SDK's process does, and takes over half the limit to answer each command.
SLOW_TO_ANSWER = """
import sys, time
sys.stdin.readline()
for _ in sys.stdin:
    time.sleep(1.2)
    print('"done"', flush=True)
"""

SLOW = {"never answers": (b"", b""), "a byte at a time": (A_RECORD, b"\x00")}


@pytest.fixture
def real_token():
    """A made-up token the SDK takes as one, so it goes on to ask the server."""
    key = base64.b64encode(secrets.token_bytes(16)).decode()
    return source_of(SecretValue(f"0.{uuid.uuid4()}.madeupsecret{secrets.token_hex(8)}:{key}"))


@pytest.mark.parametrize(("first", "byte"), SLOW.values(), ids=SLOW.keys())
def test_rule_21_a_slow_bitwarden_is_couldnt_check_at_the_limit_and_nothing_else_waits(
    made, real_token, first, byte
):
    with SlowServer(first, byte) as server, Beating() as beating:
        address = f"https://{ADDRESS}:{server.port}"
        store = made.store(
            token=real_token,
            api_url=f"{address}/api",
            identity_url=f"{address}/identity",
            sdk=partial(real_sdk, time_limit=LIMIT),
        )
        start = time.monotonic()
        answer = read(store, made.client, "database_password")
        assert LIMIT <= time.monotonic() - start < SOON
        # The login reached the server, so it's the server the limit ended the wait for, and the
        # process that asked is gone.
        assert server.asked
        assert server.left.wait(SOON)
    assert answer.answer is Read.COULDNT_CHECK
    assert "TimeoutError" in answer.reason
    assert beating.longest < LIMIT / 2


def test_rule_21_a_call_waiting_its_turn_waits_no_longer_than_the_limit():
    with SlowServer() as server:
        address = f"https://{ADDRESS}:{server.port}"
        sdk = real_sdk(address, address, LIMIT)
        inner = sdk._client.inner
        with inner._turn:
            start = time.monotonic()
            with pytest.raises(TimeoutError):
                sdk.login("made-up")
            assert LIMIT <= time.monotonic() - start < SOON
        assert server.asked == []


def test_rule_21_a_call_that_waited_its_turn_still_has_its_whole_limit(monkeypatch):
    monkeypatch.setattr(
        "sds.modules.bitwarden.stoppable.COMMAND", (sys.executable, "-I", "-c", SLOW_TO_ANSWER)
    )
    sdk = StoppableSdk("{}", LIMIT)
    answers = []
    calls = [
        threading.Thread(target=lambda: answers.append(sdk.run_command("{}"))) for _ in range(2)
    ]
    start = time.monotonic()
    for call in calls:
        call.start()
    for call in calls:
        call.join()
    assert answers == ["done", "done"]
    # Together they took longer than the limit, which is each one's own.
    assert time.monotonic() - start > LIMIT


def test_rule_21_the_process_ends_with_the_client_that_started_it(monkeypatch):
    started = []

    class Kept(subprocess.Popen):
        def __init__(self, *arguments, **options):
            super().__init__(*arguments, **options)
            started.append(self)

    monkeypatch.setattr(subprocess, "Popen", Kept)
    nowhere = f"https://{ADDRESS}:9"
    sdk = real_sdk(nowhere, nowhere)
    with pytest.raises(Exception):
        sdk.get("00000000-0000-4000-8000-000000000001")
    [process] = started
    assert process.poll() is None
    del sdk
    gc.collect()
    assert process.poll() is not None
