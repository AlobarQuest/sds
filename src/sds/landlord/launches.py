"""What every launch ask shares: the launches' settings and vendors, each launch's name and labels,
one lock for each launch, which containers are the landlord's own, which launch belongs to the
asking client, the caps on a read-out, and removing a launch.

A launch is one container and one network of its own, each named the launch's name and labelled
with its client, work, round, number, repository, commit, limits, and expiry (D-163). Whose a
launch is, and when it expires, come from these labels, the landlord's own, never from an ask
(rule 18). The name is a fingerprint of the client, work, round, and number, so the same start
names the same launch, and one client's name never stands for another's launch.

A container is the landlord's own only when its kind's label and its name both say so
(`is_the_landlords`): an image's own `LABEL` lines can give a container any label, and never a name.
"""

import hashlib
import itertools
import json
import re
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from ipaddress import IPv4Address, IPv4Network
from typing import Final

from sds.checks.result import Result
from sds.identity_and_secrets.landlord_launch import ENDED_STATUS, LAUNCH_KEY, NAME_KEYS
from sds.identity_and_secrets.landlord_launch_run import RUNNING_STATUS
from sds.landlord.answers import Answer, refused
from sds.landlord.docker import MIB
from sds.landlord.journal import CLIENT, ENDED, STATUS, STEPS, UNKNOWN, Journal, JournalError
from sds.landlord.logs import log
from sds.landlord.vendors import Container, Docker, MembersCode

LABEL: Final = "sds.landlord"
ENDED_OR_EXPIRED: Final = "the launch has ended or is past its time limit"
KIND_LAUNCH: Final = "launch"
KIND_PROBE: Final = "probe"
KIND_MIGRATION: Final = "migration"
KIND_PROOF: Final = "proof"
# The network of a build of an app's image (`app_images`).
KIND_APP_BUILD: Final = "app-build"
CLIENT_LABEL: Final = f"{LABEL}.client"
WORK_LABEL: Final = f"{LABEL}.work"
ROUND_LABEL: Final = f"{LABEL}.round"
NUMBER_LABEL: Final = f"{LABEL}.number"
REPOSITORY_LABEL: Final = f"{LABEL}.repository"
COMMIT_LABEL: Final = f"{LABEL}.commit"
CPU_LABEL: Final = f"{LABEL}.cpu-millicores"
MEMORY_LABEL: Final = f"{LABEL}.memory-mib"
EXPIRES_LABEL: Final = f"{LABEL}.expires-at"
# A launch's name, as `launch_name` gives it.
LAUNCH_NAME: Final = re.compile(r"launch-[0-9a-f]{32}")
# A migration's run's name, as `migrations.run_name` gives it.
MIGRATION_NAME: Final = re.compile(r"migration-[0-9a-f]{32}")
# An app's image's build's name, as `app_sources.OwnApp` gives it.
APP_BUILD_NAME: Final = re.compile(r"app-build-[0-9a-f]{32}")
# The name of a backup's proof's container, as `backup_proof` makes it.
PROOF_NAME: Final = re.compile(r"proof-[0-9a-f]{32}")
# What a probe's name is, before its launch's: one on the launch's network, and its control.
# What has the proxy read Docker again is named as the first (`wake_proxy`).
PROBE_PREFIX: Final = "probe-"
CONTROL_PREFIX: Final = "control-"
LOCK_TAKEN: Final = "its lock is taken, so it's left for the next pass"
# The member's copy in a launch: every path an ask names is under it.
MEMBERS_COPY: Final = "/work"


@dataclass(frozen=True)
class ReadCaps:
    """The most a read-out goes through in a launch's copy, ignored files and all: the bytes its
    files hold and its paths' names and links' targets take together, its entries, folders among
    them, and the seconds it takes."""

    most_bytes: int
    most_entries: int
    seconds: int


# Room for a member with its dependencies installed.
DEFAULT_READ_CAPS: Final = ReadCaps(most_bytes=2048 * MIB, most_entries=250_000, seconds=120)
# The code's own most for each, which a setting can only narrow.
MOST_READ_CAPS: Final = ReadCaps(most_bytes=8192 * MIB, most_entries=1_000_000, seconds=600)


