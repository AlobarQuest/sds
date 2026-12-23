"""Intake's npm reporter, for house rule 7: a known vulnerability in a member's dependency, from the
registry's advisory data, starts a security patch's work through the "something happened" door."""

from sds.intake.answers import Refusal, Taken
from sds.intake.kinds_of_fact import NPM_KNOWN_VULNERABILITY
from sds.members_and_directives.kinds_of_change import SECURITY_PATCH
from sds.modules.npm_registry.advisories import Vulnerability, Vulnerable
from sds.modules.toolchain import npm
from sds.orchestrator.actors import ActorKind
from sds.orchestrator.stop import Switch
from sds.propose.dependency import NO_NEW_VERSION
from sds.record.member_entries import Reported
from tests.intake.npm.conftest import EVERY, NAMED, NOW

FIXED = Vulnerability.of(("1096302",), "<1.3.1", "1.3.1")


def test_a_known_vulnerability_starts_a_security_patch(reporter, registry, works, member_record):
    registry.vulnerabilities["left-pad"] = FIXED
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


def test_with_no_published_fix_it_still_starts_work_whose_fix_is_none(
    reporter, registry, works, member_record
):
    registry.vulnerabilities["left-pad"] = Vulnerability.of(("7",), "*", None)
    [answer] = reporter.report(NOW)
    assert works.entries(answer.answer.work)[0].kind == SECURITY_PATCH.name
    [_, fact] = member_record.entries(NAMED)
    assert dict(fact.values)["fixed"] == NO_NEW_VERSION


def test_a_fix_make_cant_move_to_is_refused_once_and_starts_nothing(
    reporter, dependencies, registry, works
):
    """The vulnerability's refusal stands for the newer release's, which would be the same alert."""
    registry.versions["left-pad"] = "1.4.0"
    registry.vulnerabilities["left-pad"] = FIXED
    dependencies.refused["left-pad"] = npm.Refusal.NOT_A_KEPT_FORM
    [answer] = reporter.report(NOW)
    assert answer.answer.refusal is Refusal.CANT_UPDATE
    assert "vulnerability" in answer.answer.reason
    assert works.kept == []


def test_a_vulnerability_with_no_fix_is_reported_though_make_cant_update_it(
    reporter, dependencies, registry, works
):
    registry.vulnerabilities["left-pad"] = Vulnerability.of(("7",), "*", None)
    dependencies.refused["left-pad"] = npm.Refusal.NOT_A_KEPT_FORM
    [answer] = reporter.report(NOW)
    assert works.entries(answer.answer.work)[0].kind == SECURITY_PATCH.name


def test_a_newer_release_and_a_vulnerability_start_one_work_each(reporter, registry, works):
    registry.versions["left-pad"] = "1.4.0"
    registry.vulnerabilities["left-pad"] = FIXED
    answers = reporter.report(NOW)
    assert [answer.answer.taken for answer in answers] == [Taken.STORED, Taken.STORED]
    assert len({answer.answer.work for answer in answers}) == 2


def test_the_same_vulnerability_reported_again_finds_its_one_work(reporter, registry, works):
    registry.vulnerabilities["left-pad"] = FIXED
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
    registry.vulnerability = lambda name, installed: asked.append(name) or FIXED
    reporter.stop = StopsOnSecondAsk()
    assert reporter.report(NOW) == ()
    assert asked == []
    assert works.kept == []
