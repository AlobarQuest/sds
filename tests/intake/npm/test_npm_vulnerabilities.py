"""Intake's npm reporter, for house rule 7: a known vulnerability in a member's dependency, from the
registry's advisory data, starts a security patch's work through the "something happened" door."""

import pytest

from sds.checks.run_check import CouldntCheckError
from sds.intake.answers import Refusal, Taken
from sds.intake.kinds_of_fact import NPM_KNOWN_VULNERABILITY
from sds.intake.npm_reports import KnownVulnerability, NpmReport
from sds.members_and_directives.kinds_of_change import SECURITY_PATCH
from sds.modules.github.installed import LockedDependency
from sds.modules.npm_registry.advisories import Vulnerability, Vulnerable
from sds.modules.toolchain import npm
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.stop import Switch
from sds.propose.dependency import NO_NEW_VERSION
from sds.record.member_entries import Reported
from tests.intake.npm.conftest import EVERY, NAMED, NOW

KNOWN = Vulnerability.of(("1096302",), "<1.3.1", "high")
LEFT_PAD = LockedDependency("left-pad", "1.3.0")
TOLD = KnownVulnerability(NAMED, LEFT_PAD, "high")
TOLD_WITH_NO_FIX = KnownVulnerability(NAMED, LEFT_PAD, "high", no_fix_published=True)


@pytest.fixture
def fixable(registry):
    """left-pad 1.3.0 has a known vulnerability, and 1.3.1 fixes it."""
    registry.vulnerabilities["left-pad"] = KNOWN
    registry.fixes["left-pad"] = "1.3.1"


def known(reports):
    return [report for report in reports if type(report) is KnownVulnerability]


def of_intake(reports):
    return [report for report in reports if type(report) is NpmReport]


def test_a_known_vulnerability_starts_a_security_patch(reporter, fixable, works, member_record):
    [answer] = reporter.report(NOW)
    assert answer.answer.taken is Taken.STORED
    [first] = works.entries(answer.answer.work)
    assert (first.kind, first.by.kind) == (SECURITY_PATCH.name, ActorKind.MODULE)
    [_, fact] = member_record.entries(NAMED)
    assert type(fact) is Reported
    assert fact.kind == NPM_KNOWN_VULNERABILITY.name
    assert dict(fact.values) == {
        "dependency": "left-pad",
        "installed": "1.3.0",
        "advisories": "1096302",
        "vulnerable": "<1.3.1",
        "fixed": "1.3.1",
    }


def test_with_no_published_fix_it_starts_work_whose_fix_is_none_and_is_told(
    reporter, registry, works, member_record
):
    registry.vulnerabilities["left-pad"] = Vulnerability.of(("7",), "*", "high")
    [answer, told] = reporter.report(NOW)
    assert told == TOLD_WITH_NO_FIX
    assert works.entries(answer.answer.work)[0].kind == SECURITY_PATCH.name
    [_, fact] = member_record.entries(NAMED)
    assert dict(fact.values)["fixed"] == NO_NEW_VERSION


def test_a_fix_make_cant_move_to_is_refused_once_and_starts_nothing(
    reporter, dependencies, registry, fixable, works
):
    """The vulnerability's refusal stands for the newer release's, which would be the same alert."""
    registry.versions["left-pad"] = "1.4.0"
    dependencies.refused["left-pad"] = npm.Refusal.NOT_A_KEPT_FORM
    reports = reporter.report(NOW)
    [answer] = of_intake(reports)
    assert known(reports) == [TOLD]
    assert answer.answer.refusal is Refusal.CANT_UPDATE
    assert "vulnerability" in answer.answer.reason
    assert works.kept == []


def test_a_vulnerability_with_no_fix_is_reported_though_make_cant_update_it(
    reporter, dependencies, registry, works
):
    registry.vulnerabilities["left-pad"] = Vulnerability.of(("7",), "*", "high")
    dependencies.refused["left-pad"] = npm.Refusal.NOT_A_KEPT_FORM
    [answer, told] = reporter.report(NOW)
    assert told == TOLD_WITH_NO_FIX
    assert works.entries(answer.answer.work)[0].kind == SECURITY_PATCH.name


def test_a_newer_release_and_a_vulnerability_start_one_work_each(
    reporter, registry, fixable, works
):
    registry.versions["left-pad"] = "1.4.0"
    answers = reporter.report(NOW)
    assert [answer.answer.taken for answer in answers] == [Taken.STORED, Taken.STORED]
    assert len({answer.answer.work for answer in answers}) == 2


def test_the_same_vulnerability_reported_again_finds_its_one_work(reporter, fixable, works):
    [first] = reporter.report(NOW)
    [again] = reporter.report(NOW + EVERY)
    assert again.answer.work == first.answer.work
    assert len(works.kept) == 1


def test_an_advisory_read_that_couldnt_check_is_couldnt_check_and_starts_nothing(
    reporter, registry, works
):
    registry.vulnerabilities["left-pad"] = Vulnerability(
        Vulnerable.COULDNT_CHECK, reason="the registry's advisories answered 500"
    )
    [answer] = reporter.report(NOW)
    assert answer.answer.taken is Taken.COULDNT_CHECK
    assert answer.answer.reason == "the registry's advisories answered 500"
    assert works.kept == []


