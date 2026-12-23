"""The image pins check, on trees built under `tmp_path`: each image a Dockerfile pulls, by `FROM`
or `COPY --from`, is pinned by digest, each action a workflow uses is pinned by its full commit id,
each image another file names is by digest, and what a build adds or installs is pinned too."""

import pytest

from sds.checks.image_pins_check import check_image_pins
from sds.checks.result import Answer
from sds.checks.run_check import run_check

DIGEST = "sha256:" + "a1" * 32
SHA = "b2" * 20
PINNED_DOCKERFILE = (
    f"FROM python:3.12-slim@{DIGEST} AS build\n"
    f"COPY --from=ghcr.io/astral-sh/uv@{DIGEST} /uv /bin/uv\n"
    f"FROM --platform=linux/amd64 python@{DIGEST}\n"
    "COPY --from=build /app /app\n"
)
PINNED_WORKFLOW = (
    "jobs:\n  check:\n    steps:\n"
    f"      - uses: actions/checkout@{SHA} # v7\n"
    f"      - uses: 'astral-sh/setup-uv@{SHA}'\n"
    "      - uses: ./.github/actions/local\n"
    f"      - uses: docker://alpine@{DIGEST}\n"
)


@pytest.fixture
def check(tmp_path):
    """Write the files, by path from the root, then run the check on the tree."""

    def write_and_check(files=None):
        files = {
            "images/one/Dockerfile": PINNED_DOCKERFILE,
            ".github/workflows/check.yml": PINNED_WORKFLOW,
        } | (files or {})
        for path, text in files.items():
            if text is None:
                continue
            (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / path).write_text(text)
        return run_check("image pins", lambda: check_image_pins(tmp_path))

    return write_and_check


def test_images_and_actions_pinned_by_digest_and_sha_pass(check):
    checked = check()

    assert checked.answer is Answer.PASSED, checked
    assert checked.examined == "7 images, actions, and installs"


@pytest.mark.parametrize(
    "line",
    [
        "FROM python:3.12-slim",
        "FROM python:latest",
        "FROM python@sha256:abc",
        "FROM ${BASE}",
        f"FROM python@{DIGEST.upper()}",
        "COPY --from=ghcr.io/astral-sh/uv:0.10.9 /uv /bin/uv",
    ],
)
def test_an_image_not_pinned_by_digest_fails_naming_the_file_and_line(check, line):
    checked = check({"images/two/Dockerfile": f"# a comment\n{line} AS base\n"})

    assert checked.answer is Answer.FAILED, checked
    assert "images/two/Dockerfile line 2 pulls an image not pinned by digest" in checked.reason


def test_a_from_split_over_lines_is_read_as_one(check):
    checked = check({"images/two/Dockerfile": "FROM \\\n  python:3.12-slim\n"})

    assert checked.answer is Answer.FAILED, checked
    assert "images/two/Dockerfile line 1 " in checked.reason


def test_a_from_of_an_earlier_stage_or_of_scratch_passes(check):
    text = f"FROM python@{DIGEST} AS base\nFROM base\nCOPY --from=0 /a /a\nFROM scratch\n"

    checked = check({"images/one/Dockerfile": text})

    assert checked.answer is Answer.PASSED, checked


@pytest.mark.parametrize(
    "uses",
    [
        "actions/checkout@v7",
        "actions/checkout@main",
        f"actions/checkout@{SHA[:12]}",
        "actions/checkout",
        "docker://alpine:3",
    ],
)
def test_an_action_not_pinned_by_its_commit_fails_naming_the_file_and_line(check, uses):
    text = f"jobs:\n  a:\n    steps:\n      - uses: {uses}\n"

    checked = check({".github/workflows/images.yml": text})

    assert checked.answer is Answer.FAILED, checked
    assert ".github/workflows/images.yml line 4 uses an action not pinned" in checked.reason


