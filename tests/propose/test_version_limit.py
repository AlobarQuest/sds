"""Propose's check of a dependency update against its member's version limits (D-137, D-138)."""

import pytest

from sds.checks.result import Answer
from sds.checks.run_check import Found, run_check
from sds.members_and_directives.people import Client, Member
from sds.members_and_directives.version_limits import VersionLimit
from sds.propose.dependency import Dependency
from sds.propose.version_limit import check_version_limits

CLIENT = Client("Client A", "a login at the client's identity provider")
MEMBER = Member("app-a", CLIENT)
OTHER_MEMBER = Member("app-b", CLIENT)
NAME = "marked-dependency-zq"
PAST = "the new version is past the client's version limit"


def update(new, name=NAME):
    return Dependency(name=name, old="5.0.0", new=new)


def below(version, dependency=NAME, member=MEMBER):
    return VersionLimit(member=member, dependency=dependency, below=version)


def answer(new, *limits, name=NAME):
    def check() -> Found:
        return check_version_limits(update(new, name), MEMBER, limits)

    return run_check("made-up check", check)


def test_a_version_under_the_limit_passes():
    assert answer("5.9.9", below("6.0.0")).answer is Answer.PASSED


@pytest.mark.parametrize("new", ["6.0.0", "6.0.0-rc.1", "6.0.0-rc.1+b1", "6.0.1", "7.0.0"])
def test_a_version_at_or_past_the_limit_fails(new):
    result = answer(new, below("6.0.0"))
    assert result.answer is Answer.FAILED
    assert result.reason == PAST


def test_the_numbers_compare_major_first_then_minor_then_patch():
    assert answer("7.0.0", below("6.1.0")).answer is Answer.FAILED
    assert answer("6.0.9", below("6.1.0")).answer is Answer.PASSED
    assert answer("6.1.0", below("6.1.1")).answer is Answer.PASSED


def test_with_no_limit_the_update_passes():
    result = answer("99.0.0")
    assert result.answer is Answer.PASSED
    assert result.examined == "1 dependency update"


def test_another_dependencys_limit_doesnt_apply():
    assert answer("7.0.0", below("6.0.0", dependency="another-dependency")).answer is Answer.PASSED


def test_a_name_that_differs_only_in_case_doesnt_apply():
    assert answer("7.0.0", below("6.0.0", dependency=NAME.upper())).answer is Answer.PASSED


def test_two_applying_limits_one_passed_fails_with_one_problem():
    result = answer("7.0.0", below("8.0.0"), below("6.0.0"))
    assert result.answer is Answer.FAILED
    assert result.reason == PAST


def test_each_passed_limit_is_one_problem():
    found = check_version_limits(update("7.0.0"), MEMBER, (below("6.0.0"), below("6.5.0")))
    assert found.problems == (PAST, PAST)
    assert found.count == 1


def test_a_limit_for_another_member_is_the_callers_mistake():
    with pytest.raises(ValueError, match="a version limit for another member"):
        check_version_limits(update("5.9.9"), MEMBER, (below("6.0.0", member=OTHER_MEMBER),))


def test_no_result_repeats_a_version_or_the_name():
    result = answer("7.31.4-zq", below("6.0.0"))
    texts = (NAME, "7.31.4", "zq", "6.0.0")
    shown = (result.check, result.reason, result.examined, *result.notes, str(result))
    assert all(text not in each for each in shown for text in texts)


def test_limits_given_once_through_are_each_read():
    limits = iter((below("6.0.0"),))
    found = check_version_limits(update("7.0.0"), MEMBER, limits)
    assert found.problems == (PAST,)
