"""Rule 30, the readiness checks' part: what a reader brings in from outside SDS is checked before
it's used, and what isn't one of its answers is couldn't check, never passed."""

import pytest

from sds.checks.result import Answer
from sds.members_and_directives.readiness import ReadyFor
from sds.members_and_directives.readiness_checks import readiness_of
from tests.members_and_directives.readiness.conftest import (
    DATABASE,
    DEPLOYS,
    NO_DEPLOY,
    couldnt,
    footprint,
)


@pytest.mark.parametrize("said", [True, "passed", None, 1])
def test_rule_30_a_landlords_list_answer_that_isnt_one_is_couldnt_check(
    readers, landlords_list, said
):
    landlords_list.answers[DATABASE] = said
    readiness = readiness_of(footprint(NO_DEPLOY), frozenset(), readers)
    [backups] = [each for each in readiness.features if each.feature is ReadyFor.BACKUPS]
    assert backups.answer is Answer.COULDNT_CHECK
    assert ReadyFor.BACKUPS not in readiness.on


def test_rule_30_a_github_read_that_couldnt_check_is_never_passed(readers, repository):
    repository.branch = couldnt("the default branch's name", status=401)
    readiness = readiness_of(footprint(NO_DEPLOY + DEPLOYS), frozenset(), readers)
    for which in (ReadyFor.UPDATE, ReadyFor.DEPLOY):
        [found] = [each for each in readiness.features if each.feature is which]
        assert found.answer is Answer.COULDNT_CHECK
        assert [each.status for each in found.unread] == [401]
    assert ("protection", "main") not in repository.asked
