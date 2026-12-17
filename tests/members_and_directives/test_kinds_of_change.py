"""SDS's real kinds of change (D-122): six, each declared once, in one list; and the kinds each
house rule covers: house rules 1 and 2 the rotation, house rule 4 the restart, house rule 5 the
backup, house rule 7 the security patch."""

from pathlib import Path

from sds.members_and_directives import kinds_of_change
from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import KindOfChange
from sds.members_and_directives.house_rules import HOUSE_RULES
from sds.members_and_directives.kinds_of_change import (
    BACKUP,
    HOUSE_RULE_KINDS,
    KINDS_OF_CHANGE,
    RESTART,
    ROTATION,
    SECURITY_PATCH,
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)

NAMES = (
    "a dependency update within its major version",
    "a dependency update to a new major version",
    "a security patch",
    "a rotation of a secret SDS makes for itself",
    "a restart of a member's app that's down",
    "a backup of a member's databases",
)
SOURCE = Path(kinds_of_change.__file__).parents[1]


ALL = [WITHIN_ITS_MAJOR_VERSION, TO_A_NEW_MAJOR_VERSION, SECURITY_PATCH, ROTATION, RESTART, BACKUP]


def test_the_six_kinds_have_their_names():
    kinds = tuple(ALL)
    assert tuple(kind.name for kind in kinds) == NAMES
    assert all(type(kind) is KindOfChange for kind in kinds)


def test_one_declared_list_holds_the_six_and_nothing_else():
    assert type(KINDS_OF_CHANGE) is Declared
    assert list(KINDS_OF_CHANGE) == ALL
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


def test_house_rules_1_and_2_cover_the_rotation_4_the_restart_5_the_backup_and_7_the_patch():
    assert set(HOUSE_RULE_KINDS) == {rule.number for rule in HOUSE_RULES}
    covering = {number: kinds for number, kinds in HOUSE_RULE_KINDS.items() if kinds}
    assert covering == {
        1: frozenset({ROTATION}),
        2: frozenset({ROTATION}),
        4: frozenset({RESTART}),
        5: frozenset({BACKUP}),
        7: frozenset({SECURITY_PATCH}),
    }
