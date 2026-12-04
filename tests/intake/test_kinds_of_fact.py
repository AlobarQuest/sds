"""A kind of fact: what code declares, and its rule's three outcomes."""

import pytest

from sds.intake.conformance import CHANGE, CHANGES, FACT
from sds.intake.kinds_of_fact import CantTellError, KindOfFact, kind_of_change
from sds.members_and_directives.directives import KindOfChange

VALUES = (("from", "1.9"), ("to", "2.0"))


@pytest.mark.parametrize(
    ("name", "values", "rule", "message"),
    [
        (" ", ("from",), lambda values: None, "needs a name"),
        ("a kind", ["from"], lambda values: None, "a tuple of their names"),
        ("a kind", ("from", ""), lambda values: None, "needs a name"),
        ("a kind", ("from", "from"), lambda values: None, "each of its values once"),
        ("a kind", ("from",), "a rule", "has a rule"),
    ],
    ids=["a blank name", "a list", "a blank value", "a value twice", "no rule"],
)
def test_a_kind_of_fact_is_declared_whole(name, values, rule, message):
    with pytest.raises(ValueError, match=message):
        KindOfFact(name, values, rule)


def test_the_rule_gives_a_declared_kind_of_change_or_none():
    assert kind_of_change(FACT, VALUES, CHANGES) is CHANGE
    assert kind_of_change(FACT, (("from", "1.9"), ("to", "1.9")), CHANGES) is None


def test_the_rule_reads_the_values_by_name_and_cant_change_them():
    seen = []

    def rule(values):
        seen.append(dict(values))
        values["to"] = "3.0"

    with pytest.raises(CantTellError, match="TypeError"):
        kind_of_change(KindOfFact("a kind", ("from", "to"), rule), VALUES, CHANGES)
    assert seen == [dict(VALUES)]


@pytest.mark.parametrize(
    ("gives", "message"),
    [
        (KindOfChange("an undeclared change"), "isn't declared"),
        ("made-up change", "gave a str"),
        (False, "gave a bool"),
        (0, "gave a int"),
    ],
    ids=["an undeclared kind", "its name", "false", "zero"],
)
def test_a_rule_that_gives_anything_else_cant_tell(gives, message):
    kind = KindOfFact("a kind", ("from", "to"), lambda values: gives)
    with pytest.raises(CantTellError, match=message) as cant:
        kind_of_change(kind, VALUES, CHANGES)
    assert "an undeclared change" not in str(cant.value)


def test_a_rule_that_raises_cant_tell_and_names_only_the_errors_type():
    def rule(values):
        raise ValueError(values["to"])

    with pytest.raises(CantTellError, match="its rule raised ValueError") as cant:
        kind_of_change(KindOfFact("a kind", ("from", "to"), rule), VALUES, CHANGES)
    assert "2.0" not in str(cant.value)
