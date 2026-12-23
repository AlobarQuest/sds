"""The uv version check: the image, the build backend, and every setup-uv step name one version."""

from pathlib import Path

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


def test_a_missing_build_backend_couldnt_check(tmp_path: Path) -> None:
    root = _tree(tmp_path, "0.14.0", "0.14.0", "0.14.0")
    (root / "pyproject.toml").write_text("[project]\n")
    assert _answer(root).answer is Answer.COULDNT_CHECK


def test_this_tree_names_one_version() -> None:
    assert _answer(ROOT).answer is Answer.PASSED
