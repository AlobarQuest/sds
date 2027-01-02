"""A landlord with an app it made and builds itself, served as `tests.landlord.conftest` serves one.
Its fake hosting runs what it's told to: a start puts up a container of the image the app names, in
place of the one before. Nothing here is real."""

import json
import secrets
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import pytest

from sds.identity_and_secrets.landlord_create_app import CREATE_APP_PATH
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.identity_and_secrets.landlord_migrate import MIGRATE_PATH
from sds.landlord.app_sources import own_app
from sds.landlord.coolify_labels import APP_LABEL
from sds.landlord.created import DATABASE, created_record
from sds.landlord.docker_moving import HEALTHY
from sds.landlord.pace import Pace
from sds.landlord.settings import MigrationSettings
from sds.landlord.vendors import Container
from tests.landlord.conftest import (
    COMMIT,
    FakeCode,
    FakeTokens,
    fake_launches,
    running_landlord,
)
from tests.landlord.creates.conftest import HOSTED_LIST, SUBNETS, app_body
from tests.landlord.migrate.conftest import DOCKERFILE, LIMITS, MigratingDocker, migrate_body
from tests.landlord.two_clients.conftest import EveryHosting

APP = "a-new-app"
FILES = {
    "Dockerfile": ("100644", DOCKERFILE),
    "app.json": ("100644", b'{"made-up": true}\n'),
}


class Ticks:
    """A clock that only a wait moves on."""

    def __init__(self) -> None:
        self.at = 0.0
        self.pace = Pace(now=lambda: self.at, sleep=self._sleep)

    def _sleep(self, seconds: float) -> None:
        self.at += seconds


@dataclass
class OwnBuilt:
    """The running landlord, and the app it builds."""

    running: Any
    hosting: EveryHosting
    docker: MigratingDocker
    code: FakeCode
    ticks: Ticks

    def deploy(self, commit: str = COMMIT, *, client: str = "client-a") -> int:
        return self.answer(commit, client=client)[0]

    def answer(self, commit: str = COMMIT, *, client: str = "client-a") -> tuple[int, Any]:
        body = {"resource": APP, "commit": commit}
        status, reply = self.running.ask(DEPLOY_PATH, body, client=client)
        return status, json.loads(reply) if reply else None

    def migrate(self, commit: str = COMMIT, **changed: Any) -> int:
        body = migrate_body(app=APP, commit=commit, **changed)
        return self.running.ask(MIGRATE_PATH, body)[0]

    @property
    def launches(self) -> Any:
        return self.running.launches

    @property
    def own(self) -> Any:
        return own_app(self.launches.journal, "client-a", APP)

    def runs(
        self, image: str, image_id: str | None = None, health: Callable[[], str] = lambda: HEALTHY
    ) -> None:
        """Puts up the app's container from `image`, in place of the one before. Docker says
        `health` of it at each look."""
        uuid = self.own.uuid
        new = Container(
            name=f"{uuid}-120000000000",
            labels={APP_LABEL: uuid},
            running=True,
            image=image,
            id=secrets.token_hex(32),
            image_id=image_id or self.docker.image_ids[image],
        )
        self.docker.hosted = {new.id: new}
        self.docker.health_of = {new.id: health}

    @property
    def built(self) -> list[str]:
        """The commit of each build asked of Docker, in order."""
        return [each["image"].rpartition(":")[2] for each in self.docker.builds]

    @property
    def left(self) -> list[str]:
        """What's of the landlord's own beside the app's images: networks and containers."""
        return [n for n in (*self.docker.networks_, *self.docker.containers_) if n not in SUBNETS]


def own_built_landlord(tmp_path, limits: MigrationSettings | None = LIMITS):
    hosting = EveryHosting()
    code, docker, ticks = FakeCode(files=dict(FILES)), MigratingDocker(tmp_path / "d"), Ticks()
    docker.networks_ |= {name: (subnet, {}) for name, subnet in SUBNETS.items()}
    launches = fake_launches(tmp_path, docker=docker, code=code)
    serving = running_landlord(
        tmp_path, FakeTokens(), hosting, launches=launches, migrations=limits, pace=ticks.pace
    )
    return serving, hosting, docker, code, ticks


@pytest.fixture
def built(tmp_path) -> Iterator[OwnBuilt]:
    serving, hosting, docker, code, ticks = own_built_landlord(tmp_path)
    with serving as running:
        (tmp_path / "clients.toml").write_text(HOSTED_LIST)
        journal = running.launches.journal
        journal.write_created("a-database", created_record("client-a", DATABASE, "dbuuida1", 1, 1))
        assert running.ask(CREATE_APP_PATH, app_body())[0] == 200
        own = OwnBuilt(running, hosting, docker, code, ticks)
        hosting.starts = lambda app, image: own.runs(image)
        yield own


def commit_of(number: int) -> str:
    return f"{number:040x}"
