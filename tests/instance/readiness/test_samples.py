"""The samples a person copies into an app (`docs/operations/onboarding-samples.md`), checked as far
as they can be without Docker: the addresses' code runs and replies as SDS reads, the workflow
parses and pins its action, and the report finds what the samples give."""

import re
import subprocess
from pathlib import Path

import nodejs_wheel
import pytest

from sds.checks.image_pins_check import PINNED_ACTION
from sds.checks.result import Answer
from sds.identity_and_secrets.outbound import Reply
from sds.modules.health.replies import answer_for
from sds.modules.running_commit.answers import Report
from sds.modules.running_commit.replies import answer_from
from sds.modules.toolchain.launch_image import NPM_LAUNCH_IMAGE
from tests.instance.readiness.conftest import code_blocks, questions_in
from tests.instance.readiness.conftest import test_members_files as ready_files

NODE = Path(nodejs_wheel.__path__[0]) / "bin/node"
COMMIT = "0123456789" * 4
CODE, DOCKERFILE, IGNORED, WORKFLOW = (text for _, text in code_blocks("onboarding-samples.md"))
ASK = """
const { answered } = require("./sds-addresses.js");
const [method, url] = process.argv.slice(2);
let status = 0;
const response = {
  writeHead(given) { status = given; },
  end(body = "") { process.stdout.write(`${status}\\n${body}`); },
};
if (!answered({ method, url }, response)) process.stdout.write("0\\n");
"""


@pytest.fixture
def ask(tmp_path):
    """Asks the sample's code for a path; gives its reply, status 0 for one it leaves alone."""
    (tmp_path / "sds-addresses.js").write_text(CODE)
    (tmp_path / "ask.js").write_text(ASK)

    def ask(path, commit=COMMIT, method="GET"):
        ran = subprocess.run(
            [NODE, "ask.js", method, path],
            cwd=tmp_path,
            env={"SOURCE_COMMIT": commit},
            check=True,
            capture_output=True,
            timeout=60,
        )
        status, body = ran.stdout.split(b"\n", 1)
        return Reply(int(status), body)

    return ask


def test_the_samples_addresses_reply_in_the_form_sds_reads(ask):
    reported = answer_from(ask("/running-commit"))

    assert (reported.answer, reported.commit) == (Report.REPORTED, COMMIT)
    assert answer_for(ask("/health").status).answer is Answer.PASSED


@pytest.mark.parametrize("commit", ["", "main", COMMIT[:7]])
def test_with_no_whole_commit_the_sample_reports_none(ask, commit):
    assert answer_from(ask("/running-commit", commit)).answer is Report.COULDNT_CHECK


def test_the_sample_leaves_every_other_request_to_the_app(ask):
    assert ask("/").status == ask("/health", method="POST").status == 0


def parsed(text):
    """The workflow's YAML, for the forms the sample uses: mappings and lists by indentation, and
    plain values. Any other form raises."""
    lines = [re.sub(r"\s+#.*", "", line) for line in text.splitlines() if line.strip()]

    def depth(at):
        return len(lines[at]) - len(lines[at].lstrip())

    def items(at, indent):
        found = []
        while at < len(lines) and depth(at) == indent and lines[at].lstrip().startswith("- "):
            lines[at] = lines[at].replace("- ", "  ", 1)
            item, at = keys(at, indent + 2)
            found.append(item)
        return found, at

    def keys(at, indent):
        held = {}
        while at < len(lines) and depth(at) == indent:
            line = re.fullmatch(r" *([\w-]+):(?: ([\w./@-][\w ./@-]*))?", lines[at])
            assert line is not None and line[1] not in held, lines[at]
            at += 1
            held[line[1]] = line[2]
            if line[2] is None and at < len(lines) and depth(at) > indent:
                inside = items if lines[at].lstrip().startswith("- ") else keys
                held[line[1]], at = inside(at, depth(at))
        return held, at

    whole, end = keys(0, 0)
    assert end == len(lines)
    return whole


def test_the_sample_workflow_parses_and_runs_the_checks_on_every_pushed_branch():
    workflow = parsed(WORKFLOW)

    assert workflow["on"] == {"push": None}
    assert workflow["permissions"] == {"contents": "read"}
    steps = workflow["jobs"]["test"]["steps"]
    assert PINNED_ACTION.fullmatch(steps[0]["uses"])
    assert [step["run"] for step in steps[1:]] == ["npm ci --ignore-scripts", "npm test"]


def test_the_sample_dockerfile_is_pinned_and_gives_the_commit_and_runs_no_migration():
    lines = DOCKERFILE.splitlines()

    assert NPM_LAUNCH_IMAGE.endswith(lines[0].removeprefix("FROM "))
    assert "ARG SOURCE_COMMIT" in lines
    assert any(line.startswith("ENV SOURCE_COMMIT=$SOURCE_COMMIT ") for line in lines)
    assert "migrate" not in DOCKERFILE
    assert ".env" in IGNORED.splitlines()


def test_the_report_finds_what_the_samples_give(clone_of, run):
    files = {
        **ready_files(),
        "server.js": 'require("./sds-addresses.js");\n',
        "sds-addresses.js": CODE,
        "Dockerfile": DOCKERFILE,
        ".github/workflows/checks.yml": WORKFLOW,
    }

    left = questions_in(run(clone_of(files)).draft)

    assert not {"deploys.health_path", "deploys.running_commit_path", "creates.app.port"} & {*left}
