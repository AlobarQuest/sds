"""Rule 11, the Warden's read's part: the record names who acted, and a read isn't an act. The
Warden's read adds no entry, so the record names no one for it; the instance names the Warden only
for an act (`../wardens_paths/test_rule_11.py`)."""

import pytest

from tests.instance.web.wardens_read.conftest import A_PAGE, ONE_WORK


@pytest.mark.parametrize("path", [A_PAGE, ONE_WORK])
def test_rule_11_the_wardens_read_adds_nothing_to_the_record(read, at_decide, record, path):
    at_decide("work-a")
    kept = list(record.kept)
    assert read(path).status_code == 200
    assert record.kept == kept