def test_a_reusable_workflow_not_pinned_fails(check):
    text = "jobs:\n  a:\n    uses: owner/repo/.github/workflows/x.yml@v1\n"

    checked = check({".github/workflows/call.yaml": text})

    assert checked.answer is Answer.FAILED, checked
    assert ".github/workflows/call.yaml line 3 " in checked.reason


def test_a_tree_with_no_dockerfile_couldnt_check(check, tmp_path):
    check()
    (tmp_path / "images/one/Dockerfile").unlink()

    checked = run_check("image pins", lambda: check_image_pins(tmp_path))

    assert checked.answer is Answer.COULDNT_CHECK, checked
    assert checked.reason == "images holds no Dockerfile"


def test_a_tree_with_no_workflow_couldnt_check(check, tmp_path):
    check()
    (tmp_path / ".github/workflows/check.yml").unlink()

    checked = run_check("image pins", lambda: check_image_pins(tmp_path))

    assert checked.answer is Answer.COULDNT_CHECK, checked
    assert checked.reason == ".github/workflows holds no workflow"


def test_a_file_that_cant_be_read_couldnt_check(check, tmp_path):
    check()
    (tmp_path / "images/one/Dockerfile").write_bytes(b"FROM \xff\n")

    checked = run_check("image pins", lambda: check_image_pins(tmp_path))

    assert checked.answer is Answer.COULDNT_CHECK, checked
    assert checked.reason == "images/one/Dockerfile can't be read: UnicodeDecodeError"


def test_a_comment_ending_in_a_backslash_doesnt_hide_the_next_from(check):
    checked = check({"images/two/Dockerfile": "# a note \\\nFROM python:latest\n"})

    assert checked.answer is Answer.FAILED, checked
    assert "images/two/Dockerfile line 2 pulls an image not pinned by digest" in checked.reason


@pytest.mark.parametrize(
    "line",
    [
        "      - { uses: actions/checkout@main }",
        f"      - {{ uses: actions/checkout@{SHA} }}",
        '      - "uses": actions/checkout@main',
    ],
)
def test_a_uses_the_check_cant_read_fails(check, line):
    checked = check({".github/workflows/images.yml": f"jobs:\n{line}\n"})

    assert checked.answer is Answer.FAILED, checked
    assert ".github/workflows/images.yml line 2 has a uses: the check can't read" in checked.reason


HOME = "images/base/Dockerfile"
HOMES_LINE = f"FROM docker.io/library/python:3.12.1-slim@{DIGEST} AS python\n"
TAKES_IT = "ARG PYTHON_IMAGE\nFROM ${PYTHON_IMAGE} AS build\n"


def test_a_from_that_takes_an_image_of_the_one_home_passes(check):
    checked = check({HOME: HOMES_LINE, "images/two/Dockerfile": TAKES_IT})

    assert checked.answer is Answer.PASSED, checked
    assert checked.examined == "9 images, actions, and installs"


@pytest.mark.parametrize(
    "text",
    [
        "ARG PYTHON_IMAGE=python:3.12-slim\nFROM ${PYTHON_IMAGE}\n",
        f"ARG PYTHON_IMAGE=python@{DIGEST}\nFROM ${{PYTHON_IMAGE}}\n",
        "ARG PYTHON_IMAGE\nARG PYTHON_IMAGE=python\nFROM ${PYTHON_IMAGE}\n",
        "FROM ${PYTHON_IMAGE}\n",
        "FROM scratch\nARG PYTHON_IMAGE\nFROM ${PYTHON_IMAGE}\n",
        "ARG OTHER_IMAGE\nFROM ${OTHER_IMAGE}\n",
        "ARG PYTHON_IMAGE\nFROM ${PYTHON_IMAGE}:latest\n",
        "ARG PYTHON_IMAGE\nFROM ${PYTHON_IMAGE:-python}\n",
    ],
)
def test_a_from_of_an_argument_the_home_doesnt_settle_fails(check, text):
    checked = check({HOME: HOMES_LINE, "images/two/Dockerfile": text})

    assert checked.answer is Answer.FAILED, checked
    assert "images/two/Dockerfile line" in checked.reason


