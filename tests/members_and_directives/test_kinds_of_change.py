"""SDS's real kinds of change (D-122): two, each declared once, in one list."""

from pathlib import Path

from sds.members_and_directives import kinds_of_change
from sds.members_and_directives.declared import Declared
from sds.members_and_directives.directives import KindOfChange
from sds.members_and_directives.kinds_of_change import (
    KINDS_OF_CHANGE,
    TO_A_NEW_MAJOR_VERSION,
    WITHIN_ITS_MAJOR_VERSION,
)

NAMES = (
    "a dependency update within its major version",
    "a dependency update to a new major version",
)
SOURCE = Path(kinds_of_change.__file__).parents[1]


def test_the_two_kinds_have_the_models_names():
    assert (WITHIN_ITS_MAJOR_VERSION.name, TO_A_NEW_MAJOR_VERSION.name) == NAMES
    assert type(WITHIN_ITS_MAJOR_VERSION) is KindOfChange
    assert type(TO_A_NEW_MAJOR_VERSION) is KindOfChange


def test_one_declared_list_holds_both_and_nothing_else():
    assert type(KINDS_OF_CHANGE) is Declared
    assert list(KINDS_OF_CHANGE) == [WITHIN_ITS_MAJOR_VERSION, TO_A_NEW_MAJOR_VERSION]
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
