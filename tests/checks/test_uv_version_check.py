"""The uv version check: the image, the build backend, and every setup-uv step name one version."""

import re
from pathlib import Path

import pytest

from sds.checks.result import Answer
from sds.checks.run_check import run_check
from sds.checks.uv_version_check import check_uv_version

ROOT = Path(__file__).parents[2]
DIGEST = "sha256:" + "a" * 64
STEP = """\
      - uses: astral-sh/setup-uv@{sha} # v10
        with:
          version: "{version}"
      - run: uv sync --frozen
"""


def _tree(tmp_path: Path, image: str, backend: str, *steps: str | None) -> Path:
    (tmp_path / "images" / "base").mkdir(parents=True)
    (tmp_path / "images" / "base" / "Dockerfile").write_text(
        f"FROM docker.io/library/python:3.12@{DIGEST} AS python\n"
        f"FROM ghcr.io/astral-sh/uv:{image}@{DIGEST} AS uv\n"
    )
    (tmp_path / "pyproject.toml").write_text(
        f'[build-system]\nrequires = ["uv_build=={backend}"]\n'
    )
    workflows = tmp_path / ".github" / "workflows"
    workflows.mkdir(parents=True)
    body = "jobs:\n  check:\n    steps:\n"
    for version in steps:
        if version is None:
            body += "      - uses: astral-sh/setup-uv@" + "b" * 40 + "\n      - run: uv sync\n"
        else:
            body += STEP.format(sha="b" * 40, version=version)
    (workflows / "check.yml").write_text(body)
    return tmp_path


def _answer(root: Path):
    return run_check("uv version", lambda: check_uv_version(root))


def test_one_version_everywhere_passes(tmp_path: Path) -> None:
    result = _answer(_tree(tmp_path, "0.14.0", "0.14.0", "0.14.0", "0.14.0"))
    assert result.answer is Answer.PASSED
    assert result.examined == "4 places that name uv's version"


def test_a_place_left_behind_fails_and_names_each_place(tmp_path: Path) -> None:
    result = _answer(_tree(tmp_path, "0.14.0", "0.10.9", "0.10.9"))
    assert result.answer is Answer.FAILED
    assert "images/base/Dockerfile names 0.14.0" in result.reason
    assert "pyproject.toml names 0.10.9" in result.reason
    assert ".github/workflows/check.yml line 4 names 0.10.9" in result.reason


def test_a_setup_step_without_a_version_fails(tmp_path: Path) -> None:
    result = _answer(_tree(tmp_path, "0.14.0", "0.14.0", None))
    assert result.answer is Answer.FAILED
    assert "check.yml line 4's setup-uv step names no version" in result.reason


USES = "uses: astral-sh/setup-uv@" + "b" * 40
FORMS = {
    "on the dash's line": f"      - {USES} # v10\n",
    "quoted": "      - uses: 'astral-sh/setup-uv@v10'\n",
    "after an anchor": f"      - &uv\n        {USES}\n",
    "after a bare dash": f"      -\n        {USES}\n",
    "after a name": f"      - name: Install uv\n        {USES}\n",
    "after a comment": f"      - &uv\n    # Why uv.\n        {USES}\n",
    "after a key that holds keys": f"      - env:\n          A: b\n        {USES}\n",
}
AFTER = '      - uses: other/tool@v1\n        with:\n          version: "9.9.9"\n'


def _with_workflow(tmp_path: Path, steps: str, name: str = "other.yml") -> Path:
    root = _tree(tmp_path, "0.14.0", "0.14.0", "0.14.0")
    text = f"jobs:\n  a:\n    steps:\n{steps}"
    (root / ".github" / "workflows" / name).write_text(text)
    return root


def _given(version: str) -> str:
    return f'        with:\n          version: "{version}"\n'


@pytest.mark.parametrize("form", FORMS.values(), ids=FORMS)
def test_a_step_in_each_form_with_the_right_version_passes(tmp_path: Path, form: str) -> None:
    result = _answer(_with_workflow(tmp_path, form + _given("0.14.0") + AFTER))
    assert result.answer is Answer.PASSED
    assert result.examined == "4 places that name uv's version"


