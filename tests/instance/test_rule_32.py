"""Rule 32: a setting can only narrow what the code allows. One that can't be read refuses."""

from typing import Any

import pytest

from sds.instance.declarations import Declarations
from sds.instance.kinds import (
    Choices,
    DeclarationRefusedError,
    SecretName,
    Switch,
    WholeNumber,
    WholeNumberOrNone,
)

NUMBERS = (WholeNumber, WholeNumberOrNone)


def number(kind: Any = WholeNumber, **changes: Any):
    said = {"lowest": 2, "highest": 5, "zero_allowed": False} | changes
    return kind(name="limit", meaning="How many.", **said)


def choices(**changes: Any):
    said = {"allowed": frozenset({"a", "b"}), "none_allowed": False} | changes
    return Choices(name="letters", meaning="Which letters.", **said)


@pytest.mark.parametrize("kind", NUMBERS)
@pytest.mark.parametrize("value", [2, 3, 5])
def test_rule_32_a_number_inside_its_limits_is_accepted(read, kind, value):
    setting = number(kind)
    assert read(f"limit = {value}", setting).value_of(setting) == value


@pytest.mark.parametrize("kind", NUMBERS)
@pytest.mark.parametrize("value", [-3, -1, 0, 1, 6, 10**18])
def test_rule_32_a_number_outside_its_limits_refuses(refused, kind, value):
    (problem,) = refused(f"limit = {value}", number(kind))
    assert problem.startswith("limit: it's outside what the code allows: from 2 to 5")


@pytest.mark.parametrize("kind", NUMBERS)
def test_rule_32_zero_is_accepted_only_where_the_declaration_says_so(read, refused, kind):
    allows = number(kind, zero_allowed=True)
    assert read("limit = 0", allows).value_of(allows) == 0
    assert refused("limit = 0", number(kind))
    assert refused("limit = 1", allows)


@pytest.mark.parametrize("kind", NUMBERS)
@pytest.mark.parametrize(("lowest", "highest"), [(0, 5), (-5, 0), (-1, 1), (0, 0)])
def test_rule_32_limits_that_hold_zero_have_to_say_so(read, kind, lowest, highest):
    with pytest.raises(DeclarationRefusedError, match="limit"):
        number(kind, lowest=lowest, highest=highest)
    allows = number(kind, lowest=lowest, highest=highest, zero_allowed=True)
    assert read("limit = 0", allows).value_of(allows) == 0


def test_rule_32_none_is_accepted_only_where_the_declaration_says_so(read, refused):
    allows = number(WholeNumberOrNone)
    assert read('limit = "none"', allows).value_of(allows) is None
    assert refused('limit = "none"', number(WholeNumber))


@pytest.mark.parametrize(("value", "given"), [('["a"]', {"a"}), ('["b", "a"]', {"a", "b"})])
def test_rule_32_allowed_choices_are_accepted(read, value, given):
    setting = choices()
    assert read(f"letters = {value}", setting).value_of(setting) == given


@pytest.mark.parametrize("value", ['["c"]', '["a", "c"]', '["A"]', '["a "]', '[""]'])
def test_rule_32_a_choice_that_is_not_allowed_refuses(refused, value):
    (problem,) = refused(f"letters = {value}", choices())
    assert problem.startswith("letters: it's outside what the code allows")


def test_rule_32_no_choices_is_accepted_only_where_the_declaration_says_so(read, refused):
    allows = choices(none_allowed=True)
    assert read("letters = []", allows).value_of(allows) == frozenset()
    assert refused("letters = []", choices())


def test_rule_32_a_switch_leaves_what_the_code_allows_or_turns_it_off(read):
    setting = Switch(name="restarts", meaning="Whether it restarts.")
    assert read("restarts = true", setting).value_of(setting) is True
    assert read("restarts = false", setting).value_of(setting) is False


@pytest.mark.parametrize("kind", NUMBERS)
@pytest.mark.parametrize(
    "missing_limit",
    [
        {"lowest": None},
        {"highest": None},
        {"lowest": float("-inf")},
        {"highest": float("inf")},
        {"highest": float("nan")},
        {"highest": True},
        {"lowest": 6},
        {"zero_allowed": None},
        {"zero_allowed": 1},
    ],
)
def test_rule_32_a_number_that_does_not_say_its_limits_is_refused(kind, missing_limit):
    with pytest.raises(DeclarationRefusedError, match="limit"):
        number(kind, **missing_limit)


@pytest.mark.parametrize("kind", NUMBERS)
@pytest.mark.parametrize("left_out", ["lowest", "highest", "zero_allowed"])
def test_rule_32_no_limit_is_assumed_for_a_number(kind, left_out):
    said = {"lowest": 2, "highest": 5, "zero_allowed": False}
    del said[left_out]
    with pytest.raises(TypeError, match=left_out):
        kind(name="limit", meaning="How many.", **said)


@pytest.mark.parametrize(
    "missing_limit",
    [
        {"allowed": None},
        {"allowed": frozenset()},
        {"allowed": {"a"}},
        {"allowed": ["a"]},
        {"allowed": "ab"},
        {"allowed": frozenset({1})},
        {"allowed": frozenset({" "})},
        {"none_allowed": None},
    ],
)
def test_rule_32_choices_that_do_not_say_what_is_allowed_are_refused(missing_limit):
    with pytest.raises(DeclarationRefusedError, match="letters"):
        choices(**missing_limit)


@pytest.mark.parametrize("left_out", ["allowed", "none_allowed"])
def test_rule_32_no_limit_is_assumed_for_choices(left_out):
    said = {"allowed": frozenset({"a"}), "none_allowed": False}
    del said[left_out]
    with pytest.raises(TypeError, match=left_out):
        Choices(name="letters", meaning="Which letters.", **said)


@pytest.mark.parametrize("allowed", [None, frozenset(), {"first"}, "first", frozenset({1})])
def test_rule_32_a_secret_name_that_does_not_say_which_names_is_refused(allowed):
    with pytest.raises(DeclarationRefusedError, match="login"):
        SecretName(name="login", meaning="Which secret.", allowed=allowed)


class Anything(WholeNumber):
    """A kind that accepts every number."""

    def allows(self, value):
        return True


@pytest.mark.parametrize(
    "declared",
    [
        "limit",
        None,
        5,
        WholeNumber,
        Anything(name="limit", meaning="How many.", lowest=2, highest=5, zero_allowed=False),
    ],
)
def test_rule_32_a_kind_that_does_not_say_how_it_narrows_is_refused(declared):
    with pytest.raises(DeclarationRefusedError):
        Declarations([declared])


@pytest.mark.parametrize("text", ["", "limit = \n", "limit = true\n", "limit = [2]\n"])
def test_rule_32_a_setting_that_cannot_be_read_refuses(refused, text):
    (problem,) = refused(text, number())
    assert problem.startswith("limit: ")