@dataclass(frozen=True)
class Target:
    """An address and a port that a probe tries to connect to."""

    address: IPv4Address
    port: int

    def __str__(self) -> str:
        return f"{self.address}:{self.port}"


@dataclass(frozen=True)
class Probed:
    """What the last probe of the firewall's rules found, and when."""

    result: Result
    at: datetime


@dataclass(frozen=True)
class LaunchSettings:
    """The range a launch's network is cut from (D-161), and what a probe tries from it: a port of
    the server's own and one Docker publishes, at the server's address, and a private address with
    its port (D-164), with the probe's image, pinned by its digest; the images a launch may start
    from, each pinned so (rule 33); the public DNS servers a launch
    asks, since it reaches no private one; and the caps on a read-out."""

    launch_range: IPv4Network
    server: IPv4Address
    probe_port: int
    published_port: int
    private_target: Target
    probe_image: str
    launch_images: tuple[str, ...]
    dns: tuple[str, ...]
    read_caps: ReadCaps = DEFAULT_READ_CAPS


@dataclass
class Launches:
    docker: Docker
    code: MembersCode
    journal: Journal
    settings: LaunchSettings
    now: Callable[[], datetime]
    # The step running in each launch, if any, in this process.
    running: dict[str, int] = field(default_factory=dict)
    # Each migration this process is building or running, and each app's image it's building, by its
    # name: its client, and the limits it takes of its share.
    migrating: dict[str, tuple[str, int, int]] = field(default_factory=dict)
    # The newest deploy ask of each app the landlord builds, of those whose checks passed, by its
    # build's name: its place in the order the asks came in, and its commit.
    asked_for: dict[str, tuple[int, str]] = field(default_factory=dict)
    _places: Iterator[int] = field(default_factory=itertools.count)
    _locks: dict[str, threading.Lock] = field(default_factory=dict)
    _locks_lock: threading.Lock = field(default_factory=threading.Lock)
    networks_lock: threading.Lock = field(default_factory=threading.Lock)
    # What the last probe found, a start's or the schedule's; none before the first.
    probed: Probed | None = None

    def next_place(self) -> int:
        """The place of an ask that came in now, after that of each one before it."""
        return next(self._places)

    def lock(self, launch: str) -> threading.Lock:
        """One lock for each launch: the asks on one launch take turns."""
        with self._locks_lock:
            return self._locks.setdefault(launch, threading.Lock())

    @contextmanager
    def lock_if_free(self, name: str) -> Iterator[bool]:
        """Holds the lock `name` when nothing else does, and gives whether it's held: the reaper's
        way to take a lock, which never waits on one client's ask."""
        lock = self.lock(name)
        held = lock.acquire(blocking=False)
        try:
            yield held
        finally:
            if held:
                lock.release()


def launch_name(client: str, names: dict[str, object]) -> str:
    """The launch's name: a fingerprint of the client and the work, round, and number."""
    given = json.dumps([client, *(names[key] for key in NAME_KEYS)])
    return "launch-" + hashlib.sha256(given.encode()).hexdigest()[:32]


def is_a_launch_name(name: str) -> bool:
    return LAUNCH_NAME.fullmatch(name) is not None


def is_a_run_name(name: str) -> bool:
    return MIGRATION_NAME.fullmatch(name) is not None


def _is_probed(network: str) -> bool:
    """Whether `network` is named as one the landlord probes: a launch's, or a build's."""
    return (
        is_a_launch_name(network)
        or is_a_run_name(network)
        or APP_BUILD_NAME.fullmatch(network) is not None
    )