def test_a_stop_after_the_latest_read_reads_no_advisory(reporter, registry, works):
    class StopsOnSecondAsk:
        def __init__(self):
            self.asked = 0

        def ask(self, stage):
            self.asked += 1
            return Switch.CLEAR if self.asked == 1 else Switch.STOPPED

    asked = []
    registry.advisories = lambda batch: asked.append(batch) or {}
    reporter.stop = StopsOnSecondAsk()
    assert reporter.report(NOW) == ()
    assert asked == []
    assert works.kept == []


def test_a_vulnerable_nested_dependency_is_reported_and_starts_no_work(
    reporter, dependencies, registry, works
):
    dependencies.nested = [("deep", "0.1.0")]
    registry.vulnerabilities["deep"] = KNOWN
    registry.fixes["deep"] = "0.2.0"
    assert reporter.report(NOW) == (
        KnownVulnerability(NAMED, LockedDependency("deep", "0.1.0"), "high"),
    )
    assert works.kept == []


def test_two_versions_of_one_dependency_are_both_checked_and_only_the_direct_one_starts_work(
    reporter, dependencies, registry, fixable, works
):
    nested = LockedDependency("left-pad", "0.9.0")
    dependencies.nested = [nested, LEFT_PAD]
    reports = reporter.report(NOW)
    assert sorted(registry.asked_about) == [nested, LEFT_PAD]
    assert known(reports) == [KnownVulnerability(NAMED, nested, "high")]
    [answer] = of_intake(reports)
    assert answer.answer.taken is Taken.STORED
    assert len(works.kept) == 1


def test_a_linked_dependency_is_named_as_skipped_and_the_rest_are_checked(
    reporter, dependencies, fixable
):
    dependencies.others = {"linked": frozenset({"shared"})}
    skipped, patch = reporter.report(NOW)
    assert (skipped.dependency, skipped.answer.taken) == ("shared", Taken.COULDNT_CHECK)
    assert "skipped" in skipped.answer.reason
    assert patch.answer.taken is Taken.STORED
    # Its report names it, so what was told of it stays open, and it keeps no other alert open.
    assert skipped.unchecked == {"shared"}
    assert NAMED in reporter.looked


def test_an_aliased_dependency_is_named_as_not_looked_at_for_a_newer_release(
    reporter, dependencies, registry
):
    dependencies.others = {"aliased": frozenset({"compat"})}
    [told] = reporter.report(NOW)
    assert (told.dependency, told.answer.taken) == ("compat", Taken.COULDNT_CHECK)
    assert "compat" not in registry.asked


def test_nested_dependencies_that_couldnt_be_checked_are_named_in_one_report(
    reporter, dependencies, registry
):
    dependencies.nested = [("deep", "0.1.0"), ("deeper", "0.1.0"), ("odd", "zz-not-a-version")]
    dependencies.others = {"unread": frozenset({"bare"}), "unnamed": 2}
    unread = Vulnerability(
        Vulnerable.COULDNT_CHECK, reason="the registry's advisories answered 500"
    )
    registry.vulnerabilities |= {"deep": unread, "deeper": unread}
    [told] = reporter.report(NOW)
    assert (told.dependency, told.answer.taken) == (None, Taken.COULDNT_CHECK)
    assert "answered 500: deep, deeper" in told.answer.reason
    for named in ("odd", "bare", "in the lock file: 2"):
        assert named in told.answer.reason
    assert "zz-not-a-version" not in told.answer.reason
    assert told.unchecked == {"deep", "deeper", "odd", "bare"}


def test_a_fix_that_couldnt_be_read_is_couldnt_check_and_the_vulnerability_is_still_told(
    reporter, registry, fixable, works
):
    registry.fixes["left-pad"] = CouldntCheckError("the published versions answered 500")
    reports = reporter.report(NOW)
    [answer] = of_intake(reports)
    assert answer.answer.taken is Taken.COULDNT_CHECK
    assert known(reports) == [TOLD]
    assert works.kept == []
    assert NAMED not in reporter.looked


def test_a_look_whose_advisories_couldnt_all_be_read_isnt_whole(reporter, dependencies, registry):
    dependencies.nested = [("deep", "0.1.0")]
    registry.vulnerabilities["deep"] = Vulnerability(Vulnerable.COULDNT_CHECK, reason="made up")
    reporter.report(NOW)
    assert reporter.looked == {None}

    del registry.vulnerabilities["deep"]
    reporter.report(NOW + EVERY)
    assert reporter.looked == {None, NAMED}


def test_a_look_whose_newer_releases_couldnt_all_be_read_isnt_whole(reporter, registry):
    latest = registry.versions.pop("left-pad")
    reporter.report(NOW)
    assert reporter.looked == {None}

    registry.versions["left-pad"] = latest
    reporter.report(NOW + EVERY)
    assert reporter.looked == {None, NAMED}
