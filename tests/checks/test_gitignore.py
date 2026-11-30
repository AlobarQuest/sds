"""No area is ignored by git. A hidden area passes every check here and never reaches the remote."""

import shutil
import subprocess
from pathlib import Path

import pytest

from sds.checks.area_check import PACKAGE, TESTS
from sds.checks.areas import AREAS

ROOT = Path(__file__).parents[2]
PROBES = [
    home / area.directory / name
    for area in AREAS
    for home in (PACKAGE, TESTS)
    for name in ("__init__.py", "part.py", "deep/part.py")
]


def ignored(repository, paths):
    git = ["git", "-c", "core.excludesFile=/dev/null", "-C", str(repository)]
    subprocess.run([*git, "init", "--quiet"], check=True)
    given = "\n".join(path.as_posix() for path in paths)
    command = [*git, "check-ignore", "--no-index", "--stdin"]
    done = subprocess.run(command, input=given, capture_output=True, text=True)
    assert done.returncode in (0, 1), done.stderr
    return done.stdout.splitlines()


def test_no_area_is_ignored(tmp_path):
    # Copied with its place in the tree, so an ignore file inside an area counts too.
    below = [path for home in (PACKAGE, TESTS) for path in (ROOT / home).rglob(".gitignore")]
    for path in [ROOT / ".gitignore", *below]:
        target = tmp_path / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, target)
    assert ignored(tmp_path, PROBES) == []


@pytest.mark.parametrize("pattern", ["instance/", "verify", "*.py"])
def test_an_ignored_area_is_found(tmp_path, pattern):
    (tmp_path / ".gitignore").write_text(f"{pattern}\n")
    assert ignored(tmp_path, PROBES)