def is_the_landlords(container: Container) -> bool:
    """Whether the landlord made the container: a launch, a migration's run, a probe, or a backup's
    proof, by its label and its name both. What the reaper removes, and what counts against a
    client's share when it's labelled with its client, as a proof isn't. A network of a launch's, or
    of a build, is the landlord's by the same two."""
    kind, name = container.labels.get(LABEL), container.name
    if kind == KIND_LAUNCH:
        return is_a_launch_name(name)
    if kind == KIND_MIGRATION:
        return is_a_run_name(name)
    if kind == KIND_APP_BUILD:
        return APP_BUILD_NAME.fullmatch(name) is not None
    if kind == KIND_PROOF:
        return PROOF_NAME.fullmatch(name) is not None
    if kind == KIND_PROBE:
        return any(
            name.startswith(prefix) and _is_probed(name.removeprefix(prefix))
            for prefix in (PROBE_PREFIX, CONTROL_PREFIX)
        )
    return False


def expiry_of(container: Container) -> datetime | None:
    try:
        expiry = datetime.fromisoformat(container.labels.get(EXPIRES_LABEL, ""))
    except ValueError:
        # Not swallowed: a launch whose expiry can't be read is taken as expired, by the caller.
        return None
    return expiry if expiry.utcoffset() is not None else None


def is_expired(container: Container, now: datetime) -> bool:
    expiry = expiry_of(container)
    return expiry is None or expiry <= now


def owned(launches: Launches, client: str, launch: str) -> Container | Answer:
    """The launch `launch` names when it's one the landlord created for `client` and it stands;
    otherwise the answer: gone (410) for the client's launch that has ended or expired, which an
    expired one is removed for first, and the one refusal for any other name. The caller holds
    the launch's lock."""
    container = launches.docker.inspect(launch)
    record = launches.journal.read(launch)
    if container is not None and is_a_launch_of(container, client):
        ended = record is not None and record.get(ENDED) is True
        if not ended and not is_expired(container, launches.now()):
            return container
        remove_launch(launches, container, ENDED_OR_EXPIRED)
    if record is not None and record.get(CLIENT) == client:
        return Answer(ENDED_STATUS, {LAUNCH_KEY: launch}, launch)
    return refused(launch)


def remove_launch(launches: Launches, container: Container, why: str) -> None:
    """Names the launch in the log, saying `why` (rule 25); records it as ended, so it's never
    started again; and then removes its container and its network. A removal that fails part way
    is finished by asking again or by the reaper. An ended launch's steps are forgotten, since it
    answers only gone from then on; so a damaged record, logged, never keeps a launch standing: it's
    replaced by one that says it ended."""
    log(f"removing: {why}", name=container.name)
    client = container.labels.get(CLIENT_LABEL, "")
    try:
        record = launches.journal.read(container.name) or new_record(client)
    except JournalError as error:
        # Not swallowed: logged, and nothing the record held is needed once the launch has ended.
        log("its record is damaged, so it's replaced", name=container.name, reason=str(error))
        record = new_record(client)
    launches.journal.write(container.name, record | {ENDED: True, STEPS: {}})
    launches.docker.remove_container(container.name)
    launches.docker.remove_network(container.name)


def new_record(client: str) -> dict[str, object]:
    """A launch's record as it's started: the client's, not ended, and no step done."""
    return {CLIENT: client, ENDED: False, STEPS: {}}


def is_a_launch_of(container: Container, client: str) -> bool:
    labels = container.labels
    return labels.get(LABEL) == KIND_LAUNCH and labels.get(CLIENT_LABEL) == client


def unsettled(launches: Launches, launch: str) -> str | None:
    """Why the launch's state is unknown, or None: its record holds a step marked as running that
    this process doesn't run, one the landlord was doing when it restarted, which may still run in
    the launch; or a step kept as one whose effect on the launch is unknown, such as a command
    whose exec Docker dropped, which may still run."""
    record = launches.journal.read(launch) or {}
    running = launches.running.get(launch)
    for step, kept in record.get(STEPS, {}).items():
        if kept.get(STATUS) == RUNNING_STATUS and step != str(running):
            return "a step the landlord was doing when it restarted may still run"
        if kept.get(UNKNOWN) is True:
            return f"step {step}'s result is unknown, so the launch's state is too"
    return None
