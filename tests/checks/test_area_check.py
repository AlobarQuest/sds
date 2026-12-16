import os

import pytest

from sds.checks.area_check import check_areas
from sds.checks.areas import AREAS
from sds.checks.result import Answer
from sds.checks.run_check import run_check


@pytest.fixture
def tree(tmp_path):
    source = tmp_path / "src" / "sds"
    for area in AREAS:
        directory = source / area.directory
        directory.mkdir(parents=True)
        statement = f'"""{area.name}.\n\nTakes in: a.\n\nGives out:\nb.\n"""\n'
        (directory / "__init__.py").write_text(statement)
    (source / "__init__.py").write_text('"""The source."""\n')
    return tmp_path


def write(tree, path, text="x = 1\n"):
    (tree / path).parent.mkdir(parents=True, exist_ok=True)
    (tree / path).write_text(text)


def answer(tree):
    return run_check("areas", lambda: check_areas(tree))


def test_a_tree_with_only_areas_is_passed(tree):
    write(tree, "src/sds/verify/deep/part.py")
    write(tree, "tests/verify/test_part.py")
    write(tree, "README.md")
    write(tree, "Makefile")
    write(tree, ".venv/lib/tool.py")
    write(tree, "images/instance/Dockerfile", "FROM x\n")
    write(tree, "deploy/dev/firewall.sh", "iptables\n")
    write(tree, "deploy/dev/verify.py")
    assert answer(tree).answer is Answer.PASSED


@pytest.mark.parametrize(
    "path",
    [
        "tool.py",
        "scripts/tool.sh",
        "scripts/Makefile",
        "docs/example.py",
        "src/sds/loose.py",
        "src/sds/nowhere/part.py",
        "src/other/part.py",
        "src/sds/verify.py",
        "tests/conftest.py",
        "tests/other/test_part.py",
        "web/page.html",
        "no_suffix",
        "src/sds/.venv/part.py",
        "src/sds/__pycache__/part.py",
        "images/Dockerfile",
        "images/instance/build.sh",
        "images/instance/deep/Dockerfile",
        "deploy/firewall.sh",
        "deploy/dev/deep/firewall.sh",
    ],
)
def test_a_file_outside_the_areas_is_failed_and_named(tree, path):
    write(tree, path)
    assert answer(tree).answer is Answer.FAILED
    assert path in answer(tree).reason


def test_a_linked_directory_is_not_a_way_around(tree):
    write(tree, ".venv/hidden/part.py")
    os.symlink(tree / ".venv" / "hidden", tree / "linked")
    assert "linked is outside every area" in answer(tree).reason


def test_code_in_the_sources_own_file_is_failed(tree):
    write(tree, "src/sds/__init__.py", '"""The source."""\nx = 1\n')
    assert answer(tree).answer is Answer.FAILED


@pytest.mark.parametrize(
    "statement",
    [
        "",
        '"""Verify."""\n',
        '"""Verify.\n\nTakes in: a.\n"""\n',
        '"""Verify.\n\nTakes in:\n\nGives out: b.\n"""\n',
        '"""Check.\n\nTakes in: a.\n\nGives out: b.\n"""\n',
    ],
)
def test_an_area_without_its_statement_is_failed(tree, statement):
    write(tree, "src/sds/verify/__init__.py", statement)
    assert answer(tree).answer is Answer.FAILED


def test_a_missing_area_is_failed(tree):
    (tree / "src/sds/verify/__init__.py").unlink()
    assert "Verify has no statement" in answer(tree).reason


def test_a_directory_that_cannot_be_read_is_couldnt_check(tree):
    closed = tree / "closed"
    closed.mkdir()
    closed.chmod(0)
    try:
        assert answer(tree).answer is Answer.COULDNT_CHECK
    finally:
        closed.chmod(0o755)


def test_change_managers_code_and_tests_are_inside_an_area(tree):
    write(tree, "src/sds/change_manager/part.py")
    write(tree, "tests/change_manager/test_part.py")
    assert answer(tree).answer is Answer.PASSED


