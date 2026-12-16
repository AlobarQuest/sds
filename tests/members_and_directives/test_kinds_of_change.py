"""SDS's real kinds of change (D-122): three, each declared once, in one list; and the kinds each
house rule covers, which only house rule 7 has."""

from pathlib import Path

from sds.members_and_directives import kinds_of_change
from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import KindOfChange
from sds.members_and_directives.house_rules import HOUSE_RULES
from sds.members_and_directives.kinds_of_change import (
    HOUSE_RULE_KINDS,
    KINDS_OF_CHANGE,
    SECURITY_PATCH,
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)

NAMES = (
    "a dependency update within its major version",
    "a dependency update to a new major version",
    "a security patch",
)
SOURCE = Path(kinds_of_change.__file__).parents[1]


def test_the_three_kinds_have_their_names():
    kinds = (WITHIN_ITS_MAJOR_VERSION, TO_A_NEW_MAJOR_VERSION, SECURITY_PATCH)
    assert tuple(kind.name for kind in kinds) == NAMES
    assert all(type(kind) is KindOfChange for kind in kinds)


def test_one_declared_list_holds_the_three_and_nothing_else():
    assert type(KINDS_OF_CHANGE) is Declared
    declared = [WITHIN_ITS_MAJOR_VERSION, TO_A_NEW_MAJOR_VERSION, SECURITY_PATCH]
    assert list(KINDS_OF_CHANGE) == declared
    for name in NAMES:
        assert KINDS_OF_CHANGE.named(name).name == name


def test_each_name_is_written_once_in_sdss_code():
    for name in NAMES:
        holding = [
            path.relative_to(SOURCE)
            for path in sorted(SOURCE.rglob("*.py"))
            if name in path.read_text(encoding="utf-8")
        ]
        assert holding == [Path("members_and_directives/kinds_of_change.py")]
        assert Path(kinds_of_change.__file__).read_text(encoding="utf-8").count(name) == 1


def test_house_rule_7_alone_covers_a_kind_and_it_is_the_security_patch():
    assert set(HOUSE_RULE_KINDS) == {rule.number for rule in HOUSE_RULES}
    covering = {number: kinds for number, kinds in HOUSE_RULE_KINDS.items() if kinds}
    assert covering == {7: frozenset({SECURITY_PATCH})}