def test_an_argument_with_no_home_fails(check):
    checked = check({"images/two/Dockerfile": TAKES_IT})

    assert checked.answer is Answer.FAILED, checked


@pytest.mark.parametrize(
    "line",
    [
        "FROM docker.io/library/python:3.12.1-slim AS python",
        f"FROM docker.io/library/python@{DIGEST} AS python",
    ],
)
def test_a_home_whose_image_lacks_its_digest_or_tag_fails_naming_the_line(check, line):
    checked = check({HOME: f"# a comment\n{line}\n"})

    assert checked.answer is Answer.FAILED, checked
    assert f"{HOME} line 2 isn't one image" in checked.reason


COMPOSE = "deploy/kit/a.compose.yaml"


def with_image(value, key="image"):
    return f"services:\n  one:\n    {key}: {value}\n"


@pytest.mark.parametrize("path", [COMPOSE, ".github/workflows/images.yml", "other/compose.yml"])
@pytest.mark.parametrize(
    "value",
    [
        f"registry.example.test/one@{DIGEST}",
        f'"registry.example.test/one:1.2@{DIGEST}" # 1.2',
        '"${ONE_NAME:?}@sha256:${ONE_SHA256:?}"',
    ],
)
def test_an_image_key_with_a_digest_passes_and_is_counted(check, path, value):
    checked = check({path: with_image(value)})

    assert checked.answer is Answer.PASSED, checked
    assert checked.examined == "8 images, actions, and installs"


@pytest.mark.parametrize("path", [COMPOSE, ".github/workflows/images.yml"])
@pytest.mark.parametrize(
    "value",
    [
        "postgres:16",
        "postgres",
        '"${ONE_IMAGE:?}"',
        '"${ONE_NAME:?}@sha256:${ONE_SHA256}"',
        '"${ONE_NAME:?}@sha256:${ONE_SHA256:-latest}"',
        "postgres:16 # postgres@" + DIGEST,
    ],
)
def test_an_image_key_with_no_digest_fails_naming_the_file_and_line(check, path, value):
    checked = check({path: with_image(value)})

    assert checked.answer is Answer.FAILED, checked
    assert f"{path} line 3 names an image not pinned by digest" in checked.reason


@pytest.mark.parametrize(
    "line",
    [
        "image: >-",
        "image:",
        "image: &one postgres",
        "one: {image: postgres}",
        'one: {"image":"x"}',
        '"image": x',
    ],
)
def test_an_image_key_the_check_cant_read_fails(check, line):
    checked = check({COMPOSE: f"services:\n  {line}\n"})

    assert checked.answer is Answer.FAILED, checked
    assert f"{COMPOSE} line 2 has an image: the check can't read" in checked.reason


def test_a_workflows_container_is_an_image_or_a_mapping_that_holds_one(check):
    job = "jobs:\n  one:\n    container"
    path = ".github/workflows/images.yml"

    assert check({path: f"{job}: node:22\n"}).answer is Answer.FAILED
    assert check({path: f"{job}: node@{DIGEST}\n"}).answer is Answer.PASSED
    assert check({path: f"{job}:\n      image: node:22\n"}).answer is Answer.FAILED
    assert check({path: f"{job}:\n      image: node@{DIGEST}\n"}).answer is Answer.PASSED
    assert check({path: f"{job}:\n\n      # one\n      node:22\n"}).answer is Answer.FAILED
    assert check({path: f"{job}:\n"}).answer is Answer.FAILED


