"""Two made-up clients that the kit has put on a server each, from settings files with the same
images: a server serves one client today. Their settings and their secrets differ."""

from dataclasses import dataclass, replace

import pytest

from tests.landlord.server_kit.conftest import (
    BUCKETS_FILE,
    SECRETS,
    FakeBitwarden,
    World,
    buckets_table,
    world_for,
)

FIRST, SECOND = "testclient", "secondclient"
# What the second client's settings file gives in place of each text of the first's.
CHANGES = (
    (FIRST, SECOND),
    ("10.240.250.", "10.240.240."),
    ("10.240.251.", "10.240.241."),
    ("192.0.2.10", "192.0.2.20"),
    ("00000000-0000-4000-8000-", "11111111-1111-4111-8111-"),
    ("member.example.test", "second.example.test"),
    ("change-manager.example.test", "second-manager.example.test"),
    ("pass_every = 30", "pass_every = 45"),
)
MADE_UP, THE_SECONDS = "MadeUp", "Second"
# The made-up Coolify takes one token, whoever's it is.
SHARED = "coolify_token"


@dataclass
class TwoClients:
    first: World
    second: World

    def __iter__(self):
        return iter((self.first, self.second))


@pytest.fixture
def clients(tmp_path, capsys, changed_settings):
    text = changed_settings().read_text()
    worlds = []
    for name, changes in ((FIRST, ()), (SECOND, CHANGES)):
        for old, new in changes:
            assert old in text, old
            text = text.replace(old, new)
        folder = tmp_path / name
        folder.mkdir()
        (folder / "server.toml").write_text(text)
        world = world_for(folder, capsys, folder / "server.toml")
        world.coolify.person_adds_destinations()
        worlds.append(world)
    first, second = worlds
    second.server.persons_files[BUCKETS_FILE] = buckets_table(SECOND)
    held = {
        name: value if name == SHARED else value.replace(MADE_UP, THE_SECONDS)
        for name, value in SECRETS.items()
    }
    second.bitwarden = FakeBitwarden(held)
    second.kit = replace(second.kit, read_secrets=second.bitwarden.read)
    for world in worlds:
        code, lines, _ = world.run()
        assert code == 0, lines[-2:]
    return TwoClients(first, second)