@pytest.mark.parametrize("form", FORMS.values(), ids=FORMS)
def test_a_step_in_each_form_with_another_version_fails(tmp_path: Path, form: str) -> None:
    result = _answer(_with_workflow(tmp_path, form + _given("0.10.9") + AFTER))
    assert result.answer is Answer.FAILED
    assert re.search(r"other\.yml line \d names 0\.10\.9", result.reason)


@pytest.mark.parametrize("form", FORMS.values(), ids=FORMS)
def test_a_step_in_each_form_with_no_version_fails(tmp_path: Path, form: str) -> None:
    result = _answer(_with_workflow(tmp_path, form + AFTER))
    assert result.answer is Answer.FAILED
    assert re.search(r"other\.yml line \d's setup-uv step names no version", result.reason)


def test_a_version_given_before_uses_is_the_steps(tmp_path: Path) -> None:
    steps = f'      - with:\n          version: "0.10.9"\n        {USES}\n'
    result = _answer(_with_workflow(tmp_path, steps))
    assert result.answer is Answer.FAILED
    assert "other.yml line 6 names 0.10.9" in result.reason


def test_a_version_under_another_key_isnt_the_steps(tmp_path: Path) -> None:
    steps = f'      - {USES}\n        env:\n          version: "0.14.0"\n'
    result = _answer(_with_workflow(tmp_path, steps))
    assert result.answer is Answer.FAILED
    assert "other.yml line 4's setup-uv step names no version" in result.reason


@pytest.mark.parametrize(
    "steps",
    [
        f'      - {{ {USES}, with: {{ version: "0.14.0" }} }}\n',
        '      - "uses": astral-sh/setup-uv@v10\n' + _given("0.14.0"),
        "      - uses: >-\n          astral-sh/setup-uv@v10\n" + _given("0.14.0"),
        f"      {USES}\n" + _given("0.14.0"),
    ],
    ids=["a flow mapping", "a quoted key", "a value on the next line", "no dash"],
)
def test_a_setup_uv_that_cant_be_placed_in_a_step_couldnt_check(tmp_path: Path, steps: str) -> None:
    result = _answer(_with_workflow(tmp_path, steps))
    assert result.answer is Answer.COULDNT_CHECK
    assert "other.yml line" in result.reason
    assert "names setup-uv in a form the check can't read" in result.reason


def test_a_workflow_named_yaml_is_read_too(tmp_path: Path) -> None:
    result = _answer(_with_workflow(tmp_path, FORMS["quoted"], "other.yaml"))
    assert result.answer is Answer.FAILED
    assert "other.yaml line 4's setup-uv step names no version" in result.reason


def test_a_tree_with_no_workflow_couldnt_check(tmp_path: Path) -> None:
    root = _tree(tmp_path, "0.14.0", "0.14.0")
    (root / ".github" / "workflows" / "check.yml").unlink()
    result = _answer(root)
    assert result.answer is Answer.COULDNT_CHECK
    assert result.reason == ".github/workflows holds no workflow"


def test_every_setup_uv_line_of_this_repositorys_workflows_is_read(tmp_path: Path) -> None:
    # An image of another version makes the check name each place it read.
    root = _tree(tmp_path, "0.0.1", "0.0.1")
    named = set[str]()
    for workflow in (ROOT / ".github" / "workflows").iterdir():
        text = workflow.read_text()
        (root / ".github" / "workflows" / workflow.name).write_text(text)
        for number, line in enumerate(text.splitlines(), start=1):
            if "astral-sh/setup-uv@" in line:
                named.add(f".github/workflows/{workflow.name} line {number}")
    read = set(re.findall(r"(\.github/workflows/\S+ line \d+) names", _answer(root).reason))
    assert any("/check.yml " in place for place in named)
    assert read == named


def test_a_missing_build_backend_couldnt_check(tmp_path: Path) -> None:
    root = _tree(tmp_path, "0.14.0", "0.14.0", "0.14.0")
    (root / "pyproject.toml").write_text("[project]\n")
    assert _answer(root).answer is Answer.COULDNT_CHECK


def test_this_tree_names_one_version() -> None:
    assert _answer(ROOT).answer is Answer.PASSED
