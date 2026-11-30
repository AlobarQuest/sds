"""Run one of this repository's tools from its own .venv, with a time limit."""

import contextlib
import os
import signal
import subprocess
from dataclasses import dataclass
from pathlib import Path

from sds.checks.run_check import CouldntCheckError

# A caller's environment can point these tools at another configuration or version.
DROPPED_PREFIXES = ("RUFF_", "PYRIGHT_", "PYTHON", "FORCE_COLOR", "CLICOLOR")


@dataclass(frozen=True)
class Output:
    code: int
    stdout: str
    stderr: str

    def unexpected(self, tool: str) -> CouldntCheckError:
        """The tool ended in a way that says nothing about the code."""
        last = (self.stderr.strip() or self.stdout.strip() or "no output").splitlines()[-1]
        return CouldntCheckError(f"{tool} exited {self.code} without a report: {last}")


def run_tool(root: Path, tool: str, *arguments: str, seconds: int) -> Output:
    executable = root / ".venv" / "bin" / tool
    if not executable.exists():
        raise CouldntCheckError(f"{tool} is missing from .venv; run `uv sync`")
    environment = {
        name: value for name, value in os.environ.items() if not name.startswith(DROPPED_PREFIXES)
    }
    try:
        process = subprocess.Popen(
            [str(executable), *arguments],
            cwd=root,
            env=environment | {"NO_COLOR": "1"},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
            errors="replace",
            start_new_session=True,
        )
    except OSError as error:
        raise CouldntCheckError(f"{tool} can't start: {error}") from error
    try:
        stdout, stderr = process.communicate(timeout=seconds)
    except subprocess.TimeoutExpired as error:
        _stop(process)
        raise CouldntCheckError(f"{tool} ran past its limit of {seconds} seconds") from error
    except BaseException:
        _stop(process)
        raise
    return Output(process.returncode, stdout, stderr)


def _stop(process: subprocess.Popen[str]) -> None:
    """Stop the tool and what it started, which would otherwise hold its pipes open."""
    # The group is gone if the tool ended first, and then there is nothing to stop.
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)
    process.communicate()
