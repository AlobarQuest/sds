"""The instance's and Change Manager's images, as their Dockerfiles say them: each runs its console
script on the settings file the landlord places, as a user that isn't root, writes the build's
revision where the code reads it, and takes no secret as a build argument."""

import re
import tomllib
from pathlib import Path

import pytest

from sds.instance.revision import REVISION_FILE

ROOT = Path(__file__).parents[2]
IMAGES = {"instance": "sds-instance", "change_manager": "sds-change-manager"}
SETTINGS = "/etc/sds/settings.toml"


def dockerfile(directory):
    return (ROOT / "images" / directory / "Dockerfile").read_text()


def final_stage(directory):
    return dockerfile(directory).rpartition("\nFROM ")[2]


@pytest.mark.parametrize(("directory", "script"), IMAGES.items())
def test_each_image_runs_its_console_script_on_the_placed_settings(directory, script):
    scripts = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["scripts"]
    assert script in scripts
    [entry] = re.findall(r"^ENTRYPOINT (.+)$", final_stage(directory), re.M)
    assert entry == f'["/app/.venv/bin/{script}", "--settings", "{SETTINGS}"]'


@pytest.mark.parametrize("directory", IMAGES)
def test_each_image_runs_as_a_user_that_isnt_root(directory):
    users = re.findall(r"^USER (\S+)$", final_stage(directory), re.M)
    assert users and users[-1] not in {"root", "0", "0:0"}


@pytest.mark.parametrize("directory", IMAGES)
def test_each_image_writes_the_revision_where_the_code_reads_it(directory):
    text = final_stage(directory)
    assert re.search(r"^ARG REVISION$", text, re.M)
    assert f"> {REVISION_FILE}" in text


@pytest.mark.parametrize("directory", IMAGES)
def test_no_build_argument_but_the_revision(directory):
    assert set(re.findall(r"^ARG (\w+)", dockerfile(directory), re.M)) == {"REVISION"}
