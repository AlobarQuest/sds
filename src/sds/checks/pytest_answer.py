"""What the tests check answers, from the report of each part of the tests that ran.

The parts together ran every collected test once, or the answer isn't passed: a test that no part
ran is couldn't check, and one that two parts ran is failed.
"""

from collections import Counter
from collections.abc import Sequence
from enum import Enum
from pathlib import Path

from sds.checks.recorded_failures import LIST
from sds.checks.run_check import CouldntCheckError, Found
from sds.checks.tests_report import Report

NOT_TEST_FILES = ("conftest.py", "__init__.py")
# How many tests that didn't run are named. A part that left no report leaves thousands.
NAMED = 20
# Starts the lines that name what kept the answer from passed.
WHY = "why the tests didn't pass"


class Seen(Enum):
    PASSED = "passed"
    FAILED = "failed"
    UNCHECKED = "unchecked"
    RECORDED = "recorded"


def judge(
    root: Path, reports: Sequence[Report], listed: dict[str, str], stopped: Sequence[str] = ()
) -> Found:
    """The answer for the whole suite. `stopped` says why each part with no report has none."""
    if not reports:
        raise CouldntCheckError("; ".join(stopped) or "no part of the tests left a report")
    collected = list(dict.fromkeys(test for report in reports for test in report.collected))
    errors = {name: text for report in reports for name, text in report.collection_errors.items()}
    if not collected and not errors and not stopped:
        raise CouldntCheckError("0 tests collected")
    ran = Counter(test for report in reports for test in report.outcomes)
    seen = _seen([test for test in collected if ran[test]], reports, listed)
    seen[Seen.FAILED] += [f"{test} ran in {n} parts" for test, n in ran.items() if n > 1]
    seen[Seen.UNCHECKED] += [
        *stopped,
        *_not_whole(reports),
        *_collection_errors(errors),
        *(f"no test in {path} was collected" for path in _left_out(root, collected)),
        *(f"{test} is on {LIST} and wasn't collected" for test in listed if test not in collected),
        *_didnt_run([test for test in collected if not ran[test]]),
    ]
    things = f"tests collected, {len(seen[Seen.PASSED])} passed: {_by_file(collected)}"
    return _found(len(collected), things, seen, reports)


def judge_part(report: Report, listed: dict[str, str]) -> Found:
    """The answer for the tests that one part ran. Whether they're the right ones is `judge`'s."""
    seen = _seen(list(report.outcomes), [report], listed)
    seen[Seen.UNCHECKED] += _collection_errors(report.collection_errors)
    things = f"tests ran in part {report.part}, {len(seen[Seen.PASSED])} passed"
    return _found(len(report.outcomes), things, seen, [report])


def _seen(
    tests: list[str], reports: Sequence[Report], listed: dict[str, str]
) -> dict[Seen, list[str]]:
    seen: dict[Seen, list[str]] = {kind: [] for kind in Seen}
    outcomes = _joined(reports)
    details = {test: text for report in reports for test, text in report.details.items()}
    for test in tests:
        kind, line = _judge(test, outcomes[test], listed, details)
        seen[kind].append(line)
    return seen


def _joined(reports: Sequence[Report]) -> dict[str, list[str]]:
    outcomes: dict[str, list[str]] = {}
    for report in reports:
        for test, each in report.outcomes.items():
            outcomes[test] = outcomes.get(test, []) + each
    return outcomes


def _found(
    count: int, things: str, seen: dict[Seen, list[str]], reports: Sequence[Report]
) -> Found:
    problems, unchecked, recorded = seen[Seen.FAILED], seen[Seen.UNCHECKED], seen[Seen.RECORDED]
    blocked = bool(problems or unchecked)
    ended = [
        f"pytest exited {report.code}"
        for report in reports
        if _exited_unexpectedly(report, blocked, recorded)
    ]
    notes = [f"recorded failures: {len(recorded)} failed", *(f"  {line}" for line in recorded)]
    notes += _why([*problems, *unchecked, *ended])
    if reports[0].part.total > 1:
        notes += [f"part {r.part} of the tests: {sum(r.seconds.values()):.0f} s" for r in reports]
    return Found(count, things, tuple(problems), (*unchecked, *ended), tuple(notes))


