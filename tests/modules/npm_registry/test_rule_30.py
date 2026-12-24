"""Rule 30, the npm registry reader's part: a version number from the registry is checked before
it's used. The name must be the one asked for, and the version SemVer's three numbers alone;
anything else is couldn't check, and no reason repeats what the registry sent. So is its advisory
data: each advisory's id and range, and the published versions the fix is chosen from."""

import pytest

from sds.checks.run_check import CouldntCheckError
from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.installed import LockedDependency
from sds.modules.npm_registry.advisories import Vulnerable, batches
from sds.modules.npm_registry.reader import Latest
from tests.modules.npm_registry.conftest import MARKER, advisories, latest, one, published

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


GOOD_ADVISORY = {"id": 1, "vulnerable_versions": "<2.0.0"}
BAD_ADVISORY_REPLIES = {
    "not JSON": Reply(200, f"not json {MARKER}".encode()),
    "not an object": Reply(200, b"[]"),
    "the dependency's entry isn't a list": Reply(200, b'{"left-pad": {"id": 1}}'),
    "an advisory that isn't an object": advisories(MARKER),
    "no id": advisories({"vulnerable_versions": "<2.0.0"}),
    "an id that isn't a whole number": advisories({"id": MARKER, "vulnerable_versions": "<2.0.0"}),
    "an id that's true": advisories({"id": True, "vulnerable_versions": "<2.0.0"}),
    "an id of zero": advisories({"id": 0, "vulnerable_versions": "<2.0.0"}),
    "no range": advisories({"id": 1}),
    "a range that isn't text": advisories({"id": 1, "vulnerable_versions": 2}),
    "a range not in the form read": advisories({"id": 1, "vulnerable_versions": f"^1 {MARKER}"}),
    "a server error": Reply(500, MARKER.encode()),
}
BAD_PUBLISHED_REPLIES = {
    "not JSON": Reply(200, f"not json {MARKER}".encode()),
    "another dependency's": published("2.0.0", name=MARKER),
    "versions that aren't an object": Reply(200, b'{"name": "left-pad", "versions": ["2.0.0"]}'),
    "not found": Reply(404, MARKER.encode()),
}


@pytest.mark.parametrize("case", BAD_ADVISORY_REPLIES)
def test_rule_30_an_advisory_reply_that_fails_its_check_is_couldnt_check_never_a_pass(
    reader, registry, case
):
    registry.answer(BAD_ADVISORY_REPLIES[case])
    answer = one(reader, "left-pad", "1.0.0")
    assert answer.answer is Vulnerable.COULDNT_CHECK
    assert MARKER not in answer.reason


@pytest.mark.parametrize("case", BAD_PUBLISHED_REPLIES)
def test_rule_30_a_published_versions_reply_that_fails_its_check_is_couldnt_check(
    reader, registry, case
):
    registry.answer(BAD_PUBLISHED_REPLIES[case])
    with pytest.raises(CouldntCheckError) as raised:
        reader.fix("left-pad", "1.0.0", "<2.0.0")
    assert MARKER not in str(raised.value)


def test_rule_30_a_published_key_that_isnt_a_release_version_is_never_the_fix(reader, registry):
    registry.answer(published(MARKER, "2.0.0-rc.1", "2.0.1"))
    assert reader.fix("left-pad", "1.0.0", "<2.0.0") == "2.0.1"


@pytest.mark.parametrize("severity", [MARKER, "HIGH", "medium", "none", 3, True, None, ["high"]])
def test_rule_30_a_seriousness_npm_doesnt_document_is_told_as_unknown_and_never_repeated(
    reader, registry, severity
):
    registry.answer(advisories(GOOD_ADVISORY | {"severity": severity}))
    answer = one(reader, "left-pad", "1.0.0")
    assert answer.answer is Vulnerable.VULNERABLE
    assert answer.seriousness == "unknown"


def test_rule_30_one_dependencys_bad_entry_leaves_the_others_in_its_batch_checked(reader, registry):
    odd, pad = LockedDependency("is-odd", "3.0.1"), LockedDependency("left-pad", "1.0.0")
    registry.answer(Reply(200, b'{"is-odd": 7, "left-pad": []}'))
    [batch] = batches([odd, pad])
    found = reader.advisories(batch)
    assert found[odd].answer is Vulnerable.COULDNT_CHECK
    assert found[pad].answer is Vulnerable.NOT_VULNERABLE
