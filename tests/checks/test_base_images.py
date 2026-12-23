"""The base images' one home, `images/base/Dockerfile`: what reads it, and that no other file names
one of its images with a digest of its own, so an update there is the whole update."""

import os
import re
import subprocess
import textwrap
from pathlib import Path

import pytest

from sds.checks.base_images import BASE_IMAGES, BaseImagesError, read_base_images

ROOT = Path(__file__).parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "images.yml"
DEPENDABOT = (ROOT / ".github" / "dependabot.yml").read_text()
DIGEST = "sha256:" + "a1" * 32
PYTHON = f"FROM docker.io/library/python:3.12.1-slim@{DIGEST} AS python"
BUILT = ("instance", "change_manager", "landlord")


@pytest.fixture
def home(tmp_path):
    def write(*lines):
        (tmp_path / BASE_IMAGES).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / BASE_IMAGES).write_text("\n".join(lines) + "\n")
        return tmp_path

    return write


def test_an_image_is_read_by_its_stage_and_pinned_with_no_tag(home):
    images = read_base_images(home("# a comment", "", PYTHON))

    assert images["python"].pinned == f"docker.io/library/python@{DIGEST}"
    assert images["python"].argument == "PYTHON_IMAGE"


@pytest.mark.parametrize(
    "line",
    [
        "FROM docker.io/library/python:3.12.1-slim AS python",
        f"FROM docker.io/library/python@{DIGEST} AS python",
        f"FROM docker.io/library/python:3.12.1-slim@{DIGEST}",
        f"FROM python:3.12.1-slim@{DIGEST} AS python",
        "RUN true",
    ],
)
def test_a_line_that_isnt_a_whole_image_is_refused_by_its_number(home, line):
    with pytest.raises(BaseImagesError, match="line 2 "):
        read_base_images(home("# a comment", line))


def test_a_stage_named_twice_is_refused(home):
    with pytest.raises(BaseImagesError, match="line 2 "):
        read_base_images(home(PYTHON, PYTHON))


def test_a_home_that_isnt_there_is_refused(tmp_path):
    with pytest.raises(BaseImagesError, match="can't be read: FileNotFoundError"):
        read_base_images(tmp_path)


def test_no_other_file_pins_a_base_image():
    names = "|".join(
        re.escape(image.name.partition("/")[2].removeprefix("library/"))
        for image in read_base_images(ROOT).values()
    )
    copy = re.compile(rf"(?<![\w-])(?:{names})(?::[\w.-]+)?@sha256:[0-9a-f]{{64}}")
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    files = [Path(name) for name in listed.stdout.split("\0") if name]
    holding = {
        path
        for path in files
        if (ROOT / path).is_file() and copy.search((ROOT / path).read_text(errors="replace"))
    }
    assert holding == {BASE_IMAGES}


def test_dependabot_updates_the_home_and_the_other_two_kinds():
    entries = re.findall(
        r"^  - \S+: (\S+)\n    directory: (\S+)\n    schedule:\n      interval: (\S+)$",
        DEPENDABOT,
        re.M,
    )
    assert sorted(entries) == [
        ("docker", f"/{BASE_IMAGES.parent}", "weekly"),
        ("github-actions", "/", "weekly"),
        ("uv", "/", "weekly"),
    ]


@pytest.mark.parametrize("directory", BUILT)
def test_each_dockerfile_takes_every_base_image_with_no_default(directory):
    text = (ROOT / "images" / directory / "Dockerfile").read_text()
    for image in read_base_images(ROOT).values():
        assert re.search(rf"^ARG {image.argument}$", text, re.M)
        assert f"FROM ${{{image.argument}}}" in text


def _build(folder, root):
    """Runs the workflow's Build step, as GitHub runs it, in `root`, against a docker that writes
    down what it's given."""
    step = WORKFLOW.read_text().partition("        name: Build\n")[2]
    script = textwrap.dedent(step.partition("        run: |\n")[2].partition("\n      - ")[0])
    fake = folder / "bin" / "docker"
    fake.parent.mkdir()
    fake.write_text('#!/bin/bash\nprintf "%s\\n" "$@" > "$ASKED"\n')
    fake.chmod(0o755)
    environment = {
        "PATH": f"{fake.parent}:{os.environ['PATH']}",
        "ASKED": str(folder / "asked"),
        "COMMIT": "c" * 40,
        "DOCKERFILE": "images/instance/Dockerfile",
        "IMAGE": "made-up:1",
    }
    done = subprocess.run(["bash", "-e", "-c", script], cwd=root, env=environment, timeout=30)
    return done.returncode, folder / "asked"


def test_the_images_workflow_builds_from_the_home(tmp_path):
    code, asked = _build(tmp_path, ROOT)

    assert code == 0
    given = dict(re.findall(r"^--build-arg\n(\w+)=(.*)$", asked.read_text(), re.M))
    assert given == {"COMMIT": "c" * 40} | {
        image.argument: f"{image.name}:{image.tag}@{image.digest}"
        for image in read_base_images(ROOT).values()
    }


@pytest.mark.parametrize(
    "uv",
    [
        "",
        "FROM ghcr.io/astral-sh/uv:0.10.9 AS uv",
        f"FROM ghcr.io/astral-sh/uv@{DIGEST} AS uv",
        f"FROM ghcr.io/astral-sh/uv:0.10.9@{DIGEST}0 AS uv",
    ],
)
def test_the_images_workflow_builds_nothing_when_an_image_is_missing_or_unpinned(
    tmp_path, home, uv
):
    code, asked = _build(tmp_path, home(PYTHON, uv))

    assert code != 0
    assert not asked.exists()
