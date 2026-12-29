"""Run this repository's own checks, print each answer, and exit with the combined one.

The exit codes are private to this file and the Makefile, which turns them into 0, 1, and 3. Python
exits 0 or 1 on its own, so neither can mean an answer here.
"""

import sys
from collections.abc import Callable, Iterable
from pathlib import Path

import sds
from sds.checks.area_check import check_areas
from sds.checks.client_names_check import check_client_names
from sds.checks.exception_text_check import check_exception_text
from sds.checks.image_pins_check import check_image_pins
from sds.checks.pins_check import check_pins
from sds.checks.pytest_check import check_tests
from sds.checks.release_list_check import check_release_list
from sds.checks.result import Answer, Result, combine
from sds.checks.run_check import CouldntCheckError, Found, run_check
from sds.checks.secret_files_check import check_secret_files_ignored
from sds.checks.secret_names_check import check_secret_names
from sds.checks.secrets_check import check_secrets
from sds.checks.static_checks import check_format, check_lint, check_types
from sds.checks.suppressions_check import check_suppressions
from sds.checks.tested_rules_check import check_rule_tests
from sds.checks.uv_version_check import check_uv_version
from sds.checks.words_check import check_words

TESTS = "tests"
CHECKS: tuple[tuple[str, Callable[[Path], Found]], ...] = (
    ("lint", check_lint),
    ("format", check_format),
    ("types", check_types),
    ("suppressions", check_suppressions),
    (TESTS, check_tests),
    ("rule tests", check_rule_tests),
    ("areas", check_areas),
    ("words", check_words),
    ("secrets", check_secrets),
    ("secret files", check_secret_files_ignored),
    ("pins", check_pins),
    ("image pins", check_image_pins),
    ("uv version", check_uv_version),
    ("release list", check_release_list),
    ("exception text", check_exception_text),
    ("secret names", check_secret_names),
    ("client names", check_client_names),
)
EXIT_CODES = {Answer.PASSED: 40, Answer.FAILED: 41, Answer.COULDNT_CHECK: 43}


def check_import(root: Path) -> None:
    """A .venv from another checkout runs that checkout's checks."""
    if not Path(sds.__file__ or "").is_relative_to(root):
        raise CouldntCheckError(f"the .venv holds another copy of sds: {sds.__file__}")


def run_in(root: Path, name: str, check: Callable[[Path], Found]) -> Result:
    def in_this_tree() -> Found:
        check_import(root)
        return check(root)

    return run_check(name, in_this_tree)


def answer(results: Iterable[Result]) -> int:
    """Print each result as it comes and then the combined one, and give its exit code."""
    given = []
    for result in results:
        given.append(result)
        for line in (str(result), *result.notes):
            print(line, flush=True)
    combined = combine("all checks", given)
    print(combined, flush=True)
    return EXIT_CODES[combined.answer]


def main() -> int:
    root = Path.cwd().resolve()
    return answer(run_in(root, name, check) for name, check in CHECKS)


if __name__ == "__main__":
    sys.exit(main())
