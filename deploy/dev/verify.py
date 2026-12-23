"""The dev run's read-only check: asks each service with a public address for its running commit
and its health, and answers passed, failed, or couldn't check (build quality 2). Run from the root
of this repository:

    .venv/bin/python deploy/dev/verify.py <services file>

The services file is TOML, kept outside the repository: one `[services.<name>]` table for each
service, with its `host`, the `commit_path` where it reports its running commit (D-142), the
`health_path` where it answers its health check (D-154), and, if it must run one commit, that
`commit`, 40 lowercase hex characters. `services.example.toml` beside this file shows the shape.

Each read is the one SDS makes itself: the running-commit and health modules' readers, through the
outbound guard, so a GET with no credential, over https, that follows no redirect. A service passes
when it reports a commit (the one it must run, when the file gives one) and its health check
answers 200. It fails when it reports another commit or its health check answers anything else. A
read that couldn't check is couldn't check, never passed. Failed outranks couldn't check, which
outranks passed.

    .venv/bin/python deploy/dev/verify.py --firewall

run on the server, as root, checks the firewall that the server kit installed: the installed script
is this repository's, its boot service is enabled and active, and the script's own `--check`, on the
ranges the boot service gives it, finds each rule in place and no older one. A command that can't be
run couldn't check.

Each line it prints is one JSON object (Code Brain 3): one for each service or part of
the firewall, then the answer. Exit 0 is passed, 1 failed, and 3 couldn't check, as `make check`
gives them. It changes nothing.
"""

import json
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from sds.checks.result import Answer, Result, combine
from sds.checks.word_list import COMMIT
from sds.identity_and_secrets.https_sender import https_sender
from sds.identity_and_secrets.outbound import Outbound, address
from sds.modules.health.reader import HealthReader
from sds.modules.running_commit.answers import Report
from sds.modules.running_commit.reader import RunningCommitReader

EXIT_CODES: Final = {Answer.PASSED: 0, Answer.FAILED: 1, Answer.COULDNT_CHECK: 3}
TIMEOUT: Final = 10.0
KEYS: Final = frozenset({"host", "commit_path", "health_path"})
OPTIONAL: Final = frozenset({"commit"})


FIREWALL: Final = "--firewall"
# What the server kit installs (`deploy/server/kit_networks.py`), under the server's root.
SCRIPT: Final = "usr/local/lib/sds/firewall.sh"
BOOT_SERVICE: Final = "sds-firewall.service"
SERVICE_FILE: Final = f"etc/systemd/system/{BOOT_SERVICE}"
STARTS: Final = f"ExecStart=/bin/bash /{SCRIPT} "
OURS: Final = Path(__file__).parents[1] / "server" / "firewall.sh"
COMMAND_LIMIT: Final = 60.0


class ServicesError(Exception):
    """The services file can't be read whole. The message says what's wrong."""


@dataclass(frozen=True)
class Service:
    name: str
    host: str
    commit_path: str
    health_path: str
    commit: str | None


def read_services(path: Path) -> tuple[Service, ...]:
    try:
        listed = tomllib.loads(path.read_text())
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ServicesError(f"the services file can't be read: {type(error).__name__}") from None
    services = listed.get("services")
    if set(listed) != {"services"} or not isinstance(services, dict) or not services:
        raise ServicesError("the services file holds one table, services, of one or more")
    return tuple(_service(name, each) for name, each in services.items())


def _service(name: str, listed: object) -> Service:
    if not isinstance(listed, dict) or not KEYS <= set(listed) <= KEYS | OPTIONAL:
        raise ServicesError(f"{name} gives host, commit_path, health_path, and commit or nothing")
    commit = listed.get("commit")
    if commit is not None and (type(commit) is not str or COMMIT.fullmatch(commit) is None):
        raise ServicesError(f"{name}'s commit isn't 40 lowercase hex characters")
    try:
        host, commit_path = address(listed["host"], listed["commit_path"])
        address(host, listed["health_path"])
    except ValueError as error:
        raise ServicesError(f"{name}: {error}") from None
    return Service(name, host, commit_path, listed["health_path"], commit)


