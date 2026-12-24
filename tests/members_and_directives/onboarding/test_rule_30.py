"""Rule 30: what a person types is checked before it's used. A footprint file that fails its checks
is refused before the command asks the landlord anything or adds anything."""

import pytest

from sds.members_and_directives.onboarding_file import OnboardingFileError
from tests.members_and_directives.onboarding.conftest import FOOTPRINT, MEMBER

WRONG = {
    "an owner that isn't GitHub's": FOOTPRINT.replace('"example-owner"', '"not an owner"'),
    "a command npm doesn't declare": FOOTPRINT.replace('"build"', '"deploy"'),
    "a health host that isn't a host": FOOTPRINT.replace(
        'health_host = "app.example.test"', 'health_host = "made-up-text/x"'
    ),
    "a health host with a part too long": FOOTPRINT.replace(
        'health_host = "app.example.test"', f'health_host = "{"a" * 64}.made-up-text.test"'
    ),
    "a running commit host too long": FOOTPRINT.replace(
        'running_commit_host = "app.example.test"',
        f'running_commit_host = "{"a." * 126}made-up-text"',
    ),
    "a port that isn't one": FOOTPRINT.replace("port = 3000", "port = 0"),
    "a database to create that the footprint doesn't name": FOOTPRINT.replace(
        'databases = ["database-resource-1"]\n', ""
    ),
}


@pytest.mark.parametrize("footprint", WRONG.values(), ids=WRONG.keys())
def test_rule_30_a_footprint_file_that_fails_its_checks_is_refused_and_nothing_is_done(
    run, record, landlord, footprint
):
    with pytest.raises(OnboardingFileError) as refused:
        run(footprint)
    assert "made-up-text" not in str(refused.value)
    assert (record.kept, landlord.asked) == ([], [])


@pytest.mark.parametrize("footprint", WRONG.values(), ids=WRONG.keys())
def test_rule_30_a_correction_whose_file_fails_its_checks_is_refused_and_nothing_is_done(
    run, onboarded, record, landlord, footprint
):
    kept = record.entries(MEMBER)
    with pytest.raises(OnboardingFileError):
        run(footprint)
    assert (record.entries(MEMBER), landlord.asked) == (kept, [])
