import time

import pytest

from sds.checks.run_check import CouldntCheckError
from sds.checks.tool import run_tool


@pytest.fixture
def make_tool(tmp_path):
    def make(text):
        tool = tmp_path / ".venv" / "bin" / "tool"
        tool.parent.mkdir(parents=True)
        tool.write_text(text)
        tool.chmod(0o755)
        return tmp_path

    return make


def test_a_missing_tool_is_not_looked_for_on_the_path(tmp_path):
    with pytest.raises(CouldntCheckError, match="sh is missing"):
        run_tool(tmp_path, "sh", seconds=5)


def test_a_tool_that_cannot_start(make_tool):
    root = make_tool("#!/no/such/interpreter\n")
    with pytest.raises(CouldntCheckError, match="can't start"):
        run_tool(root, "tool", seconds=5)


def test_a_tool_past_its_limit_is_stopped_with_what_it_started(make_tool):
    root = make_tool("#!/bin/sh\nsleep 60 &\nwait\n")
    started = time.monotonic()
    with pytest.raises(CouldntCheckError, match="limit of 1 seconds"):
        run_tool(root, "tool", seconds=1)
    assert time.monotonic() - started < 30


def test_the_callers_environment_cannot_configure_the_tool(make_tool, monkeypatch):
    monkeypatch.setenv("RUFF_CONFIG", "elsewhere.toml")
    root = make_tool('#!/bin/sh\necho "config=$RUFF_CONFIG"\nexit 7\n')
    output = run_tool(root, "tool", seconds=5)
    assert (output.code, output.stdout) == (7, "config=\n")
