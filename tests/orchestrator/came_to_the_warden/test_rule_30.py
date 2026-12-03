"""Rule 30, for work that came to the Warden: a case is one of three, checked before it's kept,
and anything else is refused by name, repeating nothing it held."""

import pytest

from sds.orchestrator.entries import CaseForTheWarden, case_named
from tests.orchestrator.came_to_the_warden.conftest import came_to_the_warden

REFUSAL = "a case for the Warden is too big, too vague, or not offered"
NOT_A_CASE = ["a made-up case", "Too big", "too big ", "TOO_BIG", "", None, 1, ["too big"]]


def test_rule_30_there_are_three_cases():
    assert [case.value for case in CaseForTheWarden] == ["too big", "too vague", "not offered"]


@pytest.mark.parametrize("case", CaseForTheWarden)
def test_rule_30_each_case_is_read_from_its_own_words(case):
    assert case_named(case.value) is case


@pytest.mark.parametrize("said", NOT_A_CASE, ids=repr)
def test_rule_30_anything_else_is_refused_by_name_and_not_repeated(said):
    with pytest.raises(ValueError) as refused:
        case_named(said)
    assert str(refused.value) == REFUSAL


@pytest.mark.parametrize("case", [*NOT_A_CASE, "too big"], ids=repr)
def test_rule_30_the_entry_holds_only_one_of_the_three(flow, case):
    with pytest.raises(ValueError) as refused:
        came_to_the_warden(flow, case)
    assert str(refused.value) == REFUSAL
