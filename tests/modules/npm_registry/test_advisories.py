"""The npm registry module's read of a known vulnerability: the registry's advisory data for one
installed version, then, when an advisory's range holds it, the published versions, for the fix."""

import json

import pytest

from sds.identity_and_secrets.outbound import Reply
from sds.modules.npm_registry.advisories import ADVISORIES_PATH, NO_ADVISORY, Vulnerability
from sds.modules.npm_registry.reader import HOST
from tests.modules.npm_registry.conftest import MARKER, advisories, published


def test_no_advisory_is_not_vulnerable_and_asks_for_nothing_more(reader, registry):
    registry.answer(advisories(name="lodash"))
    assert reader.vulnerability("lodash", "4.17.20") == NO_ADVISORY
    [sent] = registry.sent
    assert (sent.method, sent.url) == ("POST", f"https://{HOST}{ADVISORIES_PATH}")
    assert json.loads(sent.body) == {"lodash": ["4.17.20"]}
    assert "Authorization" not in sent.headers


def test_an_advisory_that_holds_the_version_gives_its_id_range_and_lowest_fix(reader, registry):
    registry.answer(
        advisories({"id": 1096302, "vulnerable_versions": "<4.17.21"}, name="lodash"),
        published("4.17.20", "4.17.21", "4.17.22-rc.1", "4.17.22", name="lodash"),
    )
    answer = reader.vulnerability("lodash", "4.17.20")
    assert answer == Vulnerability.of(("1096302",), "<4.17.21", "4.17.21")
    assert registry.sent[1].method == "GET"
    assert registry.sent[1].url == f"https://{HOST}/lodash"


def test_every_advisory_that_holds_the_version_is_named_and_the_fix_is_outside_them_all(
    reader, registry
):
    registry.answer(
        advisories(
            {"id": 20, "vulnerable_versions": "<1.2.0"},
            {"id": 10, "vulnerable_versions": ">=1.0.0 <1.4.0"},
            {"id": 30, "vulnerable_versions": ">=3.0.0"},
        ),
        published("1.0.0", "1.2.0", "1.4.0", "2.0.0"),
    )
    answer = reader.vulnerability("left-pad", "1.0.0")
    assert answer == Vulnerability.of(("10", "20"), ">=1.0.0 <1.4.0 || <1.2.0", "1.4.0")


def test_an_advisory_whose_range_doesnt_hold_the_version_is_left_out(reader, registry):
    registry.answer(advisories({"id": 1, "vulnerable_versions": "<1.0.0"}))
    assert reader.vulnerability("left-pad", "1.3.0") == NO_ADVISORY
    assert len(registry.sent) == 1


def test_no_published_version_outside_the_range_is_vulnerable_with_no_fix(reader, registry):
    registry.answer(advisories({"id": 7, "vulnerable_versions": "*"}), published("1.0.0", "1.1.0"))
    assert reader.vulnerability("left-pad", "1.0.0") == Vulnerability.of(("7",), "*", None)


@pytest.mark.parametrize(
    "replies",
    [
        (Reply(500, MARKER.encode()),),
        (advisories({"id": 1, "vulnerable_versions": "<2.0.0"}), Reply(404, MARKER.encode())),
    ],
    ids=["the advisories", "the published versions"],
)
def test_a_read_that_fails_is_couldnt_check(reader, registry, replies):
    registry.answer(*replies)
    answer = reader.vulnerability("left-pad", "1.0.0")
    assert answer.reason
    assert answer.advisories == ()
    assert MARKER not in answer.reason


def test_a_name_that_isnt_npms_is_refused_before_anything_is_sent(reader, registry):
    with pytest.raises(ValueError):
        reader.vulnerability("../secrets", "1.0.0")
    assert registry.sent == []