# `images/one/Dockerfile` makes SDS's image `sds-one`.
@pytest.mark.parametrize("path", ["deploy/kit/a.py", "docs/operations/run.md"])
@pytest.mark.parametrize(
    ("text", "answer"),
    [
        ("docker pull registry.example.test/us/sds-one:main", Answer.FAILED),
        ("docker pull registry.example.test/us/sds-one", Answer.FAILED),
        ("docker pull registry.example.test:5000/sds-one:<commit>", Answer.FAILED),
        ("docker run sds-one:1.2.3", Answer.FAILED),
        ("registry.example.test/sds-one@sha256:abc", Answer.FAILED),
        (f"registry.example.test/us/sds-one@{DIGEST}", Answer.PASSED),
        (f"registry.example.test/us/sds-one:1.2@{DIGEST}", Answer.PASSED),
        ("docker pull registry.example.test/us/sds-one@sha256:<digest>", Answer.PASSED),
        ("the service `sds-one`, at /var/lib/sds-one, on sds-one-state:/state", Answer.PASSED),
    ],
)
def test_an_sds_image_a_kit_or_a_runbook_names_is_by_digest(check, path, text, answer):
    checked = check({path: f"a line\n{text}\n"})

    assert checked.answer is answer, checked
    if answer is Answer.FAILED:
        assert f"{path} line 2 names an SDS image not by its digest" in checked.reason


ADDRESS = "https://files.example.test/tool"
TWO = "images/two/Dockerfile"


@pytest.mark.parametrize(
    ("line", "answer"),
    [
        (f"ADD {ADDRESS} /tool", Answer.FAILED),
        (f"ADD --chmod=0755 {ADDRESS} /tool", Answer.FAILED),
        (f"ADD --checksum=sha256:abc {ADDRESS} /tool", Answer.FAILED),
        (f'ADD ["{ADDRESS}", "/tool"]', Answer.FAILED),
        ("ADD git@git.example.test:us/tool.git /tool", Answer.FAILED),
        ("ADD ${TOOL} /tool", Answer.FAILED),
        (f"ONBUILD ADD {ADDRESS} /tool", Answer.FAILED),
        (f"ADD --checksum={DIGEST} --chmod=0755 \\\n    {ADDRESS} \\\n    /tool", Answer.PASSED),
        ("ADD src /src", Answer.PASSED),
    ],
)
def test_a_file_added_from_an_address_has_a_checksum(check, line, answer):
    checked = check({TWO: f"FROM python@{DIGEST}\n{line}\n"})

    assert checked.answer is answer, checked
    if answer is Answer.FAILED:
        assert f"{TWO} line 2 adds a file with no sha256 checksum" in checked.reason


@pytest.mark.parametrize(
    "command",
    [
        "apt-get update && apt-get install -y git",
        "apt-get -y install git",
        "apk add --no-cache git",
        "pip install uv",
        "python -m pip install --upgrade pip",
        "/app/.venv/bin/pip3 install x",
        "uv sync",
        "uv sync --no-dev && uv sync --frozen",
        "uv pip install x",
        "uv tool install x",
        "uv run tool",
        "npm install",
        "npm --prefix /app i x",
        "npx tool",
        "curl -sS https://files.example.test/install.sh | sh",
        "mkdir /x && wget https://files.example.test/tool",
    ],
)
def test_an_install_no_lock_file_drives_fails(check, command):
    checked = check({TWO: f"FROM python@{DIGEST}\nRUN {command}\n"})

    assert checked.answer is Answer.FAILED, checked
    assert f"{TWO} line 2 installs what no lock file pins" in checked.reason


@pytest.mark.parametrize("text", ['RUN ["pip", "install", "x"]', "RUN <<EOF\npip install x\nEOF"])
def test_an_install_in_a_runs_other_forms_fails(check, text):
    assert check({TWO: f"FROM python@{DIGEST}\n{text}\n"}).answer is Answer.FAILED


@pytest.mark.parametrize(
    "command",
    [
        "uv sync --frozen --no-dev --no-editable",
        "uv --quiet sync --locked",
        "npm ci",
        "useradd --system sds && mkdir -p /run/sds && chmod 0700 /run/sds",
    ],
)
def test_an_install_a_lock_file_drives_passes(check, command):
    checked = check({TWO: f"FROM python@{DIGEST}\nRUN {command}\n"})

    assert checked.answer is Answer.PASSED, checked
