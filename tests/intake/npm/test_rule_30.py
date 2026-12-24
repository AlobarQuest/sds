"""Rule 30, the npm reporter's part: a dependency's name and locked version come from the member's
files, outside SDS, and are checked before they're used. One that isn't npm's name or a full SemVer
version is couldn't check, for that dependency alone, and the registry isn't asked about it."""

import pytest

from sds.intake.answers import Taken
from tests.intake.npm.conftest import NOW

MARKER = "zz-lock-marker-p4"


@pytest.mark.parametrize(
    "locked",
    [
        {"left-pad": f"git+https://example.test/{MARKER}"},
        {"left-pad": f"^1.3.0-{MARKER}!"},
        {f"../{MARKER}": "1.3.0"},
        {"left-pad": 130},
    ],
)
def test_rule_30_a_locked_version_or_name_that_isnt_npms_is_couldnt_check(
    reporter, dependencies, registry, works, locked
):
    dependencies.locked = locked
    [answer] = reporter.report(NOW)
    assert answer.answer.taken is Taken.COULDNT_CHECK
    assert MARKER not in answer.answer.reason
    assert registry.asked == []
    assert works.kept == []


def test_rule_30_locked_versions_that_arent_names_and_texts_are_couldnt_check(
    reporter, dependencies, works
):
    dependencies.locked = ["left-pad", "1.3.0"]
    [answer] = reporter.report(NOW)
    assert answer.answer.taken is Taken.COULDNT_CHECK
    assert works.kept == []


def test_rule_30_only_a_checked_name_and_version_is_asked_about(reporter, dependencies, registry):
    dependencies.nested = [("deep", "0.1.0"), ("odd", MARKER), ("long", "1.0.0-" + "a" * 300)]
    reporter.report(NOW)
    assert sorted(registry.asked_about) == [("deep", "0.1.0"), ("left-pad", "1.3.0")]
