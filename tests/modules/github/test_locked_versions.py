"""The locked versions read: the version npm's lock file locks for each of many direct dependencies,
from one read of the lock file."""

import pytest

from sds.modules.github.answers import Read
from sds.modules.github.reader import LOCK_FILE


def entry(version):
    return {"version": version, "resolved": "https://registry.example/x.tgz"}


def test_each_name_gives_its_version_from_one_read(reader, github, made):
    locked = {"node_modules/left-pad": entry("1.3.0"), "node_modules/@types/node": entry("20.1.0")}
    made.on_lock(github, made.COMMIT, made.contents(made.lock(locked)))
    answer = reader.locked_versions(made.COMMIT, ["left-pad", "@types/node"])
    assert answer.answer is Read.THE_ANSWER
    assert answer.value == {"left-pad": "1.3.0", "@types/node": "20.1.0"}
    [sent] = github.sent
    assert (sent.path, sent.query) == (f"{made.REPO}/contents/{LOCK_FILE}", {"ref": made.COMMIT})


def test_no_names_give_no_versions(reader, github, made):
    made.on_lock(github, made.COMMIT, made.contents(made.lock({})))
    assert reader.locked_versions(made.COMMIT, []).value == {}


def test_a_name_with_no_direct_entry_is_couldnt_check(reader, github, made):
    nested = {"node_modules/other/node_modules/left-pad": entry("0.9.0")}
    made.on_lock(github, made.COMMIT, made.contents(made.lock(nested)))
    answer = reader.locked_versions(made.COMMIT, ["left-pad"])
    assert answer.answer is Read.COULDNT_CHECK
    assert "left-pad" not in answer.reason


@pytest.mark.parametrize("version", ["", None, 3])
def test_an_entry_with_no_version_text_is_couldnt_check(reader, github, made, version):
    made.on_lock(github, made.COMMIT, made.contents(made.lock({"node_modules/a": entry(version)})))
    assert reader.locked_versions(made.COMMIT, ["a"]).answer is Read.COULDNT_CHECK


@pytest.mark.parametrize("names", ["left-pad", ["left pad"], [None], 7])
def test_names_of_another_shape_are_refused_before_anything_is_sent(reader, github, made, names):
    with pytest.raises(ValueError):
        reader.locked_versions(made.COMMIT, names)
    assert github.sent == []


def test_an_alias_installed_under_another_name_is_couldnt_check(reader, github, made):
    """npm writes an alias's real name in its entry: `"compat": "npm:lodash@4"` installs lodash at
    `node_modules/compat`, so its version isn't compat's."""
    lock = made.lock({"node_modules/compat": {"name": "lodash", "version": "4.17.21"}})
    made.on_lock(github, made.COMMIT, made.contents(lock))
    answer = reader.locked_versions(made.COMMIT, ["compat"])
    assert answer.answer is Read.COULDNT_CHECK
    assert "lodash" not in answer.reason


def test_an_entry_naming_its_own_install_name_is_read(reader, github, made):
    lock = made.lock({"node_modules/left-pad": {"name": "left-pad", "version": "1.3.0"}})
    made.on_lock(github, made.COMMIT, made.contents(lock))
    assert reader.locked_versions(made.COMMIT, ["left-pad"]).value == {"left-pad": "1.3.0"}
