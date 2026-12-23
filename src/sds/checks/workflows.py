"""The repository's workflow files, for each check that reads them."""

from pathlib import Path
from typing import Final

from sds.checks.run_check import CouldntCheckError

WORKFLOWS: Final = Path(".github/workflows")


def workflow_files(root: Path) -> list[Path]:
    """Every file GitHub reads as a workflow. None is couldn't check."""
    found = sorted(
        path for pattern in ("*.yml", "*.yaml") for path in (root / WORKFLOWS).glob(pattern)
    )
    if not found:
        raise CouldntCheckError(f"{WORKFLOWS} holds no workflow")
    return found
