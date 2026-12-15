"""Rule 20, the entry point's part: the instance checks its settings when it starts, refuses to
start on a bad one, and names it."""

import json

from sds.instance.run import main
from sds.instance.run_settings import PASS_EVERY


def test_rule_20_a_bad_setting_refuses_the_start_naming_it(settings_file, capsys):
    text = settings_file.read_text().replace(f"{PASS_EVERY.name} = 60", f"{PASS_EVERY.name} = 0")
    settings_file.write_text(text)
    assert main(["--settings", str(settings_file)]) == 2
    [line] = capsys.readouterr().out.splitlines()
    logged = json.loads(line)
    assert logged["event"] == "the instance refuses to start on its settings"
    assert [problem.split(":")[0] for problem in logged["problems"]] == [PASS_EVERY.name]


def test_rule_20_a_missing_settings_file_refuses_the_start(tmp_path, capsys):
    assert main(["--settings", str(tmp_path / "missing.toml")]) == 2
    logged = json.loads(capsys.readouterr().out)
    assert logged["problems"] == ["the configuration file is missing"]
