"""Rule 30, the npm registry reader's part: a version number from the registry is checked before
it's used. The name must be the one asked for, and the version SemVer's three numbers alone;
anything else is couldn't check, and no reason repeats what the registry sent."""

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.npm_registry.reader import Latest
from tests.modules.npm_registry.conftest import MARKER, latest

BAD_REPLIES = {
    "another dependency": latest(MARKER),
    "a version that isn't SemVer": latest(version=f"v1-{MARKER}"),
    "a pre-release": latest(version="2.0.0-beta.1"),
    "a version that isn't text": latest(version=2),
    "no version": Reply(200, b'{"name": "left-pad"}'),
    "not JSON": Reply(200, f"not json {MARKER}".encode()),
    "not an object": Reply(200, b'["left-pad", "1.3.0"]'),
    "a key twice": Reply(200, b'{"name": "left-pad", "version": "1.3.0", "version": "9.0.0"}'),
    "not found": Reply(404, MARKER.encode()),
    "a server error": Reply(500, MARKER.encode()),
    "a redirect": Reply(302, MARKER.encode()),
}


@pytest.mark.parametrize("case", BAD_REPLIES)
def test_rule_30_a_reply_that_isnt_the_asked_dependencys_release_version_is_couldnt_check(
    reader, registry, case
):
    registry.answer(BAD_REPLIES[case])
    answer = reader.latest("left-pad")
    assert answer.answer is Latest.COULDNT_CHECK
    assert answer.version is None
    assert MARKER not in answer.reason


def test_rule_30_other_keys_in_a_good_reply_are_left_unread(reader, registry):
    registry.answer(latest(description=MARKER, dist={"tarball": MARKER}))
    assert reader.latest("left-pad").version == "1.3.0"