def _why(reasons: list[str]) -> list[str]:
    """A count, then each reason's first line. The answer's own line is too long to find them in: it
    counts every test file, and holds each failure's whole traceback."""
    if not reasons:
        return []
    return [f"{WHY}: {len(reasons)}", *(f"  {reason.partition('\n')[0]}" for reason in reasons)]


def _exited_unexpectedly(report: Report, blocked: bool, recorded: list[str]) -> bool:
    """pytest exits 1 for a failure, recorded or not, and 0 when every test passed."""
    has_recorded = any(line.split(": fixed by ")[0] in report.outcomes for line in recorded)
    if report.code == 1:
        return not (blocked or has_recorded)
    if report.code == 0:
        return has_recorded
    return True


def _not_whole(reports: Sequence[Report]) -> list[str]:
    """Why the reports aren't one from each part of the same tests."""
    first = reports[0]
    numbers = Counter(report.part.number for report in reports)
    return [
        *(
            f"part {report.part} isn't one of {first.part.total} parts"
            for report in reports
            if report.part.total != first.part.total
        ),
        *(
            f"part {number}/{first.part.total} left {numbers[number] or 'no'} reports"
            for number in range(1, first.part.total + 1)
            if numbers[number] != 1
        ),
        *(
            f"parts {first.part} and {report.part} collected different tests"
            for report in reports
            if set(report.collected) != set(first.collected)
        ),
    ]


def _collection_errors(errors: dict[str, str]) -> list[str]:
    return [f"{name} couldn't be collected:\n{detail}" for name, detail in errors.items()]


def _didnt_run(tests: list[str]) -> list[str]:
    lines = [f"{test} was collected and didn't run" for test in tests[:NAMED]]
    more = len(tests) - NAMED
    return [*lines, f"{more} more were collected and didn't run"] if more > 0 else lines


def _judge(
    test: str, outcomes: list[str], listed: dict[str, str], details: dict[str, str]
) -> tuple[Seen, str]:
    kind, reason = _listed(outcomes) if test in listed else _unlisted(outcomes)
    if kind is Seen.RECORDED:
        return kind, f"{test}: fixed by {listed[test]}"
    return kind, f"{test} {reason}\n{details.get(test, '')}".rstrip()


def _unlisted(outcomes: list[str]) -> tuple[Seen, str]:
    if problem := _problem(outcomes):
        return Seen.FAILED, problem
    if reason := _unchecked(outcomes):
        return Seen.UNCHECKED, reason
    return Seen.PASSED, ""


def _listed(outcomes: list[str]) -> tuple[Seen, str]:
    """A listed test is a recorded failure only when its setup ran, its call failed, and its
    teardown ran. Every other way it ran blocks."""
    if outcomes == ["setup done", "failed", "teardown done"]:
        return Seen.RECORDED, ""
    if "expected failure" in outcomes:
        return Seen.FAILED, "is marked as an expected failure"
    if reason := _unchecked(outcomes):
        return Seen.UNCHECKED, reason
    if outcomes == ["setup done", "passed", "teardown done"]:
        return Seen.FAILED, f"passed; take it off {LIST}"
    return Seen.UNCHECKED, f"ran as {outcomes}, which isn't a recorded failure"


def _problem(outcomes: list[str]) -> str:
    if "failed" in outcomes:
        return "failed"
    return "is marked as an expected failure" if "expected failure" in outcomes else ""


def _unchecked(outcomes: list[str]) -> str:
    if "skipped" in outcomes:
        return "was skipped"
    errors = [outcome for outcome in outcomes if outcome.startswith("error in")]
    if errors:
        return f"had an {errors[0]}"
    return "" if "passed" in outcomes else "was collected and didn't run"


def _left_out(root: Path, collected: list[str]) -> list[Path]:
    """Test files that pytest collected nothing from, because of a filter or a setting."""
    with_tests = {test.split("::")[0] for test in collected}
    in_tests = [p for p in (root / "tests").rglob("*.py") if p.name not in NOT_TEST_FILES]
    in_source = [*(root / "src").rglob("test_*.py"), *(root / "src").rglob("*_test.py")]
    paths = sorted(path.relative_to(root) for path in in_tests + in_source)
    return [path for path in paths if path.as_posix() not in with_tests]


def _by_file(collected: list[str]) -> str:
    counts = Counter(test.split("::")[0] for test in collected)
    return ", ".join(f"{path} {count}" for path, count in sorted(counts.items())) or "none"
