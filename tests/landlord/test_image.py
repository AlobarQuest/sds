"""The landlord's image, as its Dockerfile says it: it runs the landlord's entry point as a user
that isn't root, gives the build's commit to the setting that reads it, takes no build argument but
the commit and the base images, exposes the port it listens on by default, and is built and pushed
with the others."""

import re
from pathlib import Path

from sds.checks.base_images import read_base_images
from sds.landlord.__main__ import PORT
from sds.landlord.settings import READERS

ROOT = Path(__file__).parents[2]
ARGUMENTS = {"COMMIT"} | {image.argument for image in read_base_images(ROOT).values()}
DOCKERFILE = ROOT / "images" / "landlord" / "Dockerfile"


def final_stage():
    return DOCKERFILE.read_text().rpartition("\nFROM ")[2]


def test_it_runs_the_landlords_entry_point():
    [entry] = re.findall(r"^ENTRYPOINT (.+)$", final_stage(), re.M)
    assert entry == '["/app/.venv/bin/python", "-m", "sds.landlord"]'
    assert (ROOT / "src" / "sds" / "landlord" / "__main__.py").is_file()


def test_it_runs_as_a_user_that_isnt_root():
    users = re.findall(r"^USER (\S+)$", final_stage(), re.M)
    assert users and users[-1] not in {"root", "0", "0:0"}


def test_the_commit_is_checked_and_given_to_the_setting_that_reads_it():
    variable, _ = READERS["commit"]
    text = final_stage()
    assert re.search(r"^ARG COMMIT$", text, re.M)
    assert "grep -Eqx '[0-9a-f]{40}'" in text
    assert re.search(rf"^ENV {variable}=\$COMMIT$", text, re.M)


def test_no_build_argument_but_the_commit_and_the_base_images():
    assert set(re.findall(r"^ARG (\w+)", DOCKERFILE.read_text(), re.M)) == ARGUMENTS


def test_it_exposes_the_port_it_listens_on_by_default():
    assert re.findall(r"^EXPOSE (\d+)$", final_stage(), re.M) == [str(PORT)]


def test_the_images_workflow_builds_and_pushes_it():
    workflow = (ROOT / ".github" / "workflows" / "images.yml").read_text()
    assert re.search(r"- directory: landlord\n\s+name: sds-landlord\n", workflow)


def test_its_user_owns_where_its_secrets_are_placed_and_where_its_state_is():
    text = final_stage()
    for directory in ("/run/sds", "/var/lib/sds-landlord"):
        assert re.search(rf"mkdir -p [^\n]*{directory}\b", text)
        assert re.search(rf"chown sds:sds [^\n]*{directory}\b", text)
        assert re.search(rf"chmod 0700 [^\n]*{directory}\b", text)
