"""The `Check` workflow keeps what its answer rests on: the last job has the required check's
name, waits for every other job, and runs however they ended; and pytest's time limit stays inside
a part's job, so a slow part is the tests check's couldn't check and not a job the runner cut off.
"""

import re
from pathlib import Path

from sds.checks.ci_checks import JOBS_BEFORE
from sds.checks.pytest_check import PART_SECONDS

WORKFLOW = (Path(__file__).parents[2] / ".github" / "workflows" / "check.yml").read_text()
# A part's job takes a few minutes at most beside its tests.
ROOM_LEFT = 4 * 60


def jobs():
    """Each job's own lines, by its key."""
    _, _, text = WORKFLOW.partition("\njobs:\n")
    parts = re.split(r"^  (\w+):\n", text, flags=re.M)[1:]
    return dict(zip(parts[::2], parts[1::2], strict=True))


def value(job, key):
    [found] = re.findall(rf"^    {key}: (.+)$", job, re.M)
    return found


def test_only_the_last_job_has_the_required_checks_name():
    names = [value(job, "name") for job in jobs().values()]
    assert names.count("make check") == 1
    assert names[-1] == "make check"


def test_the_last_job_waits_for_every_other_and_runs_however_they_ended():
    *others, last = jobs()
    assert tuple(others) == JOBS_BEFORE
    assert value(jobs()[last], "needs") == f"[{', '.join(others)}]"
    assert value(jobs()[last], "if") == "${{ always() }}"
    assert "SDS_JOBS: ${{ toJSON(needs) }}" in jobs()[last]


def test_no_other_job_has_a_condition():
    *others, _ = jobs()
    for name in others:
        assert not re.search(r"^    (if|continue-on-error):", jobs()[name], re.M)


def test_the_tests_time_limit_leaves_room_inside_a_parts_job():
    minutes = int(value(jobs()["tests"], "timeout-minutes"))
    assert PART_SECONDS + ROOM_LEFT <= minutes * 60
