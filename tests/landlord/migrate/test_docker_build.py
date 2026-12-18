"""The Docker adapter's build, image removal, and a migration's container, over a real Unix socket
against a fake of Docker's Engine API: the build is sent with its limits and no build argument, a
failure in its stream is `VendorFailed`, and the run's container has the app's settings as its
environment."""

import json
from urllib.parse import parse_qs, urlsplit

import pytest

from sds.landlord.docker import API, BUILD_LINE_CAP, Docker
from sds.landlord.vendors import AppSettings, NewRun, VendorFailed

IMAGE = "migration-0123:0123456789abcdef0123456789abcdef01234567"
LABELS = {"sds.landlord": "migration", "sds.landlord.client": "client-a"}
MARKER = "zz-docker-marker"


def build(docker_api):
    Docker(docker_api.path).build_image(
        IMAGE,
        b"made-up tar",
        "Dockerfile",
        cpu_millicores=1500,
        memory_mib=512,
        timeout=30,
        labels=LABELS,
    )


def test_a_build_is_sent_with_its_limits_and_labels_and_no_build_argument(docker_api):
    docker_api.replies += [(200, b'{"stream": "Step 1/2"}\r\n{"stream": "done"}\r\n'), (200, b"{}")]
    build(docker_api)
    method, path, body = docker_api.asked[0]
    asked = urlsplit(path)
    assert (method, asked.path, body) == ("POST", f"{API}/build", b"made-up tar")
    query = {key: value for key, [value] in parse_qs(asked.query).items()}
    assert query == {
        "t": IMAGE,
        "dockerfile": "Dockerfile",
        "rm": "1",
        "forcerm": "1",
        "memory": str(512 * 1024 * 1024),
        "memswap": str(512 * 1024 * 1024),
        "cpuperiod": "100000",
        "cpuquota": "150000",
        "labels": json.dumps(LABELS),
    }
    assert docker_api.asked[1][:2] == ("GET", f"{API}/images/{IMAGE.replace(':', '%3A')}/json")


@pytest.mark.parametrize(
    "stream",
    [
        f'{{"stream": "Step 1/2"}}\r\n{{"errorDetail": {{"message": "{MARKER}"}}}}\r\n'.encode(),
        f'{{"error": "{MARKER}"}}\n'.encode(),
        f"not json {MARKER}\n".encode(),
    ],
)
def test_a_build_that_fails_in_its_stream_is_vendor_failed_without_dockers_text(docker_api, stream):
    docker_api.replies.append((200, stream))
    with pytest.raises(VendorFailed) as failed:
        build(docker_api)
    assert MARKER not in str(failed.value)


def test_an_image_is_removed_and_one_not_there_is_already_removed(docker_api):
    docker_api.replies += [(200, b"[]"), (404, b"{}")]
    Docker(docker_api.path).remove_image(IMAGE)
    Docker(docker_api.path).remove_image(IMAGE)
    assert docker_api.asked[0][:2] == (
        "DELETE",
        f"{API}/images/{IMAGE.replace(':', '%3A')}?force=1",
    )


def test_a_runs_container_has_the_apps_settings_as_its_environment_and_its_limits(docker_api):
    docker_api.replies.append((201, b'{"Id": "abc"}'))
    new = NewRun(
        image=IMAGE,
        command=("npm", "run", "migrate"),
        environment=AppSettings({"DATABASE_URL": "postgres://made-up", "EMPTY": ""}),
        labels={"sds.landlord": "migration"},
        network="client-a-apps",
        cpu_millicores=1000,
        memory_mib=256,
    )
    Docker(docker_api.path).create_run("migration-0123", new)
    created = json.loads(docker_api.asked[0][2])
    assert created["Env"] == ["DATABASE_URL=postgres://made-up", "EMPTY="]
    assert (created["Entrypoint"], created["Cmd"]) == (["npm"], ["run", "migrate"])
    assert created["HostConfig"]["NetworkMode"] == "client-a-apps"
    assert created["HostConfig"]["NanoCpus"] == 1_000_000_000


def test_a_runs_output_is_never_kept_by_docker(docker_api):
    """Rule 23: a migration that prints a setting leaves it in no Docker log."""
    docker_api.replies.append((201, b'{"Id": "abc"}'))
    new = NewRun(
        image=IMAGE,
        command=("npm", "run", "migrate"),
        environment=AppSettings({}),
        labels={},
        network="client-a-apps",
        cpu_millicores=1000,
        memory_mib=256,
    )
    Docker(docker_api.path).create_run("migration-0123", new)
    assert json.loads(docker_api.asked[0][2])["HostConfig"]["LogConfig"] == {"Type": "none"}


def test_a_build_past_its_time_limit_is_vendor_failed_however_its_output_comes(
    docker_api, monkeypatch
):
    """Its output keeps coming, but the clock has passed the limit after the first line."""
    clock = iter([0.0, 1.0, 31.0])
    monkeypatch.setattr("sds.landlord.docker.time.monotonic", lambda: next(clock))
    docker_api.replies.append((200, b'{"stream": "Step 1/2"}\n' * 3))
    with pytest.raises(VendorFailed, match="past its time limit"):
        build(docker_api)


def test_a_long_line_of_a_builds_output_is_read_in_pieces_and_never_judged(docker_api):
    long_line = b'{"stream": "' + b"x" * (BUILD_LINE_CAP * 2) + b'"}\n'
    docker_api.replies += [(200, long_line + b'{"stream": "done"}\n'), (200, b"{}")]
    build(docker_api)


def test_each_tag_of_each_labelled_image_is_listed_with_the_images_labels(docker_api):
    listed = [
        {"RepoTags": [IMAGE], "Labels": LABELS},
        {"RepoTags": None, "Labels": LABELS},
        {"RepoTags": ["<none>:<none>"], "Labels": LABELS},
    ]
    docker_api.replies.append((200, json.dumps(listed).encode()))
    images = Docker(docker_api.path).labelled_images("sds.landlord")
    assert [(each.name, each.labels) for each in images] == [(IMAGE, LABELS)]
    method, path, _ = docker_api.asked[0]
    asked = urlsplit(path)
    assert (method, asked.path) == ("GET", f"{API}/images/json")
    assert parse_qs(asked.query) == {"filters": [json.dumps({"label": ["sds.landlord"]})]}


@pytest.mark.parametrize("reply", [(500, b"{}"), (200, b"{}"), (200, b"[7]")])
def test_an_image_list_not_of_dockers_contract_is_vendor_failed(docker_api, reply):
    docker_api.replies.append(reply)
    with pytest.raises(VendorFailed):
        Docker(docker_api.path).labelled_images("sds.landlord")
