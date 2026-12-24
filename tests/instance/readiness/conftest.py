"""Clones of made-up apps for the readiness report, and fake reads of an app's address. Nothing here
reaches a network, and every name is made up. The ready app is the dev run's test member, from the
files its runbook gives."""

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import pytest
import structlog

from sds.checks.result import Answer, Result
from sds.instance.readiness_report import DRAFT, REPORT, AppReads, main
from sds.modules.github.reader import ENTRIES_KEY, LOCK_FILE, MANIFEST
from sds.modules.health.answers import HealthAnswer
from sds.modules.https_redirect.reader import REDIRECT_CHECK
from sds.modules.running_commit.answers import Report, RunningCommitAnswer

HOST = "app.example.test"
DOCS = Path(__file__).parents[3] / "docs/operations"
MANIFEST_TEXT = json.dumps({"scripts": {"test": "node --test"}, "dependencies": {"ms": "2.0.0"}})
LOCK_TEXT = json.dumps(
    {"lockfileVersion": 3, ENTRIES_KEY: {"": {}, "node_modules/ms": {"version": "2.0.0"}}}
)


def code_blocks(page):
    """Each code block of `page`, as its language and its text, in order."""
    return re.findall(r"^```(\w+)\n(.*?)^```$", (DOCS / page).read_text(), re.M | re.S)


def test_members_files():
    """The test member's files, as its page gives them, with the lock file npm would write."""
    manifest, server, test, dockerfile, workflow = (
        text for _, text in code_blocks("dev-test-member.md")[:5]
    )
    return {
        MANIFEST: manifest,
        LOCK_FILE: LOCK_TEXT,
        "server.js": server,
        "test/ms.test.js": test,
        "Dockerfile": dockerfile,
        ".github/workflows/test.yml": workflow,
    }


# Not a test, though its name starts as one: it's the test member's files.
test_members_files.__test__ = False


def git(*arguments, at):
    subprocess.run(
        ["git", "-c", "user.name=A", "-c", "user.email=a@example.test", *arguments],
        cwd=at,
        check=True,
        capture_output=True,
    )


@pytest.fixture
def clone_of(tmp_path):
    """Makes a repository of the files given, by path, and gives a clone of it."""

    def make(files):
        origin = tmp_path / "origin"
        origin.mkdir()
        git("init", "--initial-branch=main", at=origin)
        for path, text in {"README": "a made-up app\n", **files}.items():
            (origin / path).parent.mkdir(parents=True, exist_ok=True)
            (origin / path).write_text(text)
        git("add", "--all", "--force", at=origin)
        git("commit", "--message", "a made-up app", at=origin)
        git("clone", str(origin), str(tmp_path / "app"), at=tmp_path)
        clone = tmp_path / "app"
        git("remote", "set-url", "origin", "https://github.com/example-owner/example-app", at=clone)
        return clone

    return make


@dataclass
class FakeReads:
    """The app at its address, which answers as a ready one does unless a test says otherwise.
    `asked` holds each address read."""

    commit: RunningCommitAnswer = RunningCommitAnswer(Report.REPORTED, commit="a" * 40)
    answers_health: HealthAnswer = HealthAnswer(Answer.PASSED)
    redirect: Result = Result(REDIRECT_CHECK, Answer.PASSED)
    asked: list = field(default_factory=list)

    def reads(self):
        def said(answer):
            return lambda *address: self.asked.append(address) or answer

        return AppReads(said(self.commit), said(self.answers_health), said(self.redirect))


@dataclass
class Ran:
    code: int
    line: dict
    out: Path
    said: str

    @property
    def draft(self):
        return (self.out / DRAFT).read_text()

    @property
    def report(self):
        return (self.out / REPORT).read_text()

    def section(self, feature):
        """The report's part for `feature`, with its heading."""
        return next(part for part in self.report.split("\n## ") if part.startswith(f"{feature}: "))


@pytest.fixture
def app():
    return FakeReads()


@pytest.fixture
def run(tmp_path, app, capsys):
    """Runs the command on a clone; gives its exit code, its last log line, and its files."""

    def run(clone, address=None, out=None):
        out = tmp_path / "out" if out is None else out
        argv = ["--clone", str(clone), "--out", str(out)]
        argv += [] if address is None else ["--address", address]
        code = main(argv, reads=app.reads)
        said = capsys.readouterr().out
        return Ran(code, json.loads(said.strip().splitlines()[-1]), out, said)

    yield run
    structlog.reset_defaults()


ANSWERS = {
    "member": '"app-a"',
    "resource": '"repository-resource-1"',
    "checks_hold_production_secrets": "false",
    "databases": "[]",
    "deploys.app": '"app-resource-1"',
    "deploys.running_commit_host": f'"{HOST}"',
    "deploys.running_commit_path": '"/commit"',
    "deploys.health_host": f'"{HOST}"',
    "deploys.health_path": '"/health"',
    "migrations.path": '"db/migrations"',
    "migrations.databases": '["database-resource-1"]',
    "creates.instance_network": '"instance-net"',
    "creates.apps_network": '"apps-net"',
    "creates.databases": "{}",
    "creates.change_manager.cpu_millicores": "500",
    "creates.change_manager.memory_mib": "256",
    "creates.app.port": "3000",
    "creates.app.cpu_millicores": "500",
    "creates.app.memory_mib": "256",
}


def questions_in(draft):
    """The key of each question left in the draft, with its table's name."""
    table, keys = "", []
    for line in draft.splitlines():
        if line.startswith("["):
            table = line.strip("[]") + "."
        elif line.endswith(' = ["?"]'):
            keys.append(table + line.split(" = ")[0])
    return keys


def answered(draft, answers=ANSWERS):
    """The draft with each question that `answers` answers answered, and nothing else changed."""
    table, lines = "", []
    for line in draft.splitlines():
        if line.startswith("["):
            table = line.strip("[]") + "."
        key = table + line.split(" = ")[0]
        if line.endswith(' = ["?"]') and key in answers:
            line = f"{line.split(' = ')[0]} = {answers[key]}"
        lines.append(line)
    return "\n".join(lines) + "\n"
