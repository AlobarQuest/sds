"""What the kit's steps share: the settings, the server, Coolify, the secrets, and what one step
finds that a later one needs. A step gives whether it changed anything, and raises `StopRun` where
the run can't go on: failed, couldn't check, or a person's step, which it names. Every step looks
before it acts, so a run after a stop goes on from there, and a run with nothing left to do changes
nothing (rules 15, 21)."""

import json
import time
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

from kit_coolify import KitsCoolify
from kit_derived import Names
from kit_server import Details, Server
from kit_settings import KitSettings

from sds.checks.result import Answer
from sds.identity_and_secrets.values import SecretValue
from sds.landlord.clients import Share

# How long something the kit started may take to show, and how often it looks (rule 21).
WAIT: Final = 300.0
PAUSE: Final = 3.0
PYTHON: Final = "/app/.venv/bin/python"
# Exits 0 only when the address answers 200.
ANSWERS: Final = (
    "import sys, urllib.request as u; sys.exit(u.urlopen(sys.argv[1], timeout=10).status != 200)"
)
EXEC_LIMIT: Final = 60.0
EXEC_CAP: Final = 4096
EXIT_CODES: Final = {Answer.PASSED: 0, Answer.FAILED: 1, Answer.COULDNT_CHECK: 3}


def say(**line: object) -> None:
    """Prints one JSON line (Code Brain 3), leaving out what's empty. It never holds a secret."""
    print(json.dumps({key: value for key, value in line.items() if value != ""}), flush=True)


class StopRun(Exception):
    """The run stops here. `person` is what a person does before the next run, if anything. No text
    here holds a secret."""

    def __init__(self, answer: Answer, reason: str, person: str = "") -> None:
        super().__init__(reason)
        self.answer = answer
        self.reason = reason
        self.person = person


def failed(reason: str) -> StopRun:
    return StopRun(Answer.FAILED, reason)


def couldnt_check(reason: str) -> StopRun:
    return StopRun(Answer.COULDNT_CHECK, reason)


def a_persons_step(reason: str, person: str) -> StopRun:
    return StopRun(Answer.COULDNT_CHECK, reason, person)


@dataclass
class Kit:
    settings: KitSettings
    server: Server
    # Builds Coolify's adapter on its token, once the secrets are read.
    coolify_with: Callable[[SecretValue], KitsCoolify]
    # Reads the secrets of the names it's given, and no other.
    read_secrets: Callable[[KitSettings, Collection[str]], Mapping[str, SecretValue]]
    # The server's own files, `/` but in a test.
    root: Path = Path("/")
    sleep: Callable[[float], None] = time.sleep
    now: Callable[[], float] = time.monotonic
    clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    secrets: Mapping[str, SecretValue] = field(default_factory=dict)
    # Coolify's uuids of the client's project and of each network's destination, by its name.
    project: str = ""
    destinations: Mapping[str, str] = field(default_factory=dict)
    # The landlord's and the record's containers, by the names Coolify gives them.
    landlord: str = ""
    record: str = ""
    # The other clients' settings, each from its own file.
    others: Sequence[KitSettings] = ()
    # What a person still has to do once the run is done, if anything.
    left: str = ""

    def also_left(self, what: str) -> None:
        """Adds one more thing a person still has to do, after the others."""
        self.left = "; and ".join(each for each in (self.left, what) if each)

    @property
    def names(self) -> Names:
        return Names(self.settings.name)

    @property
    def coolify(self) -> KitsCoolify:
        return self.coolify_with(self.secrets["coolify_token"])

    def until[Found](self, what: str, look: Callable[[], Found | None]) -> Found:
        """What `look` gives once it gives anything, looking until `WAIT` has passed."""
        end = self.now() + WAIT
        while (found := look()) is None:
            if self.now() >= end:
                raise couldnt_check(f"{what} didn't show within {WAIT:.0f} seconds: run this again")
            self.sleep(PAUSE)
        return found

    def runs(self, container: str) -> Details | None:
        """The container's details once it's there and running, or None."""
        found = self.server.details(container)
        return found if found is not None and found.running else None

    def answers(self, container: str, address: str) -> None:
        """Waits until `address`, asked from inside the container, answers 200."""

        def look() -> bool | None:
            if self.runs(container) is None:
                return None
            command = (PYTHON, "-c", ANSWERS, address)
            ran = self.server.execute(container, command, "/", EXEC_LIMIT, EXEC_CAP)
            return True if ran.exit_code == 0 else None

        self.until(f"an answer from {container} (its reason is in `docker logs {container}`)", look)

    def execute(self, container: str, command: tuple[str, ...], what: str) -> None:
        if self.server.execute(container, command, "/", EXEC_LIMIT, EXEC_CAP).exit_code != 0:
            raise failed(f"{what} failed in {container}")


def check_runs_as_given(found: Details, image: str, limits: Share) -> None:
    """Stops when a standing container isn't of the pinned image or the limits the settings give.
    The kit creates; moving a standing part to another version is a release's work."""
    if found.image != image:
        raise failed(f"{found.name} runs another image than the settings pin; it's left as it is")
    if (found.cpu_millicores, found.memory_mib) != (limits.cpu_millicores, limits.memory_mib):
        raise failed(f"{found.name} has other limits than the settings give; it's left as it is")