@pytest.mark.parametrize(
    ("statement", "problem"),
    [
        ('"""Change Manager.\n\nTakes in: a.\n"""\n', "doesn't state what follows 'Gives out:'"),
        ('"""Change Manager.\n\nGives out: b.\n"""\n', "doesn't state what follows 'Takes in:'"),
        (
            '"""Changes.\n\nTakes in: a.\n\nGives out: b.\n"""\n',
            "doesn't start with the area's name, Change Manager",
        ),
    ],
)
def test_change_manager_without_its_statement_is_failed_and_named(tree, statement, problem):
    write(tree, "src/sds/change_manager/__init__.py", statement)
    assert answer(tree).answer is Answer.FAILED
    assert f"src/sds/change_manager/__init__.py {problem}" in answer(tree).reason


def test_change_manager_without_its_statement_file_is_failed(tree):
    (tree / "src/sds/change_manager/__init__.py").unlink()
    assert answer(tree).answer is Answer.FAILED
    assert "Change Manager has no statement" in answer(tree).reason


def test_the_landlords_code_and_tests_are_inside_an_area(tree):
    write(tree, "src/sds/landlord/part.py", "import sds.identity_and_secrets.values\n")
    write(tree, "tests/landlord/test_part.py", "from sds.landlord import part\n")
    assert answer(tree).answer is Answer.PASSED


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("src/sds/release/part.py", "import sds.landlord\n"),
        ("src/sds/release/part.py", "import sds.landlord.server as served\n"),
        ("src/sds/release/deep/part.py", "from sds.landlord.server import serve\n"),
        ("src/sds/release/part.py", "from sds import landlord\n"),
        ("src/sds/release/part.py", "from .. import landlord\n"),
        ("src/sds/release/deep/part.py", "from ...landlord.server import serve\n"),
        ("tests/release/test_part.py", "def test_x():\n    from sds.landlord import server\n"),
    ],
)
def test_an_import_of_the_landlord_from_another_area_is_failed_and_named(tree, path, text):
    write(tree, path, text)
    assert answer(tree).answer is Answer.FAILED
    assert f"{path} imports the landlord, which no other area may" in answer(tree).reason


@pytest.mark.parametrize(
    "text",
    [
        "import sds.landlords\n",
        "from sds.landlording import x\n",
        'NAME = "sds.landlord"\n',
        "from . import landlord\n",
    ],
)
def test_what_isnt_an_import_of_the_landlord_is_passed(tree, text):
    write(tree, "src/sds/release/part.py", text)
    assert answer(tree).answer is Answer.PASSED


def test_a_file_of_code_that_isnt_python_is_left_to_the_other_checks(tree):
    write(tree, "src/sds/release/page.html", "import sds.landlord\n")
    assert answer(tree).answer is Answer.PASSED


def test_python_that_cant_be_read_is_couldnt_check_and_named(tree):
    write(tree, "src/sds/release/part.py", "def (:\n")
    result = answer(tree)
    assert result.answer is Answer.COULDNT_CHECK
    assert "src/sds/release/part.py" in result.reason


@pytest.mark.parametrize(
    "path",
    ["tests/end_to_end/test_part.py", "tests/fakes/conftest.py", "tests/fakes/deep/conftest.py"],
)
def test_the_end_to_end_tests_and_the_shared_fakes_may_start_the_landlord(tree, path):
    write(tree, path, "from sds.landlord.server import landlord_server\n")
    assert answer(tree).answer is Answer.PASSED


@pytest.mark.parametrize(
    "path", ["src/sds/end_to_end/part.py", "src/sds/fakes/part.py", "tests/end_to_end.py"]
)
def test_the_tests_across_the_areas_are_only_under_tests(tree, path):
    write(tree, path)
    assert answer(tree).answer is Answer.FAILED
    assert path in answer(tree).reason
