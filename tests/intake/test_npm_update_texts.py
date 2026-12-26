"""What the client is told an npm update will do: one below 1.0 may change how the app behaves,
whatever kind of change its major version makes it, and that's said of no other within its major
version."""

import pytest

from sds.intake.kinds_of_fact import NPM_NEWER_VERSION
from sds.intake.npm_texts import NPM_TEXTS
from sds.members_and_directives.kinds_of_change import (
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)

MAY_CHANGE = "This update may change how the app behaves"


def sees(change, locked, latest):
    text = NPM_TEXTS.for_pair(NPM_NEWER_VERSION.name, change.name)
    assert text is not None
    values = {"dependency": "sharp", "locked": locked, "latest": latest}
    return text.filled(values)["what_the_client_sees"]


@pytest.mark.parametrize(
    ("change", "locked", "latest"),
    [
        (WITHIN_ITS_MAJOR_VERSION, "0.2.4", "0.3.0"),
        (WITHIN_ITS_MAJOR_VERSION, "0.2.4", "0.2.5"),
        (TO_A_NEW_MAJOR_VERSION, "0.9.0", "1.0.0"),
        (TO_A_NEW_MAJOR_VERSION, "2.3.1", "3.0.0"),
    ],
)
def test_an_update_that_may_change_behavior_says_so(change, locked, latest):
    assert sees(change, locked, latest).startswith(MAY_CHANGE)


@pytest.mark.parametrize(
    ("locked", "latest"), [("1.0.0", "1.1.0"), ("10.0.0", "10.2.0"), ("2.0.3", "2.0.4")]
)
def test_an_update_within_a_major_version_from_one_on_says_nothing_should_change(locked, latest):
    said = sees(WITHIN_ITS_MAJOR_VERSION, locked, latest)
    assert said.startswith("Nothing should change")
    assert MAY_CHANGE not in said
