"""Every rule and house rule has a test, or an entry that says what brings one."""

import pytest

from sds.checks.result import Answer
from sds.checks.run_check import run_check
from sds.checks.tested_rules_check import LIST, check_rule_tests

RULES = [f"rule_{number}" for number in range(1, 38)]
HOUSE_RULES = [f"house_rule_{number}" for number in range(1, 8)]
EVERY = [*RULES, *HOUSE_RULES]


def entry(number, table="rule", brought_by="the next piece"):
    return f'[[{table}]]\nnumber = {number}\nbrought_by = "{brought_by}"\n'


@pytest.fixture
def tree(tmp_path):
    """A tree where each rule has one test."""
    for rule in EVERY:
        write(tmp_path, rule, f"def test_{rule}_holds():\n    pass\n")
    write_list(tmp_path, "")
    return tmp_path


def write(root, rule, text, folder="tests/verify/deeper"):
    (root / folder).mkdir(parents=True, exist_ok=True)
    (root / folder / f"test_{rule}.py").write_text(text)


def take_out(root, *rules):
    for rule in rules:
        (root / "tests/verify/deeper" / f"test_{rule}.py").unlink()


def write_list(root, text):
    (root / LIST).parent.mkdir(parents=True, exist_ok=True)
    (root / LIST).write_text(text)


def answer(root):
    return run_check("rule tests", lambda: check_rule_tests(root))


def test_a_test_for_every_rule_is_passed(tree):
    result = answer(tree)
    assert result.answer is Answer.PASSED
    assert result.examined == "44 rules"
    assert result.notes == ("rules on the no test yet list: 0",)


@pytest.mark.parametrize("rule", [rule for rule in EVERY if rule != "rule_8"])
def test_a_rule_with_neither_is_failed_and_named(tree, rule):
    take_out(tree, rule)
    result = answer(tree)
    assert result.answer is Answer.FAILED
    assert result.reason == f"{rule.replace('_', ' ')} has no test, and isn't on {LIST}"


@pytest.mark.parametrize(("rule", "table"), [("rule_3", "rule"), ("house_rule_3", "house_rule")])
def test_a_listed_rule_is_passed_and_says_what_brings_its_test(tree, rule, table):
    take_out(tree, rule)
    write_list(tree, entry(3, table))
    result = answer(tree)
    assert result.answer is Answer.PASSED
    assert result.notes[1:] == (f"  {rule.replace('_', ' ')}: brought by the next piece",)


def test_an_entry_covers_only_its_own_kind_of_rule(tree):
    take_out(tree, "rule_3")
    write_list(tree, entry(3, "house_rule"))
    assert answer(tree).answer is Answer.FAILED


def test_a_listed_rule_that_has_a_test_is_passed(tree):
    write_list(tree, entry(15))
    assert answer(tree).answer is Answer.PASSED


def test_rule_8_is_held_by_the_house_rules_tests_while_each_has_one(tree):
    take_out(tree, "rule_8")
    assert answer(tree).answer is Answer.PASSED
    take_out(tree, "house_rule_6")
    assert "; rule 8 has no test" in f"; {answer(tree).reason}"


@pytest.mark.parametrize(
    ("text", "folder"),
    [
        ("def test_rule_1_holds():\n    pass\n", "tests/verify"),
        ("def test_rule_3():\n    pass\n", "tests/verify"),
        ("def helper():\n    pass\n", "tests/verify"),
        ("# def test_rule_3_holds():\n", "tests/verify"),
        ("def test_rule_3_holds():\n    pass\n", "tests/nowhere"),
    ],
    ids=["another rule's", "says nothing", "not a test", "a comment", "outside the areas"],
)
def test_what_isnt_named_as_the_rules_test_doesnt_count(tree, text, folder):
    take_out(tree, "rule_3")
    write(tree, "rule_3", text, folder)
    assert answer(tree).answer is Answer.FAILED


@pytest.mark.parametrize(
    "text",
    [
        "[[rule]\n",
        "rule = 1\n",
        "rule = [1]\n",
        "[[other]]\nnumber = 3\n",
        "[[rule]]\nnumber = 3\n",
        entry(3) + 'issue = "x"\n',
        entry(38),
        entry(0),
        entry("true"),
        entry(8, "house_rule"),
        entry(3, brought_by=" "),
        entry(3) + entry(3),
    ],
)
def test_a_list_that_cant_be_read_as_written_is_couldnt_check(tree, text):
    write_list(tree, text)
    result = answer(tree)
    assert result.answer is Answer.COULDNT_CHECK
    assert str(LIST) in result.reason


def test_a_missing_list_is_couldnt_check(tree):
    (tree / LIST).unlink()
    assert answer(tree).answer is Answer.COULDNT_CHECK


def test_a_rules_test_file_that_isnt_python_is_couldnt_check(tree):
    write(tree, "rule_3", "def test_rule_3_holds(:\n")
    result = answer(tree)
    assert result.answer is Answer.COULDNT_CHECK
    assert "test_rule_3.py can't be read as Python" in result.reason


def test_no_test_file_is_couldnt_check(tree):
    take_out(tree, *EVERY)
    assert answer(tree).answer is Answer.COULDNT_CHECK
