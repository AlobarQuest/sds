"""Rule 23, the SDK's process: the access token and a secret's value reach it over a pipe, never in
its arguments or its environment, and it prints neither."""

import subprocess
import sys
import uuid
from pathlib import Path

from sds.modules.bitwarden.sdk import real_sdk

# Stands where the SDK's native part does, in the process: it answers each command with the command
# itself, and prints it both ways the SDK could.
ECHOING = """
import json, os, sys, types
class Client:
    def __init__(self, settings): pass
    def run_command(self, command):
        print(command, flush=True)
        os.write(1, command.encode())
        os.write(2, command.encode())
        return json.dumps({"success": True, "data": None, "sent": json.loads(command)})
sys.modules["bitwarden_py"] = types.SimpleNamespace(BitwardenClient=Client)
from sds.modules.bitwarden.sdk_child import main
main()
"""


def test_rule_23_the_token_and_a_value_go_over_a_pipe_and_are_never_printed(monkeypatch, capfd):
    monkeypatch.setattr(
        "sds.modules.bitwarden.stoppable.COMMAND", (sys.executable, "-I", "-c", ECHOING)
    )
    started = []

    class Kept(subprocess.Popen):
        def __init__(self, *arguments, **options):
            super().__init__(*arguments, **options)
            started.append(self)

    monkeypatch.setattr(subprocess, "Popen", Kept)
    token, value = (f"made-up-{uuid.uuid4().hex}" for _ in range(2))
    sdk = real_sdk("https://api.made-up.example", "https://identity.made-up.example")
    client = sdk._client
    with_token = client.inner.run_command(f'{{"token": "{token}"}}')
    # A value longer than a pipe holds at once, on two lines and past ASCII, comes through whole.
    long_value = value * 5_000 + "\\n\\u00e9"
    with_value = client.inner.run_command(f'{{"value": "{long_value}"}}')
    assert token in with_token
    assert value * 5_000 in with_value
    [process] = started
    seen = [Path(f"/proc/{process.pid}/{file}").read_bytes() for file in ("cmdline", "environ")]
    printed = capfd.readouterr()
    for secret in (token, value):
        assert not any(secret.encode() in each for each in seen)
        assert secret not in printed.out + printed.err
