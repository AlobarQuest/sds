"""The npm registry module's read of known vulnerabilities: the registry's advisory data for a batch
of installed dependencies, and, for one that's vulnerable, the published versions, for the fix."""

import json

import pytest

from sds.checks.run_check import CouldntCheckError
from sds.identity_and_secrets.outbound import Reply
from sds.modules.github.installed import LockedDependency
from sds.modules.npm_registry.advisories import (
    ADVISORIES_PATH,
    LARGEST_ASK,
    MOST_ASKED,
    NO_ADVISORY,
    Vulnerability,
    Vulnerable,
    batches,
)
from sds.modules.npm_registry.reader import HOST
from tests.modules.npm_registry.conftest import MARKER, advisories, one, published


def test_no_advisory_is_not_vulnerable_and_asks_for_nothing_more(reader, registry):
    registry.answer(advisories(name="lodash"))
    assert one(reader, "lodash", "4.17.20") == NO_ADVISORY
    [sent] = registry.sent
    assert (sent.method, sent.url) == ("POST", f"https://{HOST}{ADVISORIES_PATH}")
    assert json.loads(sent.body) == {"lodash": ["4.17.20"]}
    assert "Authorization" not in sent.headers


def test_an_advisory_that_holds_the_version_gives_its_id_range_and_lowest_fix(reader, registry):
    registry.answer(
        advisories(
            {"id": 1096302, "vulnerable_versions": "<4.17.21", "severity": "high"}, name="lodash"
        ),
        published("4.17.20", "4.17.21", "4.17.22-rc.1", "4.17.22", name="lodash"),
    )
    answer = one(reader, "lodash", "4.17.20")
    assert answer == Vulnerability.of(("1096302",), "<4.17.21", "high")
    assert reader.fix("lodash", "4.17.20", answer.vulnerable) == "4.17.21"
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
    answer = one(reader, "left-pad", "1.0.0")
    assert (answer.advisories, answer.vulnerable) == (("10", "20"), ">=1.0.0 <1.4.0 || <1.2.0")
    assert reader.fix("left-pad", "1.0.0", answer.vulnerable) == "1.4.0"


def test_an_advisory_whose_range_doesnt_hold_the_version_is_left_out(reader, registry):
    registry.answer(advisories({"id": 1, "vulnerable_versions": "<1.0.0"}))
    assert one(reader, "left-pad", "1.3.0") == NO_ADVISORY
    assert len(registry.sent) == 1


def test_no_published_version_outside_the_range_is_vulnerable_with_no_fix(reader, registry):
    registry.answer(advisories({"id": 7, "vulnerable_versions": "*"}), published("1.0.0", "1.1.0"))
    answer = one(reader, "left-pad", "1.0.0")
    assert answer.answer is Vulnerable.VULNERABLE
    assert reader.fix("left-pad", "1.0.0", answer.vulnerable) is None


def test_an_advisory_read_that_fails_is_couldnt_check(reader, registry):
    registry.answer(Reply(500, MARKER.encode()))
    answer = one(reader, "left-pad", "1.0.0")
    assert answer.answer is Vulnerable.COULDNT_CHECK
    assert answer.advisories == ()
    assert MARKER not in answer.reason


def test_a_published_versions_read_that_fails_is_couldnt_check_never_no_fix(reader, registry):
    registry.answer(Reply(404, MARKER.encode()))
    with pytest.raises(CouldntCheckError) as raised:
        reader.fix("left-pad", "1.0.0", "<2.0.0")
    assert MARKER not in str(raised.value)


def test_a_name_that_isnt_npms_is_refused_before_anything_is_sent(reader, registry):
    with pytest.raises(ValueError):
        batches([LockedDependency("../secrets", "1.0.0")])
    with pytest.raises(ValueError):
        batches([LockedDependency("left-pad", "latest")])
    with pytest.raises(ValueError):
        reader.fix("../secrets", "1.0.0", "<2.0.0")
    assert registry.sent == []


def test_one_request_asks_about_every_dependency_in_its_batch_with_each_of_its_versions(
    reader, registry
):
    old, new = LockedDependency("left-pad", "1.0.0"), LockedDependency("left-pad", "2.0.0")
    other = LockedDependency("is-odd", "3.0.1")
    registry.answer(advisories({"id": 1, "vulnerable_versions": "<2.0.0", "severity": "low"}))
    [batch] = batches([new, other, old, new])
    found = reader.advisories(batch)
    [sent] = registry.sent
    assert json.loads(sent.body) == {"is-odd": ["3.0.1"], "left-pad": ["1.0.0", "2.0.0"]}
    assert found == {
        old: Vulnerability.of(("1",), "<2.0.0", "low"),
        new: NO_ADVISORY,
        other: NO_ADVISORY,
    }


def test_a_batch_holds_at_most_its_set_count_and_size_and_together_they_hold_everything():
    short = [LockedDependency(f"a-{number}", "1.0.0") for number in range(2 * MOST_ASKED + 1)]
    long = [
        LockedDependency(f"{number}-".ljust(214, "b"), "1.0.0-" + "c" * 240)
        for number in range(MOST_ASKED)
    ]
    assert len(batches(short)) == 3
    assert len(batches(long)) > 1
    for asked in (short, long):
        made = batches(asked)
        assert sorted(each for batch in made for each in batch.dependencies) == sorted(asked)
        assert all(len(batch.dependencies) <= MOST_ASKED for batch in made)
        assert all(len(batch.body) <= LARGEST_ASK for batch in made)


def test_a_batch_that_fails_makes_each_of_its_dependencies_couldnt_check(reader, registry):
    registry.answer(Reply(503, b""))
    asked = [LockedDependency("left-pad", "1.0.0"), LockedDependency("is-odd", "3.0.1")]
    [batch] = batches(asked)
    found = reader.advisories(batch)
    assert set(found) == set(asked)
    assert {each.answer for each in found.values()} == {Vulnerable.COULDNT_CHECK}


@pytest.mark.parametrize(
    ("severities", "told"),
    [
        (["info"], "info"),
        (["low", "critical", "moderate"], "critical"),
        ([None], "unknown"),
        (["high", None], "high, and unknown for another advisory"),
    ],
)
def test_the_seriousness_told_is_the_most_serious_advisorys(reader, registry, severities, told):
    found = [
        {"id": number, "vulnerable_versions": "*"} | ({"severity": given} if given else {})
        for number, given in enumerate(severities, start=1)
    ]
    registry.answer(advisories(*found))
    assert one(reader, "left-pad", "1.0.0").seriousness == told
