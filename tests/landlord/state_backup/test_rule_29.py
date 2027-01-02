"""Rule 29: a copy of the landlord's state taken while its records change loses nothing of them: an
app that it gives the client has with it where it's built from, if the landlord builds it, and an
app's move to the landlord's build is whole or says that it's under way."""

import os

import pytest

from sds.checks.result import Answer
from sds.identity_and_secrets.landlord_create_app import CREATE_APP_PATH
from sds.identity_and_secrets.landlord_deploy import DEPLOY_PATH
from sds.landlord import state_files
from sds.landlord.app_sources import new_image_name, own_app, source_record
from sds.landlord.build_moves import build_move_of
from sds.landlord.created import UUID, read_records
from sds.landlord.journal import APP_SOURCES, BUILD_MOVES, CREATED, Journal
from sds.landlord.state_files import StateFailed, StateFiles
from sds.landlord.vendors import AppBranch, AppSource
from tests.fakes.docker.conftest import FakeDocker
from tests.landlord.conftest import COMMIT, FakeTokens, fake_launches, running_landlord
from tests.landlord.creates.conftest import HOSTED_LIST, SUBNETS, CreatingHosting, app_body
from tests.landlord.move_build.conftest import NAME, OLD, moving_landlord
from tests.landlord.state_backup.conftest import passed

APP = "a-new-app"
AT = [CREATED, APP_SOURCES, BUILD_MOVES]


def just_before(monkeypatch, folder, does, *, times=1):
    """Has `does` done as the copy comes to read `folder`, the first `times` it does."""
    opens, left, is_doing = os.open, [None] * times, False

    def opening(path, *given, **named):
        nonlocal is_doing
        if left and not is_doing and os.path.basename(path) == folder:
            left.pop()
            is_doing = True
            does()
            is_doing = False
        return opens(path, *given, **named)

    monkeypatch.setattr(state_files.os, "open", opening)


@pytest.fixture
def creating(copying):
    """The landlord that copies its state, which creates apps too, and has each folder that a copy
    reads already."""
    running = copying.running
    running.paths["clients"].write_text(HOSTED_LIST)
    running.launches.docker.networks_ |= {name: (subnet, {}) for name, subnet in SUBNETS.items()}
    object.__setattr__(running.served, "hosting", CreatingHosting())
    source = source_record(
        AppSource(AppBranch("made-up-owner/b-web", "main"), "", "Dockerfile"), new_image_name()
    )
    running.launches.journal.write_app_source("client-b", "another-app", source)
    (copying.folder / "state" / BUILD_MOVES).mkdir()
    return copying


@pytest.mark.parametrize("was_begun", [False, True])
@pytest.mark.parametrize("folder", AT)
def test_rule_29_a_create_that_finishes_during_a_copy_keeps_its_source(
    creating, into, monkeypatch, folder, was_begun
):
    running, hosting = creating.running, creating.running.served.hosting
    if was_begun:
        hosting.losing_replies = True
        assert running.ask(CREATE_APP_PATH, app_body())[0] == 503
        hosting.losing_replies = False
    answers = []
    just_before(
        monkeypatch, folder, lambda: answers.append(running.ask(CREATE_APP_PATH, app_body())[0])
    )
    key = creating.copied()
    assert answers == [200]
    assert passed(creating.restore(key, into))

    docker = FakeDocker(creating.folder / "docker-again")
    docker.networks_ |= {name: (subnet, {}) for name, subnet in SUBNETS.items()}
    launches = fake_launches(into, docker=docker)
    with running_landlord(
        into, FakeTokens(), hosting, launches=launches, credentials=running.credentials
    ) as again:
        if was_begun:
            assert again.ask(CREATE_APP_PATH, app_body())[0] == 200
            assert len(hosting.created) == 1
        known = read_records(launches.journal).whole.get(APP)
        own = own_app(launches.journal, "client-a", APP)
        # A create that began only once the created records were read isn't in the copy at all.
        assert known is not None or (folder == APP_SOURCES and not was_begun)
        if known is not None:
            assert own is not None and own.uuid == known[UUID]
            # The landlord's own build is what it lacks here, and it never has Coolify build it.
            assert again.ask(DEPLOY_PATH, {"resource": APP, "commit": COMMIT})[0] == 503
            assert hosting.deployed == []


def held_by_a_copy(moving, into):
    """The journal that a restore of a copy of the landlord's state has."""
    folder = moving.folder
    (folder / "buckets.toml").write_text("")
    files = StateFiles(
        state=folder / "state",
        clients=folder / "clients.toml",
        hashes=folder / "hashes.json",
        buckets=folder / "buckets.toml",
        dumps=folder / "state" / "dumps",
        secrets=frozenset(),
    )
    for path, content in files.each((), []):
        (into / path).parent.mkdir(parents=True, exist_ok=True)
        (into / path).write_bytes(content)
    return Journal(into / "state")


@pytest.mark.parametrize("is_back", [False, True])
@pytest.mark.parametrize("folder", AT)
def test_rule_29_a_move_to_the_landlords_build_during_a_copy_is_whole_or_under_way(
    tmp_path, into, monkeypatch, folder, is_back
):
    with moving_landlord(tmp_path / "moving", monkeypatch) as moving:
        for each in AT:
            (moving.state / each).mkdir(exist_ok=True)
        if is_back:
            moving.moved()
        act = moving.put_back if is_back else moving.move
        answers = []
        just_before(monkeypatch, folder, lambda: answers.append(act().answer))
        journal = held_by_a_copy(moving, into)
        assert answers == [Answer.PASSED]
    found = build_move_of(journal, "client-a", NAME)
    uuid = read_records(journal).whole[NAME][UUID]
    if found is None or found.is_at_rest:
        own = own_app(journal, "client-a", NAME)
        assert (own is None) is (uuid == OLD)
        assert found is None or (uuid == found.old) is (found.state.value == "back")


def test_rule_29_a_move_that_goes_on_changing_makes_no_good_copy(copying, monkeypatch):
    journal, folder = copying.running.launches.journal, copying.folder / "state" / BUILD_MOVES
    folder.mkdir()
    made: list[None] = []

    def changes():
        made.append(None)
        journal.write_build_move("client-a", "a-web-app", {"made": "up" * len(made)})

    just_before(monkeypatch, BUILD_MOVES, changes, times=1000)
    with pytest.raises(StateFailed, match="went on"):
        copying.copy()
    assert copying.storage.calls == []
