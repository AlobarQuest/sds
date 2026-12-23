"""The migration's build runs on a network of its own, from the launches' range, probed before it's
used and removed after the build passed, failed, or was lost, or, when the landlord stopped with it
standing, by the reaper. With no proven network, nothing is built."""

from ipaddress import IPv4Network

import pytest

from sds.landlord.launch_network import CONNECTED
from sds.landlord.launches import (
    CLIENT_LABEL,
    COMMIT_LABEL,
    EXPIRES_LABEL,
    KIND_MIGRATION,
    KIND_PROBE,
    LABEL,
)
from sds.landlord.migrations import run_name
from sds.landlord.reaper import reap
from sds.landlord.vendors import BuildFailed, NewContainer, VendorFailed
from tests.landlord.conftest import COMMIT, fake_launches, log_lines
from tests.landlord.isolation.conftest import answered_soon, held
from tests.landlord.migrate.conftest import ASK_ID, MigratingDocker, done, migrate_body

NAME = run_name("client-a", ASK_ID)
EXPIRED = {
    LABEL: KIND_MIGRATION,
    CLIENT_LABEL: "client-a",
    COMMIT_LABEL: COMMIT,
    EXPIRES_LABEL: "2026-12-15T19:00:00+00:00",
}


def test_the_build_runs_on_its_own_probed_network_from_the_launches_range(migrating):
    assert migrating.ask(migrate_body())[0] == 200
    docker = migrating.docker
    [build], [(subnet, labels)] = docker.builds, docker.build_networks
    assert build["network"] == NAME
    reserved = migrating.running.launches.settings.launch_range
    assert IPv4Network(subnet).subnet_of(reserved)
    assert (labels[LABEL], labels[CLIENT_LABEL]) == (KIND_MIGRATION, "client-a")
    probes = [(name, new.network) for name, new in docker.created]
    assert probes == [(f"probe-{NAME}", NAME), (f"control-{NAME}", "bridge")]


def test_the_network_is_removed_before_the_migration_runs(migrating):
    standing = []
    create_run = migrating.docker.create_run

    def recording(name, new):
        standing.append(dict(migrating.docker.networks_))
        create_run(name, new)

    migrating.docker.create_run = recording
    assert migrating.ask(migrate_body())[0] == 200
    assert standing == [{}] and migrating.docker.removed_networks == [NAME]


@pytest.mark.parametrize(
    ("raised", "status"),
    [(BuildFailed("made up"), 403), (VendorFailed("made up"), 503)],
    ids=["a failed build", "a lost build"],
)
def test_the_network_is_removed_after_a_build_that_failed_or_was_lost(migrating, raised, status):
    migrating.docker.build_raises = raised
    assert migrating.ask(migrate_body())[0] == status
    assert migrating.docker.networks_ == {}
    assert migrating.docker.removed_networks == [NAME]


def test_a_network_the_probe_doesnt_prove_builds_nothing(migrating, capfd):
    migrating.docker.probe_exit = CONNECTED
    assert migrating.ask(migrate_body()) == (503, None)
    assert migrating.docker.builds == [] and migrating.docker.networks_ == {}
    asked = [line for line in log_lines(capfd.readouterr()) if line.get("status") == 503]
    assert "a firewall rule is missing" in asked[0]["reason"]


@pytest.mark.parametrize("failing", ["create_network", "ensure_image", "wait"])
def test_a_network_that_couldnt_be_made_or_probed_builds_nothing(migrating, failing):
    migrating.docker.failing.add(failing)
    assert migrating.ask(migrate_body())[0] == 503
    assert migrating.docker.builds == [] and migrating.docker.networks_ == {}


def test_a_network_that_cant_be_removed_is_logged_and_the_answer_stands(migrating, capfd):
    migrating.docker.failing.add("remove_network")
    assert migrating.ask(migrate_body()) == (200, done())
    events = [(e["event"], e.get("name")) for e in log_lines(capfd.readouterr())]
    assert ("a migration's build network can't be removed", NAME) in events
    migrating.docker.failing.clear()
    launches = migrating.running.launches
    assert reap(launches) == []
    launches.now.move(3600)
    assert reap(launches) == [NAME]
    assert migrating.docker.networks_ == {}


def test_a_network_left_by_a_landlord_that_stopped_is_reaped_at_its_time_limit(tmp_path):
    docker = MigratingDocker(tmp_path / "docker")
    docker.networks_[NAME] = ("10.240.0.0/28", EXPIRED)
    assert reap(fake_launches(tmp_path, docker=docker)) == [NAME]
    assert docker.networks_ == {}


def test_a_retry_makes_the_network_a_stopped_landlord_left_again(migrating):
    migrating.docker.networks_[NAME] = ("10.240.0.0/28", EXPIRED)
    assert migrating.ask(migrate_body()) == (200, done())
    assert migrating.docker.removed_networks == [NAME, NAME]


def test_the_network_of_a_build_still_going_is_never_reaped(tmp_path):
    docker = MigratingDocker(tmp_path / "docker")
    docker.networks_[NAME] = ("10.240.0.0/28", EXPIRED)
    launches = fake_launches(tmp_path, docker=docker)
    launches.migrating[NAME] = ("client-a", 1000, 1024)
    assert reap(launches) == []
    del launches.migrating[NAME]
    with held(launches.lock("client client-a")):
        assert answered_soon(lambda: reap(launches) or "nothing") == "nothing"
    assert reap(launches) == [NAME]


def test_a_network_not_labelled_and_named_as_a_migrations_own_is_never_reaped(tmp_path):
    docker = MigratingDocker(tmp_path / "docker")
    docker.networks_ |= {
        "migration-not-the-landlords": ("10.240.0.0/28", EXPIRED),
        run_name("client-a", "x"): ("10.240.0.16/28", EXPIRED | {LABEL: "made-up"}),
    }
    assert reap(fake_launches(tmp_path, docker=docker)) == []
    assert len(docker.networks_) == 2


def test_a_probe_left_on_a_builds_network_is_reaped_with_it(tmp_path):
    docker = MigratingDocker(tmp_path / "docker")
    docker.networks_[NAME] = ("10.240.0.0/28", EXPIRED)
    labels = {LABEL: KIND_PROBE, EXPIRES_LABEL: EXPIRED[EXPIRES_LABEL]}
    docker.create_container(f"probe-{NAME}", NewContainer("i", ("x",), labels, NAME, 1, 1, "/"))
    assert reap(fake_launches(tmp_path, docker=docker)) == [f"probe-{NAME}", NAME]


def test_a_network_of_the_name_that_isnt_the_landlords_is_never_removed(migrating):
    migrating.docker.networks_[NAME] = ("172.30.0.0/24", {})
    assert migrating.ask(migrate_body())[0] == 503
    assert migrating.docker.networks_ == {NAME: ("172.30.0.0/24", {})}


def test_a_retry_removes_the_probes_a_stopped_landlord_left_on_the_network(migrating):
    docker = migrating.docker
    docker.networks_[NAME] = ("10.240.0.0/28", EXPIRED)
    labels = {LABEL: KIND_PROBE, EXPIRES_LABEL: "2026-12-15T23:00:00+00:00"}
    for prefix, network in (("probe-", NAME), ("control-", "bridge")):
        new = NewContainer("i", ("x",), labels, network, 1, 1, "/")
        docker.create_container(prefix + NAME, new)
    assert migrating.ask(migrate_body()) == (200, done())
    assert docker.containers_ == {} and docker.networks_ == {}
