"""Run git for a check, in the tree being checked, and confirm that the tree is a repository's top.

Every failure is a `CouldntCheckError` that says why.
"""

import os
import subprocess
from pathlib import Path

from sds.checks.run_check import CouldntCheckError

SECONDS = 120
# A caller's GIT_DIR, GIT_INDEX_FILE, and the like would point git at another repository.
DROPPED_PREFIX = "GIT_"


def git(
    root: Path, *arguments: str, given: bytes = b"", accepted: tuple[int, ...] = (0,)
) -> subprocess.CompletedProcess[bytes]:
    """`accepted` holds the exit codes that are answers. Any other is an error."""
    environment = {n: v for n, v in os.environ.items() if not n.startswith(DROPPED_PREFIX)}
    try:
        done = subprocess.run(
            ["git", *arguments],
            cwd=root,
            env=environment,
            input=given,
            capture_output=True,
            timeout=SECONDS,
        )
    except OSError as error:
        raise CouldntCheckError(f"git can't start: {error}") from error
    except subprocess.TimeoutExpired as error:
        raise CouldntCheckError(f"git {arguments[0]} ran past {SECONDS} seconds") from error
    if done.returncode not in accepted:
        said = done.stderr.decode("utf-8", "replace").strip().splitlines() or ["no output"]
        raise CouldntCheckError(f"git {arguments[0]} exited {done.returncode}: {said[-1]}")
    return done


def confirm_the_repository(root: Path) -> None:
    """A tree inside another repository, without its own, would have the outer one examined."""
    top = git(root, "rev-parse", "--show-toplevel").stdout.strip()
    if Path(os.fsdecode(top)).resolve() != root:
        raise CouldntCheckError(f"{root} isn't the top of a git repository")
