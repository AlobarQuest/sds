"""A landlord's check of the running release, on the real list, records, note, and heartbeat, over a
fake Docker and a made-up GitHub and Healthchecks under the outbound guard. Every commit, digest,
name, and address is made up."""

import json
import secrets
from dataclasses import dataclass, field
from datetime import timedelta
from functools import partial
from pathlib import Path
from typing import Any

import pytest

from sds.checks.release_list import CHANGE_MANAGER, IMAGES, INSTANCE, LANDLORD
from sds.identity_and_secrets.outbound import Reply
from sds.identity_and_secrets.placed_file import PlacedFile
from sds.landlord import created
from sds.landlord.approved_releases import ApprovedReleases, ListAddress
from sds.landlord.client_list import ClientList
from sds.landlord.heartbeat import Heartbeat
from sds.landlord.release_note import RELEASE_NOTE
from sds.landlord.running_parts import running_parts
from sds.landlord.running_release import RunningRelease
from tests.fakes.docker.conftest import FakeDocker, FakeProxy
from tests.landlord.conftest import LIST, Sent, fake_launches, json_reply, outbound
from tests.landlord.health.conftest import place_address

REPOSITORY = "made-up-owner/sds"
LIST_FILE = "deploy/releases.toml"
RAW = f"https://raw.githubusercontent.com/{REPOSITORY}/main/{LIST_FILE}"
COMMITS = f"https://api.github.com/repos/{REPOSITORY}/commits"
LANDLORDS = "landlord-madeupservice1"
HOUR = 3600


def commit_of(number):
    return f"{number:040x}"


def digest_of(number, image):
    return f"sha256:{number:02x}{IMAGES.index(image):02x}" + "0" * 60


def entry(number):
    lines = [f'commit = "{commit_of(number)}"', "date = 2026-12-01", "[release.images]"]
    lines += [f'{image} = "{digest_of(number, image)}"' for image in IMAGES]
    return "\n".join(["[[release]]", *lines, ""])


@dataclass
class Outside:
    """GitHub, with the list `listed` and the branch's commits `merged`, newest first, each with the
    files it changed; and Healthchecks. `answers` stands in for the reply at an address."""

    listed: str = entry(1)
    merged: list[tuple[str, list[str]]] = field(default_factory=lambda: [(commit_of(1), ["a"])])
    answers: dict = field(default_factory=dict)
    sent: list[Sent] = field(default_factory=list)
    beats: list[tuple[str, str]] = field(default_factory=list)
    caps: dict = field(default_factory=dict)

    def __call__(self, method, url, headers, body, timeout, largest_body=None):
        self.sent.append(Sent(method, url, dict(headers), body or b""))
        address, _, query = url.partition("?")
        self.caps[address] = largest_body
        if "/ping/" in address:
            self.beats.append(
                (address.partition("/ping/")[2].partition("/")[2], self.sent[-1].body.decode())
            )
        if address in self.answers:
            answer = self.answers[address]
            if isinstance(answer, Exception):
                raise answer
            return answer
        if "/ping/" in address:
            return Reply(200, b"OK")
        if address == RAW:
            return Reply(200, self.listed.encode())
        if address == COMMITS:
            return self._commits(dict(each.split("=") for each in query.split("&")))
        files = dict(self.merged)[address.removeprefix(f"{COMMITS}/")]
        given = {"sha": address.rsplit("/", 1)[1], "files": [{"filename": f} for f in files]}
        return json_reply(200, given)

    def _commits(self, asked):
        assert asked["sha"] == "main"
        ids = [commit for commit, _ in self.merged]
        parents = dict(zip(ids, [*ids[1:], None], strict=True))
        shown = [c for c, files in self.merged if "path" not in asked or LIST_FILE in files]
        size, page = int(asked["per_page"]), int(asked["page"])
        return json_reply(
            200,
            [
                {"sha": c, "parents": [{"sha": parents[c]}] if parents[c] else []}
                for c in shown[size * (page - 1) : size * page]
            ],
        )


@dataclass
class World:
    folder: Path
    docker: FakeDocker
    outside: Outside
    launches: Any
    address: str
    check: RunningRelease = field(init=False)

    def __post_init__(self):
        self.restart()

    @property
    def note(self):
        return self.folder / "state" / RELEASE_NOTE

    @property
    def journal(self):
        return self.launches.journal

    def restart(self, limit=timedelta(days=1)):
        """The landlord started again on the same state."""
        guard = outbound(self.outside)
        served = ClientList(self.folder / "clients.toml", self.folder / "state", self.journal, ())
        self.check = RunningRelease(
            ApprovedReleases(ListAddress(REPOSITORY, "main", LIST_FILE), guard),
            partial(running_parts, self.docker, served, self.journal),
            self.note,
            limit,
            Heartbeat(PlacedFile(self.folder / "release-address"), guard, heartbeat="made up"),
            self.launches.now,
        )

    def runs(self, container, number, image):
        name = f"registry.example.test/{image}@{digest_of(number, image)}"
        self.docker.others[container] = FakeProxy({}, image=name)

    def beat(self, hours=0):
        """One pass, `hours` on: what its heartbeat sent, its signal and its body, or None."""
        self.launches.now.move(hours * HOUR)
        self.outside.beats.clear()
        self.check.check_on_schedule()
        assert len(self.outside.beats) <= 1
        return self.outside.beats[0] if self.outside.beats else None


@pytest.fixture
def world(tmp_path):
    """Every part on release 1, the one approved, and the weekly count already said."""
    docker = FakeDocker(tmp_path / "docker")
    launches = fake_launches(tmp_path, docker=docker)
    (tmp_path / "clients.toml").write_text(LIST)
    address = f"https://healthchecks.example.test/ping/{secrets.token_hex(16)}"
    place_address(tmp_path / "release-address", address)
    world = World(tmp_path, docker, Outside(), launches, address)
    world.runs(LANDLORDS, 1, LANDLORD)
    for client in ("client-a", "client-b"):
        uuid = f"manager{client[-1]}1"
        record = created.created_record(client, created.CHANGE_MANAGER, uuid, 1, 1)
        launches.journal.write_created(f"{client}-change-manager", record)
        world.runs(f"{client}-instance", 1, INSTANCE)
        world.runs(f"{uuid}-20261222", 1, CHANGE_MANAGER)
    first = world.beat()
    assert first is not None and first[0] == "" and first[1].startswith("0 merges")
    return world


def note_of(world):
    return json.loads(world.note.read_bytes())
