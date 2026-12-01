"""Reading the list of recorded failures, and refusing each entry it can't hold."""

import ast
from pathlib import Path

import pytest

from sds.checks.recorded_failures import LIST, is_a_rule_test, read_recorded_failures
from sds.checks.run_check import CouldntCheckError

TEST = "tests/verify/test_rule_5.py::test_rule_5_work_goes_one_way"
TESTS = Path(__file__).resolve().parents[1]


@pytest.fixture
def read(tmp_path):
    def run(text):
        (tmp_path / LIST).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / LIST).write_text(text)
        return read_recorded_failures(tmp_path)

    return run


def entry(test=TEST, **fixes):
    lines = [f'test = "{test}"'] + [f"{key} = {value!r}" for key, value in fixes.items()]
    return "[[failure]]\n" + "\n".join(lines).replace("'", '"') + "\n"


@pytest.mark.parametrize("text", ["", "# No test is recorded as failing.\n"])
def test_an_empty_list_is_valid(read, text):
    assert read(text) == {}


def test_an_entry_names_what_fixes_its_test(read):
    text = entry(finding="ORCH-070") + entry(f"{TEST}_too", step=4, area="Verify")
    assert read(text) == {TEST: "finding ORCH-070", f"{TEST}_too": "step 4, at Verify"}


def test_a_parametrized_case_is_one_test(read):
    assert read(entry(f"{TEST}[intake-a b]", finding="ORCH-070")) == {
        f"{TEST}[intake-a b]": "finding ORCH-070"
    }


def test_a_missing_list_is_couldnt_check(tmp_path):
    with pytest.raises(CouldntCheckError, match="recorded_failures.toml can't be read"):
        read_recorded_failures(tmp_path)


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("[[failure]\n", "isn't a list of recorded failures"),
        ('other = "a"\n', "it holds \\['other'\\]"),
        ("failure = 1\n", "failure is a list of entries"),
        ("failure = [1]\n", "entry 1 isn't a table"),
        ('[[failure]]\nfinding = "ORCH-070"\n', "entry 1 has no test"),
        (entry(), f"{TEST} names nothing that fixes it"),
        (entry(finding=""), f"{TEST} has an empty finding"),
        (entry(test=""), "entry 1 has an empty test"),
        (entry(test=" "), "entry 1 has an empty test"),
        (entry(finding="ORCH-070", reason="a"), f"{TEST} has an unknown key: reason"),
        (entry(finding="ORCH-070", step=4, area="Verify"), f"{TEST} names a finding and a step"),
        (entry(step=4), f"{TEST} names a step without its area"),
        (entry(area="Verify"), f"{TEST} names an area without its step"),
        (entry(finding="orch-070"), f"{TEST} names orch-070, which isn't a finding's id"),
        (entry(finding="ORCH-070\nX"), "isn't a finding's id"),
        (entry(finding=70), f"{TEST} has a finding that isn't text"),
        (entry(step=7, area="Verify"), f"{TEST} names step 7; Phase 2's steps are 1 to 6"),
        (entry(step="4", area="Verify"), f"{TEST} names step 4; Phase 2's steps are 1 to 6"),
        (entry(step=4, area="verify"), f"{TEST} names verify, which isn't an area"),
        (entry(finding="ORCH-070") * 2, f"{TEST} is listed twice"),
    ],
)
def test_a_list_it_cant_hold_is_couldnt_check_and_named(read, text, reason):
    with pytest.raises(CouldntCheckError, match=reason):
        read(text)


@pytest.mark.parametrize(
    "test",
    [
        "tests/verify/deeper/test_rule_5.py::test_rule_5_a",
        "tests/modules/github/writes/test_rule_27.py::test_rule_27_a[case]",
    ],
)
def test_a_rule_test_at_any_depth_under_its_area_is_listed(read, test):
    assert read(entry(test, finding="ORCH-070")) == {test: "finding ORCH-070"}


@pytest.mark.parametrize(
    "test",
    [
        "tests/verify/test_rule_5.py",
        "tests/verify/",
        "tests/verify/test_rule_5.py::test_rule_5_*",
        "tests/verify/test_rule_5.py::test_rule_5_",
        "tests/verify/test_rule_5.py::test_rule_5_a::b",
        "tests/verify/test_part.py::test_part",
        "tests/verify/test_rule_5.py::test_part",
        "tests/verify/test_rule_5.py::test_rule_6_a",
        "tests/verify/test_rule_38.py::test_rule_38_a",
        "tests/verify/test_rule_0.py::test_rule_0_a",
        "tests/verify/test_rule_05.py::test_rule_05_a",
        "tests/verify/test_rule_\u0665.py::test_rule_\u0665_a",
        "tests/nowhere/test_rule_5.py::test_rule_5_a",
        "tests/nowhere/verify/test_rule_5.py::test_rule_5_a",
        "tests/deeper/verify/test_rule_5.py::test_rule_5_a",
        "tests/verify/deeper/test_rule_5.py::test_rule_6_a",
        "tests/verify/deeper/still/test_rule_38.py::test_rule_38_a",
        "tests/verify/../verify/test_rule_5.py::test_rule_5_a",
        "tests/../tests/verify/test_rule_5.py::test_rule_5_a",
        "tests/verify/./test_rule_5.py::test_rule_5_a",
        "/tests/verify/test_rule_5.py::test_rule_5_a",
        "/root/tests/verify/test_rule_5.py::test_rule_5_a",
        "tests//verify/test_rule_5.py::test_rule_5_a",
        "tests/verify//test_rule_5.py::test_rule_5_a",
        "tests/verify/deeper//test_rule_5.py::test_rule_5_a",
        "tests/verify/a-b/test_rule_5.py::test_rule_5_a",
        "src/sds/verify/test_rule_5.py::test_rule_5_a",
        "tests/verify/test_rule_5.py::Test::test_rule_5_a",
        " tests/verify/test_rule_5.py::test_rule_5_a",
    ],
)
def test_an_entry_for_anything_but_one_rule_test_is_refused_by_name(read, test):
    with pytest.raises(CouldntCheckError, match="isn't one rule's test"):
        read(entry(test, finding="ORCH-070"))


