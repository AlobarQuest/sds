"""Two made-up clients on one server, each with a settings file of its own. The files agree on what
every client on a server shares, and pin the same images. The rest of their settings, and their
secrets, differ."""

from dataclasses import dataclass, replace

import pytest

from tests.landlord.server_kit.conftest import SECRETS, FakeBitwarden, FakeServer, World, world_for

FIRST, SECOND = "testclient", "secondclient"
FIRSTS_ID, SECONDS_ID = "00000000-0000-4000-8000-", "11111111-1111-4111-8111-"
# What the second client's settings file gives in place of each text of the first's.
CHANGES = (
    (FIRST, SECOND),
    ("10.240.250.", "10.240.240."),
    ("10.240.251.", "10.240.241."),
    ("10.240.249.", "10.240.239."),
    (FIRSTS_ID, SECONDS_ID),
    ("member.example.test", "second.example.test"),
    ("change-manager.example.test", "second-manager.example.test"),
    ("pass_every = 30", "pass_every = 45"),
    ("made-up-client", "second-bucket"),
)
# The ends of the IDs that both files give: the organization, the landlord's project, and what's in
# it for the landlord itself.
SHARED_IDS = ("0001", "0010", "0011", "0012", "0100", "0102", "0211", "0212")
MADE_UP, THE_SECONDS = "MadeUp", "Second"
INSTANCES_BEAT = "ping/made-up-instance", "ping/second-instance"
# The secrets of the landlord's own.
SHARED = (
    "coolify_token",
    "github_app_key",
    "landlord_heartbeat_address",
    "landlord_release_heartbeat_address",
    "landlord_bucket_access_key_id",
    "landlord_bucket_secret_access_key",
)
SECONDS_SECRETS = {
    name: value if name in SHARED else value.replace(MADE_UP, THE_SECONDS).replace(*INSTANCES_BEAT)
    for name, value in SECRETS.items()
}


@dataclass
class TwoClients:
    first: World
    second: World

    def __iter__(self):
        return iter((self.first, self.second))

    @property
    def server(self):
        return self.first.server

    @property
    def landlord(self):
        [name] = self.server.named("landlord-")
        return self.server.boxes[name]


def seconds_text(text):
    """The second client's settings file, from the first's."""
    for old, new in CHANGES:
        assert old in text, old
        text = text.replace(old, new)
    for end in SHARED_IDS:
        shared = f"{end:0>12}"
        assert f"{SECONDS_ID}{shared}" in text, end
        text = text.replace(f"{SECONDS_ID}{shared}", f"{FIRSTS_ID}{shared}")
    return text


@pytest.fixture
def empty(tmp_path, capsys, changed_settings):
    """A server the kit hasn't run on, and both clients' settings files, where a person has done
    their part in Coolify."""
    text = changed_settings(optional=True).read_text()
    server, worlds = FakeServer(), []
    server.persons_files = {}
    for name, given in ((FIRST, text), (SECOND, seconds_text(text))):
        path = tmp_path / f"{name}.toml"
        path.write_text(given)
        world = world_for(tmp_path, capsys, path, server, server.coolify)
        world.coolify.person_adds_destinations(name)
        worlds.append(world)
    first, second = worlds
    second.bitwarden = FakeBitwarden(dict(SECONDS_SECRETS))
    second.kit = replace(second.kit, read_secrets=second.bitwarden.read)
    first.others, second.others = [second], [first]
    return TwoClients(first, second)


@pytest.fixture
def clients(empty):
    """Both clients on the server, the first one first."""
    for world in empty:
        code, lines, _ = world.run()
        assert code == 0, lines[-2:]
    return empty
