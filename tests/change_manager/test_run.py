"""Change Manager's entry point, `sds-change-manager`: from good settings and the build's commit
it builds the application and hands it to the server; it refuses to start, in one JSON log line
with exit code 2, on a commit that isn't one or a part that raises; and the server it hands to
logs JSON lines to stdout and keeps no access log."""

import json
import logging

import pytest
from fastapi.testclient import TestClient

from sds.change_manager.run import PORT, main, server_config
from sds.instance.build_commit import COMMIT_FIELD
from tests.change_manager.conftest import BUILT_COMMIT


def started(path, commit_file, capsys):
    served = []
    code = main(["--settings", str(path)], commit_file=commit_file, serve=served.append)
    lines = capsys.readouterr().out.splitlines()
    return code, served, [json.loads(line) for line in lines]


def test_good_settings_serve_the_application_naming_the_builds_commit(
    settings_file, commit_file, capsys
):
    code, [application], logged = started(settings_file(), commit_file, capsys)
    assert code == 0
    assert [line["event"] for line in logged] == ["Change Manager is starting"]
    assert logged[0]["commit"] == BUILT_COMMIT
    client = TestClient(application)
    assert client.get("/version").json() == {COMMIT_FIELD: BUILT_COMMIT}
    assert client.get("/health/live").json() == {"status": "live", "build": BUILT_COMMIT}


@pytest.mark.parametrize("text", [None, "", "c3" * 19, "C3" * 20, "c3" * 20 + "\n\n", "g" * 40])
def test_a_build_with_no_commit_refuses_to_start(settings_file, commit_file, capsys, text):
    if text is None:
        commit_file.unlink()
    else:
        commit_file.write_text(text)
    code, served, [logged] = started(settings_file(), commit_file, capsys)
    assert (code, served) == (2, [])
    assert logged["event"] == "Change Manager's build has no commit"


def test_a_part_that_raises_refuses_to_start_naming_the_error_alone(
    settings_file, commit_file, capsys, monkeypatch
):
    def refusing(*given, **named):
        raise ValueError("zz-the-part-said")

    monkeypatch.setattr("sds.change_manager.run.Caller", refusing)
    code, served, [logged] = started(settings_file(), commit_file, capsys)
    assert (code, served) == (2, [])
    assert logged["event"] == "Change Manager couldn't build its parts"
    assert logged["error"] == "ValueError"
    assert "zz-the-part-said" not in json.dumps(logged)


def test_the_server_listens_on_its_port_with_no_access_log(settings_file, commit_file, capsys):
    _code, [application], _logged = started(settings_file(), commit_file, capsys)
    config = server_config(application)
    assert (config.host, config.port, config.access_log) == ("0.0.0.0", PORT, False)
    assert config.server_header is False


def test_the_servers_own_log_lines_are_json_on_stdout(settings_file, commit_file, capsys):
    _code, [application], _logged = started(settings_file(), commit_file, capsys)
    server_config(application)
    logging.getLogger("uvicorn.error").warning("made-up line")
    [line] = capsys.readouterr().out.splitlines()
    logged = json.loads(line)
    assert (logged["event"], logged["level"]) == ("made-up line", "warning")
    assert "timestamp" in logged


def test_a_server_line_with_an_exception_names_its_type_alone(settings_file, commit_file, capsys):
    _code, [application], _logged = started(settings_file(), commit_file, capsys)
    server_config(application)
    try:
        raise ValueError("zz-what-the-error-said")
    except ValueError:
        logging.getLogger("uvicorn.error").exception("Exception in ASGI application")
    [line] = capsys.readouterr().out.splitlines()
    logged = json.loads(line)
    assert logged["error"] == "ValueError"
    assert "zz-what-the-error-said" not in line
