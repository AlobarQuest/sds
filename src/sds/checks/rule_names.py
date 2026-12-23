"""The model's rules and the house rules, and the names of the tests that prove each.

A rule's test is `tests/<area>/<any sub-directories>/test_rule_<n>.py::test_rule_<n>_<what it
proves>`, where the area is the first directory under `tests/`, and there may be no
sub-directories. A house rule's is the same, with `test_house_rule_<n>` in both places.
"""

import re
from dataclasses import dataclass

from sds.checks.areas import AREAS
from sds.members_and_directives.house_rules import HOUSE_RULES

# A copy of a fact whose home is in sds-hq: the model's rules.
RULES = range(1, 38)
# The orchestrator's contract names a rule's test this way: the number in the file and the name.
# Each directory is a name of word characters, so a path can't be absolute, empty, or step up.
_TEST = re.compile(
    r"tests/(?P<area>\w+)/(?:\w+/)*test_(?P<file>(?:house_)?rule_[1-9]\d*)\.py"
    r"::test_(?P<name>(?:house_)?rule_[1-9]\d*)_\w+(?:\[[^\n]+\])?",
    re.ASCII,
)


@dataclass(frozen=True)
class Rule:
    number: int
    house: bool = False

    def __str__(self) -> str:
        return f"house rule {self.number}" if self.house else f"rule {self.number}"


EVERY_RULE = (
    *(Rule(number) for number in RULES),
    *(Rule(rule.number, house=True) for rule in HOUSE_RULES),
)


def rule_of(test: str) -> Rule | None:
    """The rule that the test with this pytest id proves, or None if it isn't a rule's test."""
    match = _TEST.fullmatch(test)
    if match is None or match["file"] != match["name"]:
        return None
    if match["area"] not in {area.directory for area in AREAS}:
        return None
    kind, _, number = match["file"].rpartition("_")
    rule = Rule(int(number), house=kind == "house_rule")
    return rule if rule in EVERY_RULE else None