def misnamed(tests):
    """Each rule test under `tests`, at any depth, named off the shape the list can name.

    The shape is the reader's own, given each test's full name, so the walk and the list judge the
    same string. A tree with no rule test file is found too, so the walk can't pass by finding
    nothing.
    """
    paths = sorted(tests.rglob("test_rule_*.py"))
    if not paths:
        return [f"{tests} holds no rule test file"]
    found = []
    for path in paths:
        named = path.relative_to(tests.parent).as_posix()
        body = ast.parse(path.read_text()).body
        functions = (ast.FunctionDef, ast.AsyncFunctionDef)
        names = [node.name for node in body if isinstance(node, functions)]
        classes = [node.name for node in body if isinstance(node, ast.ClassDef)]
        found += [f"{named}::{name} is a class of tests" for name in classes if name[:4] == "Test"]
        in_it = [name for name in names if name.startswith("test")]
        if not in_it:
            found.append(f"{named} holds no test")
        for name in in_it:
            if not is_a_rule_test(f"{named}::{name}"):
                found.append(f"{named}::{name}")
    return found


def test_every_rule_test_is_named_as_the_list_names_one():
    assert misnamed(TESTS) == []


@pytest.mark.parametrize(
    ("file", "text", "found"),
    [
        ("verify/test_rule_5_part.py", "def test_rule_5_a(): ...", "5_part.py::test_rule_5_a"),
        ("verify/test_rule_05.py", "def test_rule_05_a(): ...", "05.py::test_rule_05_a"),
        ("verify/test_rule_5.py", "def test_rule_6_a(): ...", "5.py::test_rule_6_a"),
        ("verify/test_rule_5.py", "def test_part(): ...", "5.py::test_part"),
        ("verify/test_rule_5.py", "def test_rule_5_(): ...", "5.py::test_rule_5_"),
        ("verify/test_rule_5.py", "async def test_rule_6_a(): ...", "5.py::test_rule_6_a"),
        ("verify/test_rule_5.py", "def test_rule_5_a(): ...\nclass TestRule: ...", "TestRule is a"),
        ("verify/test_rule_5_part.py", "", "5_part.py holds no test"),
        ("verify/deeper/test_rule_5.py", "def test_rule_6_a(): ...", "deeper/test_rule_5.py::"),
        ("verify/a-b/test_rule_5.py", "def test_rule_5_a(): ...", "a-b/test_rule_5.py::"),
        ("nowhere/verify/test_rule_5.py", "def test_rule_5_a(): ...", "nowhere/verify/test_"),
        ("verify/test_rule_38.py", "def test_rule_38_a(): ...", "38.py::test_rule_38_a"),
        ("nowhere/test_rule_5.py", "def test_rule_5_a(): ...", "nowhere/test_rule_5.py::"),
    ],
)
def test_a_rule_test_named_off_the_shape_is_found(tmp_path, file, text, found):
    (tmp_path / "tests" / file).parent.mkdir(parents=True)
    (tmp_path / "tests" / file).write_text(text)
    [named] = misnamed(tmp_path / "tests")
    assert found in named


def test_a_rule_test_named_on_the_shape_at_any_depth_is_not_found(tmp_path):
    (tmp_path / "tests/verify/deeper").mkdir(parents=True)
    (tmp_path / "tests/verify/test_rule_5.py").write_text(
        "class Helper: ...\ndef helper(): ...\ndef test_rule_5_a(): ...\n"
    )
    (tmp_path / "tests/verify/deeper/test_rule_37.py").write_text("def test_rule_37_b(): ...\n")
    assert misnamed(tmp_path / "tests") == []


def test_a_tree_with_no_rule_test_file_is_found(tmp_path):
    (tmp_path / "tests/verify").mkdir(parents=True)
    (tmp_path / "tests/verify/test_part.py").write_text("def test_part(): ...\n")
    assert misnamed(tmp_path / "tests") == [f"{tmp_path / 'tests'} holds no rule test file"]
