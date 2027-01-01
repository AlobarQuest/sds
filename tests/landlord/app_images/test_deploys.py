"""A deploy of an app the landlord builds: the commit's image is built, named in the hosting, and
started, in that order, and it's started only once the app runs that image."""

import tarfile
from io import BytesIO
from ipaddress import IPv4Network

import pytest

from sds.landlord.app_images import RUNS_WITHIN_S
from sds.landlord.app_sources import IMAGES_HOST, image_name
from sds.landlord.app_standing import commit_in
from sds.landlord.launch_network import CONNECTED
from sds.landlord.vendors import BuildFailed, VendorFailed
from tests.landlord.app_images.conftest import APP, own_built_landlord
from tests.landlord.conftest import COMMIT, OTHER_COMMIT, log_lines
from tests.landlord.creates.conftest import ASKS, HOSTED_LIST, app_body
from tests.landlord.migrate.conftest import DOCKERFILE, LIMITS

IMAGE = f"{image_name('client-a', APP)}:{COMMIT}"


def test_a_deploy_builds_then_names_then_starts(built):
    order = []
    build_image, name_image, start = (
        built.docker.build_image,
        built.hosting.name_image,
        built.hosting.start,
    )
    built.docker.build_image = lambda *a, **k: (order.append("build"), build_image(*a, **k))
    built.hosting.name_image = lambda *a: (order.append("name"), name_image(*a))
    built.hosting.start = lambda *a: (order.append("start"), start(*a))
    assert built.answer() == (202, {"resource": APP, "commit": COMMIT})
    assert order == ["build", "name", "start"]
    assert built.hosting.changes == [("name", built.own.uuid, COMMIT), ("start", built.own.uuid)]
    assert built.hosting.deployed == []
    assert built.left == []


def test_the_build_has_a_migrations_limits_and_a_proven_network_and_no_secret(built):
    assert built.deploy() == 202
    [build], [(subnet, _)] = built.docker.builds, built.docker.build_networks
    assert IPv4Network(subnet).subnet_of(built.launches.settings.launch_range)
    assert [name for name, _ in built.docker.created] == [
        f"probe-{built.own.build}",
        f"control-{built.own.build}",
    ]
    with tarfile.open(fileobj=BytesIO(build.pop("context"))) as tar:
        assert sorted(tar.getnames()) == ["Dockerfile", "app.json"]
    assert set(build.pop("labels")) == {
        "sds.landlord.app-image",
        "sds.landlord.client",
        "sds.landlord.commit",
        "sds.landlord.built-at",
    }
    assert build == {
        "image": IMAGE,
        "dockerfile": "Dockerfile",
        "cpu_millicores": LIMITS.cpu_millicores,
        "memory_mib": LIMITS.memory_mib,
        "timeout": LIMITS.seconds,
        "network": built.own.build,
    }


def test_an_image_is_named_for_one_app_alone_and_says_its_commit():
    names = {image_name(c, r) for c in ("client-a", "client-b") for r in ("web", "web-2")}
    assert len(names) == 4 and len({len(each) for each in names}) == 1
    assert all(each.startswith(f"{IMAGES_HOST}/app-") for each in names)
    assert IMAGES_HOST.endswith(".invalid")
    assert commit_in(IMAGE) == COMMIT


@pytest.mark.parametrize(
    ("breaks", "status"),
    [
        (lambda b: setattr(b.docker, "build_raises", BuildFailed("made up")), 403),
        (lambda b: setattr(b.docker, "build_raises", VendorFailed("too late")), 503),
        (lambda b: setattr(b.docker, "probe_exit", CONNECTED), 503),
        (lambda b: b.docker.failing.add("create_network"), 503),
        (lambda b: setattr(b.code, "failing", True), 503),
        (lambda b: b.launches.migrating.update(other=("client-a", 3000, 1)), 503),
    ],
    ids=["failed", "late", "unproven network", "no network", "no files", "over share"],
)
def test_a_build_that_isnt_done_changes_nothing_in_the_hosting(built, breaks, status):
    breaks(built)
    assert built.deploy() == status
    assert built.hosting.changes == []
    assert built.left == []


