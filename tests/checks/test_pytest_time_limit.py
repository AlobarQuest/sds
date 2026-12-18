"""pytest's time limit in `make check` stays inside the CI job's own limit, with room left for the
job's setup and the other checks, so a slow run is the tests check's couldn't check, never a job
the runner cut off."""

import re
from pathlib import Path

from sds.checks.pytest_check import SECONDS

WORKFLOW = Path(__file__).parents[2] / ".github" / "workflows" / "check.yml"
# The job's setup and every check but the tests take a few minutes at most.
ROOM_LEFT = 5 * 60


def test_the_tests_time_limit_leaves_room_inside_the_jobs():
    [minutes] = re.findall(r"^\s+timeout-minutes: (\d+)$", WORKFLOW.read_text(), re.M)
    assert SECONDS + ROOM_LEFT <= int(minutes) * 60
