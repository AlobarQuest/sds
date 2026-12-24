"""What npm's lock file installs, from one read of it: every dependency's name and version, nested
copies and aliases included, and what can't be checked, by name."""

import pytest

from sds.modules.github.answers import Read
from sds.modules.github.installed import Installed, LockedDependency


@pytest.fixture
def installed(reader, github, made):
    """What the reader gives for a lock file that holds `entries`, for the direct `names`."""

    def read(entries, names=()):
        made.on_lock(github, made.COMMIT, made.contents(made.lock(entries)))
        return reader.installed(made.COMMIT, names)

    return read


def test_every_name_and_version_is_read_once_nested_copies_included(installed, github):
    answer = installed(
        {
            "node_modules/left-pad": {"version": "1.3.0"},
            "node_modules/other": {"version": "2.0.0"},
            "node_modules/other/node_modules/left-pad": {"version": "0.9.0"},
            "node_modules/@a/b/node_modules/left-pad": {"version": "0.9.0"},
            "node_modules/@a/b": {"version": "1.0.0"},
        },
        ["left-pad"],
    )
    assert answer.value == Installed(
        direct={"left-pad": "1.3.0"},
        locked=frozenset(
            {
                LockedDependency("left-pad", "1.3.0"),
                LockedDependency("left-pad", "0.9.0"),
                LockedDependency("other", "2.0.0"),
                LockedDependency("@a/b", "1.0.0"),
            }
        ),
    )
    assert len(github.sent) == 1


def test_an_alias_is_read_by_the_name_it_installs(installed):
    answer = installed(
        {
            "node_modules/compat": {"name": "lodash", "version": "4.17.21"},
            "node_modules/other/node_modules/old": {"name": "lodash", "version": "3.0.0"},
        },
        ["compat"],
    )
    assert answer.value == Installed(
        direct={},
        locked=frozenset(
            {LockedDependency("lodash", "4.17.21"), LockedDependency("lodash", "3.0.0")}
        ),
        aliased=frozenset({"compat"}),
    )


def test_a_linked_dependency_is_named_and_the_rest_are_read(installed):
    answer = installed(
        {
            "node_modules/left-pad": {"version": "1.3.0"},
            "node_modules/shared": {"resolved": "parts/shared", "link": True},
            "parts/shared": {"version": "0.0.1"},
            "parts/shared/node_modules/is-odd": {"version": "3.0.1"},
        },
        ["left-pad", "shared"],
    )
    assert answer.value == Installed(
        direct={"left-pad": "1.3.0"},
        locked=frozenset(
            {LockedDependency("left-pad", "1.3.0"), LockedDependency("is-odd", "3.0.1")}
        ),
        linked=frozenset({"shared"}),
    )


@pytest.mark.parametrize("entry", ["1.0.0", {}, {"version": ""}, {"version": 3}, {"link": "yes"}])
def test_an_entry_with_no_version_text_is_named_as_unread_and_the_rest_are_read(installed, entry):
    entries = {"node_modules/a": entry, "node_modules/b": {"version": "1.0.0"}}
    answer = installed(entries, ["a", "b"])
    assert answer.value == Installed(
        direct={"b": "1.0.0"},
        locked=frozenset({LockedDependency("b", "1.0.0")}),
        unread=frozenset({"a"}),
    )


def test_an_alias_with_no_version_text_is_named_as_unread_by_both_its_names(installed):
    answer = installed({"node_modules/compat": {"name": "lodash"}}, ["compat"])
    assert answer.value == Installed(
        direct={}, locked=frozenset(), unread=frozenset({"compat", "lodash"})
    )


def test_an_entry_whose_name_isnt_npms_is_counted_and_never_named(installed):
    entries = {
        "node_modules/made up!": {"version": "1.0.0"},
        "node_modules/a": {"name": "../made-up", "version": "1.0.0"},
    }
    answer = installed(entries)
    assert answer.value == Installed(direct={}, locked=frozenset(), unnamed=2)


def test_a_direct_dependency_with_no_entry_is_couldnt_check(installed):
    answer = installed({"node_modules/other/node_modules/left-pad": {"version": "1"}}, ["left-pad"])
    assert answer.answer is Read.COULDNT_CHECK
    assert "left-pad" not in answer.reason


def test_no_lock_file_is_not_there(reader, github, made):
    made.on_commit(github, made.COMMIT)
    assert reader.installed(made.COMMIT, []).answer is Read.NOT_THERE