def test_a_failed_build_is_refused_by_name(built):
    built.docker.build_raises = BuildFailed("made up")
    assert built.answer() == (403, {"refused": "build_failed"})


def test_with_no_build_limits_set_nothing_is_built(tmp_path, capfd):
    serving, hosting, docker, *_ = own_built_landlord(tmp_path, limits=None)
    with serving as running:
        (tmp_path / "clients.toml").write_text(HOSTED_LIST)
        assert running.ask(ASKS["app"][0], app_body())[0] == 200
        assert running.ask("/v1/deploy", {"resource": APP, "commit": COMMIT})[0] == 503
    assert docker.builds == [] and hosting.changes == []
    assert "no build limits set" in log_lines(capfd.readouterr())[-1]["reason"]


def test_another_images_id_running_is_couldnt_check(built, capfd):
    built.hosting.starts = lambda app, image: built.runs(image, "sha256:" + "f" * 64)
    assert built.deploy() == 503
    assert built.ticks.at == pytest.approx(RUNS_WITHIN_S, abs=5)
    assert "another image than the one built" in log_lines(capfd.readouterr())[-1]["reason"]


def test_no_container_in_time_is_couldnt_check(built):
    built.hosting.starts = lambda app, image: None
    assert built.deploy() == 503
    assert built.ticks.at == pytest.approx(RUNS_WITHIN_S, abs=5)


def test_a_deployment_still_under_way_isnt_started_yet(built):
    built.hosting.under_way = True
    assert built.deploy() == 503


def test_an_image_that_runs_already_is_started_with_no_build_and_no_restart(built):
    assert built.deploy() == 202
    built.hosting.changes.clear()
    assert built.deploy() == 202
    assert built.built == [COMMIT] and built.hosting.changes == []


def test_an_image_that_runs_already_is_named_again_when_the_hosting_names_another(built):
    assert built.deploy() == 202
    built.hosting.name_image(built.own.uuid, OTHER_COMMIT)
    built.hosting.changes.clear()
    assert built.deploy() == 202
    assert built.hosting.changes == [("name", built.own.uuid, COMMIT)]


@pytest.mark.parametrize("is_kept", [True, False])
def test_going_back_uses_the_kept_image_or_builds_it_again(built, is_kept):
    assert built.deploy(COMMIT) == built.deploy(OTHER_COMMIT) == 202
    if not is_kept:
        built.docker.images.discard(IMAGE)
    assert built.deploy(COMMIT) == 202
    assert built.built == [COMMIT, OTHER_COMMIT, *([] if is_kept else [COMMIT])]
    [running] = built.docker.hosted.values()
    assert running.image_id == built.docker.image_ids[IMAGE]


@pytest.mark.parametrize(
    "line", [b"RUN --mount=type=cache,target=/a true\n", b"RUN <<EOF\ntrue\nEOF\n"]
)
def test_a_dockerfile_that_needs_buildkit_is_refused_before_anything_changes(built, line, capfd):
    built.code.files["Dockerfile"] = ("100644", DOCKERFILE + line)
    assert built.answer() == (403, {"refused": "build_failed"})
    assert built.docker.builds == [] and built.hosting.changes == []
    reasons = [each.get("reason", "") for each in log_lines(capfd.readouterr())]
    assert any(each.startswith("it needs BuildKit: line 2 uses") for each in reasons)


@pytest.mark.parametrize(
    "file", [None, ("120000", b"elsewhere"), ("100644", b"\xff\xfe"), ("100644", b"RUN true\n")]
)
def test_a_dockerfile_that_cant_be_judged_is_couldnt_check(built, file):
    del built.code.files["Dockerfile"]
    if file is not None:
        built.code.files["Dockerfile"] = file
    assert built.deploy() == 503
    assert built.docker.builds == [] and built.hosting.changes == []


def test_an_app_coolify_doesnt_run_an_image_for_is_never_changed(built):
    built.hosting.named.clear()
    assert built.deploy() == 503
    assert built.docker.builds == [] and built.hosting.changes == []
