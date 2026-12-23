"""What CI's jobs run: the checks of `make check`, split between jobs, and their combined answer.

Each part of the tests has a job, and the other checks share one. Each leaves its results in a file,
and the last job reads the files and gives the one answer that `make check` would. A result that
isn't there, or a job that didn't end in success, is never passed: at best it's couldn't check.

The exit codes are `own_checks`'.
"""

import json
import os
import sys
from collections.abc import Iterator
from pathlib import Path

from sds.checks.json_object import object_from
from sds.checks.own_checks import CHECKS, TESTS, answer, run_in
from sds.checks.parts import SECONDS_FILE, Part, summed_up
from sds.checks.pytest_answer import judge, judge_part
from sds.checks.pytest_check import run_part
from sds.checks.recorded_failures import read_recorded_failures
from sds.checks.result import Answer, Result
from sds.checks.run_check import CouldntCheckError, Found
from sds.checks.tests_report import Report, read_report

OTHERS_FILE = "other-checks.json"
PART_FILES = "tests-part-*.json"
# The variable that holds GitHub's `needs`: how each job before the last one ended.
JOBS = "SDS_JOBS"
# The jobs it has to name, as `check.yml` does.
JOBS_BEFORE = ("tests", "others")


def check_part(directory: Path, part: Part) -> Iterator[Result]:
    def tests(root: Path) -> Found:
        listed = read_recorded_failures(root)
        report = run_part(root, part)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / PART_FILES.replace("*", str(part.number))).write_text(report.written())
        return judge_part(report, listed)

    yield run_in(Path.cwd().resolve(), TESTS, tests)


def check_others(directory: Path) -> Iterator[Result]:
    results = []
    for name, check in CHECKS:
        if name != TESTS:
            results.append(run_in(Path.cwd().resolve(), name, check))
            yield results[-1]
    directory.mkdir(parents=True, exist_ok=True)
    (directory / OTHERS_FILE).write_text(json.dumps({r.check: _written(r) for r in results}))


def check_combined(directory: Path, jobs: str) -> Iterator[Result]:
    """Every check's result, in the order `make check` gives them, and then how the jobs ended."""
    root = Path.cwd().resolve()
    others, why_not = _read_others(directory)
    for name, _ in CHECKS:
        if name == TESTS:
            yield run_in(root, name, lambda root: _judge_parts(root, directory))
        else:
            yield others.get(name, Result(name, Answer.COULDNT_CHECK, why_not))
    yield run_in(root, "jobs", lambda _: _jobs_ended(jobs))


def _judge_parts(root: Path, directory: Path) -> Found:
    reports, stopped = _read_reports(directory)
    return judge(root, reports, read_recorded_failures(root), stopped)


def _read_reports(directory: Path) -> tuple[list[Report], list[str]]:
    """The parts' reports, and why each file that isn't one can't be read."""
    reports, unread = [], []
    for path in sorted(directory.rglob(PART_FILES)):
        try:
            reports.append(read_report(path.read_bytes()))
        except (OSError, CouldntCheckError) as error:
            unread.append(f"{path.name}: {error}")
    return reports, unread


def _jobs_ended(jobs: str) -> Found:
    """A job that failed says so in its results. One with nothing to show for it, or that was
    cancelled or skipped, is only seen here."""
    ended = object_from(jobs)
    if ended is None:
        raise CouldntCheckError(f"{JOBS} doesn't say how the jobs ended")
    results = {name: job.get("result") for name, job in ended.items() if isinstance(job, dict)}
    unchecked = tuple(
        f"the {name} job ended as {results.get(name)}"
        for name in dict.fromkeys((*JOBS_BEFORE, *ended))
        if results.get(name) != "success"
    )
    return Found(len(ended), "jobs", unchecked=unchecked)


def _written(result: Result) -> dict[str, object]:
    return {
        "answer": result.answer.value,
        "reason": result.reason,
        "examined": result.examined,
        "notes": list(result.notes),
    }


def _read_others(directory: Path) -> tuple[dict[str, Result], str]:
    """Each other check's result, and what to say of one that isn't there."""
    path = directory / OTHERS_FILE
    try:
        given = object_from(path.read_bytes())
        if given is None:
            raise ValueError("it isn't one JSON object")
        return {name: _read(name, each) for name, each in given.items()}, "it left no result"
    except FileNotFoundError:
        return {}, "it left no result"
    except (OSError, KeyError, TypeError, ValueError) as error:
        return {}, f"{OTHERS_FILE} can't be read: {error}"


def _read(name: str, given: object) -> Result:
    if not isinstance(given, dict):
        raise ValueError(f"{name} isn't a result")
    notes = tuple(str(note) for note in given["notes"])
    reason, examined = str(given["reason"]), str(given["examined"])
    return Result(name, Answer(given["answer"]), reason, examined, notes)


def write_seconds(directory: Path) -> None:
    """Write `part_seconds.json` again from one run's reports, one from each part."""
    reports, unread = _read_reports(directory)
    if unread or not reports or len(reports) != reports[0].part.total:
        raise SystemExit(f"{directory} doesn't hold a report from each part {unread or ''}")
    seconds = {test: taken for report in reports for test, taken in report.seconds.items()}
    SECONDS_FILE.write_text(json.dumps(summed_up(seconds), indent=0) + "\n")


def main(command: str, directory: str, *more: str) -> int:
    results = Path(directory)
    if command == "part":
        return answer(check_part(results, Part.named(*more)))
    if command == "others":
        return answer(check_others(results))
    if command == "combine":
        return answer(check_combined(results, os.environ.get(JOBS, "")))
    if command == "seconds":
        write_seconds(results)
        return 0
    raise SystemExit(f"{command} isn't a command")


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
