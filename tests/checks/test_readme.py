"""The README names what the tree holds: each check, each image, and what the tests need."""

import re
from pathlib import Path

from sds.checks.own_checks import CHECKS
from sds.checks.pytest_check import TEST_DATABASE

ROOT = Path(__file__).parents[2]
README = (ROOT / "README.md").read_text()
WORKFLOW = (ROOT / ".github" / "workflows" / "check.yml").read_text()


def test_the_readme_lists_every_check_in_the_order_they_run():
    [listed] = re.findall(r"^\| `make check` \| Runs (.+?), prints one answer", README, re.M)
    assert re.split(r", and |, ", listed) == [name for name, _ in CHECKS]


def test_the_readme_names_every_image():
    images = {path.relative_to(ROOT).as_posix() for path in ROOT.glob("images/*/Dockerfile")}
    assert set(re.findall(r"^- `(images/\w+/Dockerfile)`", README, re.M)) == images


def test_the_readme_and_claude_md_name_the_test_database_and_the_version_ci_runs():
    [version] = re.findall(r"^ +# (\d+)\.\d+\n +image: postgres@", WORKFLOW, re.M)
    for text in (README, (ROOT / "CLAUDE.md").read_text()):
        assert TEST_DATABASE in text
        assert f"PostgreSQL {version}" in text
