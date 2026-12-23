"""The images workflow's push to the registry: a push that fails is tried again, and one that never
works fails its job. The step's own script is run, against a fake docker."""

import os
import re
import subprocess
import textwrap
from pathlib import Path

import pytest

WORKFLOW = Path(__file__).parents[3] / ".github" / "workflows" / "images.yml"
DOCKER = r"""#!/bin/bash
case "$1" in
  login) cat > /dev/null ;;
  push)
    echo push >> "$FAKE/pushes"
    [ "$(wc -l < "$FAKE/pushes")" -gt "$FAILURES" ] || { echo 'unknown blob' >&2; exit 1; } ;;
  buildx) [ -n "$NO_DIGEST" ] || printf 'sha256:%064d\n' 1 ;;
esac
"""


# The push job, the last in the file.
PUSH = WORKFLOW.read_text().partition("\n  push:\n    name: push")[2]


def _script():
    """The Push step's script, as its block of the file holds it."""
    _, _, step = PUSH.partition("      - name: Push\n")
    block = step.partition("        run: |\n")[2].partition("\n      - ")[0]
    return textwrap.dedent(block)


@pytest.fixture
def pushed(tmp_path):
    folder = tmp_path / "bin"
    folder.mkdir()
    for name, text in (("docker", DOCKER), ("sleep", "#!/bin/bash\n")):
        (folder / name).write_text(text)
        (folder / name).chmod(0o755)

    def run(failures, no_digest=""):
        environment = {
            "PATH": f"{folder}:{os.environ['PATH']}",
            "FAKE": str(tmp_path),
            "FAILURES": str(failures),
            "NO_DIGEST": no_digest,
            "GITHUB_TOKEN": "made-up",
            "GITHUB_ACTOR": "made-up",
            "GITHUB_STEP_SUMMARY": str(tmp_path / "summary"),
            "IMAGE": "registry.example.test/made-up:1",
        }
        # As GitHub runs a step's script.
        done = subprocess.run(
            ["bash", "-e", "-o", "pipefail", "-c", _script()],
            env=environment,
            capture_output=True,
            text=True,
            timeout=30,
        )
        summary = tmp_path / "summary"
        tries = len((tmp_path / "pushes").read_text().splitlines())
        return done, tries, summary.read_text() if summary.exists() else ""

    return run


@pytest.mark.parametrize("failures", [0, 1, 3])
def test_a_push_that_works_in_the_end_passes_with_its_digest(pushed, failures):
    done, tries, summary = pushed(failures)
    assert (done.returncode, tries) == (0, failures + 1)
    assert f"@sha256:{1:064d}" in summary


def test_a_push_that_never_works_fails_the_job_and_gives_no_digest(pushed):
    done, tries, summary = pushed(99)
    assert (done.returncode, tries, summary) == (1, 4, "")
    assert "::error::" in done.stdout


def test_a_push_with_no_digest_in_the_registry_fails_the_job(pushed):
    done, _, summary = pushed(0, no_digest="yes")
    assert done.returncode != 0 and summary == ""


def test_one_image_is_pushed_at_a_time_and_another_ones_failure_stops_none():
    assert re.findall(r"^      (max-parallel|fail-fast): (.+)$", PUSH, re.M) == [
        ("fail-fast", "false"),
        ("max-parallel", "1"),
    ]