def check_service(service: Service, outbound: Outbound) -> tuple[Result, str | None]:
    """The service's answer, and the commit it reports, or None when that couldn't be read."""
    read = RunningCommitReader(service.host, service.commit_path, outbound, timeout=TIMEOUT).read()
    health = HealthReader(service.host, service.health_path, outbound, timeout=TIMEOUT).read()
    reported = read.commit if read.answer is Report.REPORTED else None
    if health.answer is Answer.FAILED:
        return Result(service.name, Answer.FAILED, f"its health check: {health.reason}"), reported
    if reported is not None and service.commit not in (None, reported):
        return Result(service.name, Answer.FAILED, "it runs another commit"), reported
    if reported is None:
        reason = f"its running commit: {read.reason}"
        return Result(service.name, Answer.COULDNT_CHECK, reason), reported
    if health.answer is Answer.COULDNT_CHECK:
        reason = f"its health check: {health.reason}"
        return Result(service.name, Answer.COULDNT_CHECK, reason), reported
    return Result(service.name, Answer.PASSED), reported


def exit_code(command: Sequence[str]) -> int:
    return subprocess.run(command, capture_output=True, timeout=COMMAND_LIMIT).returncode


def check_firewall(root: Path, run: Callable[[Sequence[str]], int]) -> list[Result]:
    """Each part of the firewall installed under `root`, asked with `run`, which gives a command's
    exit code."""

    def systemd_says(what: str) -> int:
        return 0 if run(["systemctl", what, "--quiet", BOOT_SERVICE]) == 0 else 1

    def rules() -> int:
        lines = (root / SERVICE_FILE).read_text().splitlines()
        ranges = [line.removeprefix(STARTS).split() for line in lines if line.startswith(STARTS)]
        # A boot service that gives the script no ranges puts no rule in place.
        check = ["/bin/bash", str(root / SCRIPT), "--check"]
        return run([*check, *ranges[0]]) if ranges else 1

    return [
        _part("the installed script", lambda: (root / SCRIPT).read_text() != OURS.read_text()),
        _part("enabled at boot", lambda: systemd_says("is-enabled")),
        _part("active", lambda: systemd_says("is-active")),
        _part("the rules", rules),
    ]


def _part(name: str, look: Callable[[], int]) -> Result:
    """The part's answer from what `look` gives: 0 for passed, 1 for failed, or anything else for
    couldn't check."""
    try:
        code = look()
    except (OSError, UnicodeDecodeError, subprocess.TimeoutExpired) as error:
        # Not swallowed: what can't be read or run is couldn't check, with the reason.
        return Result(name, Answer.COULDNT_CHECK, f"it couldn't be read: {type(error).__name__}")
    if code == 0:
        return Result(name, Answer.PASSED)
    if code == 1:
        return Result(name, Answer.FAILED, "it isn't as the kit installs it")
    return Result(name, Answer.COULDNT_CHECK, f"its check exited {code}")


def main(
    arguments: Sequence[str],
    outbound: Outbound | None = None,
    root: Path = Path("/"),
    run: Callable[[Sequence[str]], int] = exit_code,
) -> int:
    if list(arguments) == [FIREWALL]:
        parts = check_firewall(root, run)
        for each in parts:
            line = {"firewall": each.check, "answer": each.answer.value}
            print(json.dumps(line | {"reason": each.reason}))
        return _said(combine("verify", parts))
    if len(arguments) != 1:
        return _said(Result("verify", Answer.COULDNT_CHECK, "give one services file"))
    try:
        services = read_services(Path(arguments[0]))
    except ServicesError as error:
        return _said(Result("verify", Answer.COULDNT_CHECK, str(error)))
    sending = outbound or Outbound(https_sender(), sleep=time.sleep)
    results = []
    for service in services:
        result, reported = check_service(service, sending)
        results.append(result)
        line = {"service": service.name, "answer": result.answer.value}
        print(json.dumps(line | {"commit": reported, "reason": result.reason}))
    return _said(combine("verify", results))


def _said(result: Result) -> int:
    print(json.dumps({"answer": result.answer.value, "reason": result.reason}))
    return EXIT_CODES[result.answer]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
