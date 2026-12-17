"""Rule 20, the entry point's part: the instance checks its settings when it starts, refuses to
start on a bad one, and names it."""

import json

import pytest

from sds.instance.run import Start, main
from sds.instance.run_settings import PASS_EVERY


@pytest.fixture
def start(tmp_path):
    """A start whose build has a commit, so the settings are what's checked."""
    commit_file = tmp_path / "commit"
    commit_file.write_text("c3" * 20 + "\n")
    return Start(commit_file=commit_file)


def test_rule_20_a_bad_setting_refuses_the_start_naming_it(settings_file, start, capsys):
    text = settings_file.read_text().replace(f"{PASS_EVERY.name} = 60", f"{PASS_EVERY.name} = 0")
    settings_file.write_text(text)
    assert main(["--settings", str(settings_file)], start=start) == 2
    [line] = capsys.readouterr().out.splitlines()
    logged = json.loads(line)
    assert logged["event"] == "the instance refuses to start on its settings"
    assert [problem.split(":")[0] for problem in logged["problems"]] == [PASS_EVERY.name]


def test_rule_20_a_missing_settings_file_refuses_the_start(tmp_path, start, capsys):
    assert main(["--settings", str(tmp_path / "missing.toml")], start=start) == 2
    logged = json.loads(capsys.readouterr().out)
    assert logged["problems"] == ["the configuration file is missing"]


def test_rule_20_a_value_a_part_refuses_at_the_start_is_one_log_line_and_exit_2(
    settings_file, start, capsys, monkeypatch
):
    def refusing(*given, **named):
        raise ValueError("zz-the-part-said")

    monkeypatch.setattr("sds.instance.run.outside_parts", refusing)
    assert main(["--settings", str(settings_file)], start=start) == 2
    [line] = capsys.readouterr().out.splitlines()
    logged = json.loads(line)
    assert logged["event"] == "the instance couldn't build its parts"
    assert logged["error"] == "ValueError"
    assert "zz-the-part-said" not in line
