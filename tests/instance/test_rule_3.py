"""Rule 3: an instance never changes its own code. Each image of an instance, Change Manager, or the
landlord runs as a user that isn't root, and that user owns only the folders its own data goes in,
none of which holds code. The Dockerfiles are read here; the `Images` workflow runs each built image
as its own user, and its step's own script is run here, against a fake docker."""

import os
import re
import subprocess
import textwrap
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

import pytest

ROOT = Path(__file__).parents[2]
# The folders each image's user owns: where its secrets are placed, and the landlord's own state.
PLACED = "/run/sds"
OWNED = {
    "instance": {PLACED},
    "change_manager": {PLACED},
    "landlord": {PLACED, "/var/lib/sds-landlord"},
}
WORKFLOW = (ROOT / ".github" / "workflows" / "images.yml").read_text()
STEP = "Check that the image's user can't write its code"
DOCKER = """#!/bin/bash
printf '%s\\n' "$@" > "$FAKE/asked"
exit "$EXITS"
"""


@dataclass
class Image:
    """What a Dockerfile's final stage does with users, owners, and files."""

    user: str = "root"
    uids: dict[str, int] = field(default_factory=lambda: {"root": 0})
    owned: set[str] = field(default_factory=set)
    # The folders and files the final stage installs, and each one it makes writable.
    installed: set[str] = field(default_factory=set)
    opened: set[str] = field(default_factory=set)
    not_by_root: list[str] = field(default_factory=list)


def read_image(text):
    """The final stage of a Dockerfile's `text`."""
    lines = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
    joined = re.sub(r"\\\n\s*", "", "\n".join(lines))
    image = Image()
    for line in joined.rpartition("\nFROM ")[2].splitlines()[1:]:
        what, _, given = line.partition(" ")
        if what == "USER":
            image.user = given.strip()
        elif what in {"COPY", "ADD"}:
            _install(image, given.split())
        elif what == "RUN":
            for command in given.split("&&"):
                _run(image, command.split())
        if what in {"COPY", "ADD", "RUN"} and image.user != "root":
            image.not_by_root.append(line)
    return image


def _install(image, words):
    options = [word for word in words if word.startswith("--")]
    to = words[-1]
    image.installed.add(to)
    image.owned |= {to for each in options if each.startswith("--chown=")}
    for mode in (each.partition("=")[2] for each in options if each.startswith("--chmod=")):
        _open(image, mode, {to})


def _run(image, words):
    paths = {word for word in words if word.startswith("/")}
    if words[0] == "useradd":
        image.uids[words[-1]] = int(words[words.index("--uid") + 1])
    elif words[0] in {"chown", "chgrp"}:
        image.owned |= paths
    elif words[0] == "chmod":
        _open(image, words[1], paths)
    elif ">" in words:
        image.installed.add(words[words.index(">") + 1])


def _open(image, mode, paths):
    """A mode whose group or others may write, or one that isn't in digits, opens its paths."""
    if not re.fullmatch(r"[0-7]{3,4}", mode) or int(mode, 8) & 0o022:
        image.opened |= paths


def is_in(path, folder):
    return PurePosixPath(path).is_relative_to(folder) or PurePosixPath(folder).is_relative_to(path)


def problems_of(image, owned):
    found = []
    if image.uids.get(image.user, 0) == 0:
        found.append("runs as root")
    if image.owned != owned:
        found.append(f"its user owns {sorted(image.owned)}")
    if image.opened:
        found.append(f"others can write {sorted(image.opened)}")
    if image.not_by_root:
        found.append("its user makes a part of it")
    if any(is_in(path, folder) for path in image.installed for folder in image.owned):
        found.append("its user owns a folder of code")
    return found


def dockerfile(name):
    return (ROOT / "images" / name / "Dockerfile").read_text()


def test_rule_3_every_image_sds_builds_is_looked_at():
    built = {path.parent.name for path in ROOT.glob("images/*/Dockerfile")} - {"base"}
    assert built == set(OWNED)
    assert set(re.findall(r"^ +- directory: (\w+)$", WORKFLOW, re.M)) == built


@pytest.mark.parametrize("name", OWNED)
def test_rule_3_an_images_user_isnt_root_and_owns_no_code(name):
    image = read_image(dockerfile(name))
    assert "/app/.venv" in image.installed
    assert problems_of(image, OWNED[name]) == []


@pytest.mark.parametrize("name", OWNED)
def test_rule_3_the_lock_uv_leaves_for_anyone_to_write_isnt_in_the_image(name):
    [sync] = [line for line in dockerfile(name).splitlines() if line.startswith("RUN uv sync")]
    assert sync.endswith(" && rm /app/.venv/.lock")


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        ("USER sds\n", "", "runs as root"),
        ("USER sds\n", "USER root\n", "runs as root"),
        ("--uid 10001", "--uid 0", "runs as root"),
        ("COPY --from=build /app", "COPY --chown=sds:sds --from=build /app", "owns"),
        ("chown sds:sds /run/sds", "chown sds:sds /run/sds /opt/sds", "owns"),
        ("chmod 0700 /run/sds", "chmod 0700 /run/sds && chmod a+w /app", "others can write"),
        ("--chmod=0755", "--chmod=0777", "others can write"),
        ("EXPOSE 8000", "RUN touch /made-up", "makes a part"),
    ],
)
def test_rule_3_an_image_whose_user_could_write_its_code_is_found(old, new, problem):
    text = dockerfile("instance")
    assert old in text
    found = problems_of(read_image(text.replace(old, new)), OWNED["instance"])
    assert any(problem in each for each in found), found


def _script():
    """The step's script, from the job that builds a pull request's images."""
    build = WORKFLOW.partition("\n  build:\n")[2].partition("\n  push:\n")[0]
    before, named, step = build.partition(f"        name: {STEP}\n")
    assert named and "- &build\n" in before and before.endswith("      - &code\n")
    return textwrap.dedent(
        step.partition("        run: |\n")[2].partition("\n      - ")[0],
    )


def test_rule_3_an_image_is_checked_before_it_is_pushed():
    push = WORKFLOW.partition("\n  push:\n")[2]
    assert "\n      - *build\n      - *code\n      - name: Push\n" in push


@pytest.mark.parametrize("exits", [0, 1, 3, 125])
def test_rule_3_the_workflow_runs_each_image_as_its_own_user_and_only_passed_is_green(
    tmp_path, exits
):
    (tmp_path / "docker").write_text(DOCKER)
    (tmp_path / "docker").chmod(0o755)
    environment = {
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "FAKE": str(tmp_path),
        "EXITS": str(exits),
        "IMAGE": "registry.example.test/made-up:1",
    }
    # As GitHub runs a step's script.
    done = subprocess.run(
        ["bash", "-e", "-o", "pipefail", "-c", _script()], env=environment, timeout=30
    )

    assert done.returncode == exits
    # No user, mount, variable, or read-only file system: nothing but what's here.
    assert (tmp_path / "asked").read_text().split() == [
        "run",
        "--rm",
        "--network",
        "none",
        "--entrypoint",
        "/app/.venv/bin/python",
        "registry.example.test/made-up:1",
        "-I",
        "-m",
        "sds.checks.image_code_check",
    ]
