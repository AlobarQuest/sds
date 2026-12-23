"""The release list check: the list of approved releases is of its shape, and only ever added to."""

import re
import subprocess
from pathlib import Path

import pytest

from sds.checks.release_list import IMAGES, LARGEST_LIST, RELEASE_LIST, releases_from
from sds.checks.release_list_check import check_release_list
from sds.checks.result import Answer
from sds.checks.run_check import run_check

ROOT = Path(__file__).parents[2]


def entry(number, date="2026-01-31", **changed):
    images = {name: f"sha256:{number}{at}" + "0" * 62 for at, name in enumerate(IMAGES)} | changed
    lines = [f'commit = "{str(number) * 40}"', f"date = {date}", "[release.images]"]
    lines += [f'{name} = "{digest}"' for name, digest in images.items()]
    return "\n".join(["[[release]]", *lines, ""])


@pytest.fixture
def tree(tmp_path):
    """A repository with an empty list on `main`, and what commits a new version of it."""

    def git(*arguments):
        identity = ("-c", "user.name=made-up", "-c", "user.email=made-up@example.test")
        done = subprocess.run(
            ["git", *identity, *arguments], cwd=tmp_path, capture_output=True, check=True
        )
        return done.stdout.decode()

    def commit(text):
        (tmp_path / RELEASE_LIST).parent.mkdir(exist_ok=True)
        (tmp_path / RELEASE_LIST).write_text(text)
        git("add", "--all")
        git("commit", "--quiet", "--message", "made up")

    git("init", "--quiet", "--initial-branch", "main")
    commit("# made up\n")
    commit.git = git
    commit.path = tmp_path / RELEASE_LIST
    return commit


def answer(root):
    return run_check("release list", lambda: check_release_list(root))


def checked(tree):
    return answer(tree.path.parents[1])


def test_this_repositorys_list_passes_and_its_example_is_of_the_lists_shape():
    assert answer(ROOT).answer is Answer.PASSED
    text = (ROOT / RELEASE_LIST).read_text()
    example = text[text.index("# [[release]]") :].split("\n\n")[0]
    assert len(releases_from(re.sub(r"^# ?", "", example, flags=re.M).encode())) == 1


def test_its_images_are_the_ones_the_images_workflow_pushes():
    workflow = (ROOT / ".github" / "workflows" / "images.yml").read_text()
    assert set(re.findall(r"^ +name: (sds-[a-z-]+)$", workflow, re.M)) == set(IMAGES)


def test_a_list_only_added_to_passes_with_or_without_entries(tree):
    assert checked(tree).answer is Answer.PASSED
    tree(entry(1))
    tree("# a new comment\n" + entry(1) + entry(2))
    result = checked(tree)
    assert (result.answer, result.examined) == (
        Answer.PASSED,
        "4 versions of the list of approved releases",
    )


@pytest.mark.parametrize(
    "now",
    [
        entry(3) + entry(2),
        entry(2) + entry(1),
        entry(2),
        "",
        entry(1, date="2026-01-30") + entry(2),
    ],
    ids=["changed", "moved", "taken away", "emptied", "another date"],
)
def test_an_earlier_entry_changed_fails_before_and_after_its_committed(tree, now):
    tree(entry(1) + entry(2))
    tree.path.write_text(now)
    for _ in range(2):
        result = checked(tree)
        assert result.answer is Answer.FAILED
        assert "was changed or taken away" in result.reason
        tree(tree.path.read_text() + "# committed\n")


def test_a_branch_may_mend_its_own_entry_before_its_merged_and_not_after(tree):
    tree.git("switch", "--quiet", "--create", "made-up")
    tree(entry(1))
    tree(entry(2))
    tree.git("switch", "--quiet", "main")
    tree.git("merge", "--quiet", "--no-ff", "--message", "made up", "made-up")
    assert checked(tree).answer is Answer.PASSED
    tree(entry(3))
    assert "entry 1 was changed" in checked(tree).reason


def test_a_branch_is_held_to_origins_main_and_not_to_its_own_commits(tree):
    tree(entry(1))
    tree.git("update-ref", "refs/remotes/origin/main", "main")
    tree.git("switch", "--quiet", "--create", "made-up")
    tree(entry(1) + entry(2))
    tree(entry(1) + entry(3))
    assert checked(tree).answer is Answer.PASSED
    tree(entry(3))
    assert "entry 1 was changed" in checked(tree).reason


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("not toml [", "it isn't TOML"),
        ("x = " + "1" * 5000, "it isn't TOML"),
        ("[releases]\n", "something besides"),
        ("release = 1\n", "isn't a list"),
        ("release = [1]\n", "entry 1: it isn't exactly"),
        (entry(1).replace("date = 2026-01-31\n", ""), "entry 1: it isn't exactly"),
        (entry(1) + entry("X"), "entry 2: commit"),
        (entry(1).replace('"' + "1" * 40, '"' + "1" * 7), "entry 1: commit"),
        (entry(1, date='"2026-01-31"'), "entry 1: date"),
        (entry(1, date="2026-01-31T10:00:00"), "entry 1: date"),
        (entry(2, date="2026-02-01") + entry(1), "entry 2: its date"),
        (entry(1, **{"sds-landlord": "latest"}), "images.sds-landlord"),
        (entry(1, other="sha256:" + "0" * 64), "images isn't exactly"),
        (entry(1).replace("sds-instance", "sds-other"), "images isn't exactly"),
    ],
)
def test_a_malformed_list_fails_and_names_the_entry_and_the_key(tree, text, said):
    tree.path.write_text(text)
    result = checked(tree)
    assert result.answer is Answer.FAILED
    assert said in result.reason


def test_a_list_larger_than_the_landlord_reads_fails(tree):
    room = LARGEST_LIST - len(entry(1)) - 1
    tree.path.write_text(entry(1) + "#" * room + "\n")
    assert checked(tree).answer is Answer.PASSED
    tree.path.write_text(entry(1) + "#" * (room + 1) + "\n")
    assert "larger than" in checked(tree).reason


def test_no_list_a_shallow_history_and_an_unreadable_version_are_couldnt_check(tree, tmp_path):
    shallow = tmp_path / "shallow"
    tree(entry(1))
    tree.git("clone", "--quiet", "--depth", "1", f"file://{tmp_path}", str(shallow))
    assert "shallow" in answer(shallow).reason
    tree("not toml [")
    tree(entry(1))
    result = checked(tree)
    assert result.answer is Answer.COULDNT_CHECK and "can't be read" in result.reason
    tree.path.unlink()
    assert checked(tree).answer is Answer.COULDNT_CHECK
