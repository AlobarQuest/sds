"""Bitwarden's SDK in a process of its own, where a call can be stopped at a time limit (rules 21,
23).

A `StoppableSdk` stands where the SDK's native client does, inside `bitwarden_sdk`'s own
`BitwardenClient`, and passes each command to the process `sdk_child` runs, over a pipe. The process
starts at the first command and keeps the login for the next, one command at a time. A command
waits for its turn no longer than the limit, and then is never sent. Once it has its turn it has the
whole limit, the process's start included, so an earlier slow command never cuts it short. One that
isn't answered by then raises `TimeoutError`, and the process is killed: whether Bitwarden did what
was asked isn't known. A process that ended answers nothing more, so each later command raises
`SdkEnded`, and the account builds a new client and logs in again. The process ends with the client
that started it.
"""

import json
import subprocess
import sys
import threading
import weakref
from typing import Final

from bitwarden_sdk import BitwardenClient, ClientSettings

from sds.identity_and_secrets.time_limit import TimeLimit

# -I: neither the environment nor the current directory chooses the code that runs.
COMMAND: Final = (sys.executable, "-I", "-m", "sds.modules.bitwarden.sdk_child")


class SdkEnded(Exception):
    """The SDK's process ended without a reply."""


class StoppableSdk:
    def __init__(self, settings: str, limit: float) -> None:
        self._settings = settings
        self._limit = limit
        self._turn = threading.Lock()
        self._process: subprocess.Popen[str] | None = None

    def run_command(self, command: str) -> str:
        """The SDK's reply to `command`, both the SDK's own JSON."""
        if not self._turn.acquire(timeout=self._limit):
            raise TimeoutError("the SDK was busy past the time limit")
        try:
            limit = TimeLimit(self._limit)
            return limit.run(lambda: self._exchange(command, limit))
        finally:
            self._turn.release()

    def _exchange(self, command: str, limit: TimeLimit) -> str:
        starting = self._process is None
        process = self._process or self._started()
        limit.stops(process.kill)
        if starting:
            _write(process, self._settings)
        _write(process, command)
        assert process.stdout is not None
        line = process.stdout.readline()
        if not line.endswith("\n"):
            raise SdkEnded("the SDK's process ended without a reply")
        return json.loads(line)

    def _started(self) -> subprocess.Popen[str]:
        self._process = subprocess.Popen(
            COMMAND,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            encoding="ascii",
        )
        weakref.finalize(self, _end, self._process)
        return self._process


def _write(process: subprocess.Popen[str], text: str) -> None:
    assert process.stdin is not None
    try:
        process.stdin.write(json.dumps(text) + "\n")
        process.stdin.flush()
    except OSError:
        raise SdkEnded("the SDK's process ended before it was asked") from None


def _end(process: subprocess.Popen[str]) -> None:
    process.kill()
    process.wait()
    for pipe in (process.stdin, process.stdout):
        assert pipe is not None
        try:
            pipe.close()
        except OSError:
            # Not swallowed: closing flushes what a killed process never read, which goes nowhere.
            continue


class StoppableClient(BitwardenClient):
    """The SDK's own client, with its native part in a process of its own. The SDK's constructor
    does nothing but build that part."""

    def __init__(self, settings: ClientSettings, limit: float) -> None:
        self.inner = StoppableSdk(json.dumps(settings.to_dict()), limit)
