"""Rule 30: the app's files and its address are checked before anything in them is used."""

import os
import shutil

import pytest

from sds.checks.result import Answer
from sds.modules.github.reader import LOCK_FILE, MANIFEST
from sds.modules.github.whole_file import LARGEST_FILE
from sds.modules.health.answers import HealthAnswer
from sds.modules.running_commit.answers import Report, RunningCommitAnswer
from tests.instance.readiness.conftest import HOST, LOCK_TEXT, MANIFEST_TEXT, questions_in
from tests.instance.readiness.conftest import test_members_files as ready_files

SERVED = "SDS serves this kind of app"


def replaced(path, how):
    """The file at `path`, made into something SDS can't use as it is."""
    match how:
        case "malformed":
            path.write_text('{"dependencies": [')
        case "nested":
            path.write_text("[" * 200_000)
        case "too large":
            path.write_text(" " * (LARGEST_FILE + 1))
        case "not text":
            path.write_bytes(b"\xff\xfe\x00")
        case "a link out":
            outside = path.parents[1] / "outside"
            shutil.move(path, outside)
            path.symlink_to(outside)
        case "a folder":
            path.unlink()
            path.mkdir()
        case "a pipe":
            path.unlink()
            os.mkfifo(path)
        case "unreadable":
            path.unlink()
            path.symlink_to(path)


HOWS = [
    "malformed",
    "nested",
    "too large",
    "not text",
    "a link out",
    "a folder",
    "a pipe",
    "unreadable",
]


@pytest.mark.parametrize("name", [MANIFEST, LOCK_FILE])
@pytest.mark.parametrize("how", HOWS)
def test_rule_30_npms_files_that_cant_be_used_never_pass(clone_of, run, name, how):
    clone = clone_of(ready_files())
    replaced(clone / name, how)

    ran = run(clone, HOST)

    assert ran.code in (2, 3)
    assert ran.line["kind"] != "passed"
    assert SERVED not in ran.report
    assert ran.line["features"]["Update"] != "passed"


@pytest.mark.parametrize("how", ["a link out", "a folder", "a pipe", "unreadable"])
def test_rule_30_a_dockerfile_that_isnt_a_plain_file_couldnt_be_checked(clone_of, run, how):
    clone = clone_of(ready_files())
    replaced(clone / "Dockerfile", how)

    ran = run(clone, HOST)

    assert "Couldn't check: a Dockerfile at the default branch" in ran.section("Deploy")
    assert "Add a Dockerfile" not in ran.section("Deploy")
    assert "creates.app.port" in questions_in(ran.draft)


def test_rule_30_a_linked_folder_is_never_followed(clone_of, run, tmp_path):
    clone = clone_of({MANIFEST: MANIFEST_TEXT, LOCK_FILE: LOCK_TEXT})
    outside = tmp_path / "outside"
    (outside / "workflows").mkdir(parents=True)
    (outside / "workflows/a.yml").write_text("${{ secrets.OUTSIDE }}")
    (outside / "server.js").write_text('get("/health")')
    (clone / ".github").symlink_to(outside)
    (clone / "src").symlink_to(outside)

    ran = run(clone)

    assert "OUTSIDE" not in ran.draft
    assert "deploys.health_path" in questions_in(ran.draft)
    assert "couldn't be read" in ran.section("Update")


def test_rule_30_a_files_name_or_text_cant_add_a_line_to_the_draft(clone_of, run):
    ran = run(clone_of({'a\nmember = "x"\n.js': 'get("/health")', "b.js": 'get("/x\n/commit")'}))

    assert 'member = ["?"]' in ran.draft.splitlines()
    assert 'member = "x"' not in ran.draft
    assert "deploys.running_commit_path" in questions_in(ran.draft)


def test_rule_30_an_env_file_that_isnt_read_is_said_so(clone_of, run):
    clone = clone_of({".env": "A=1\n"})
    replaced(clone / ".env", "a link out")

    report = run(clone).report

    assert "`A`" not in report
    assert "Some of the app's files couldn't be read" in report


def test_rule_30_an_address_that_doesnt_answer_couldnt_be_checked(clone_of, run, app):
    why = "the request got no answer: TimeoutError"
    app.commit = RunningCommitAnswer(Report.COULDNT_CHECK, reason=why)
    app.answers_health = HealthAnswer(Answer.COULDNT_CHECK, reason=why)

    ran = run(clone_of(ready_files()), HOST)

    assert ran.line["features"]["Deploy"] == "couldn't check"
    assert f"Couldn't check: the app's running commit: {why}" in ran.section("Deploy")
    assert f"Couldn't check: the app's health: {why}" in ran.section("Deploy")


@pytest.mark.parametrize(
    "address",
    [
        "http://app.example.test",
        "localhost",
        "app.example.test:8443",
        "app.example.test/a",
        "",
        "A.b",
        f"{'a' * 64}.example.test",
        f"{'a.' * 126}test",
    ],
)
def test_rule_30_an_address_of_another_shape_is_refused_and_nothing_is_read(
    clone_of, run, app, address
):
    ran = run(clone_of(ready_files()), address)

    assert ran.code == 2
    assert app.asked == []
    assert not ran.out.exists()


def test_rule_30_an_address_with_the_longest_part_a_host_can_have_is_read(clone_of, run, app):
    host = f"{'a' * 63}.example.test"

    assert run(clone_of(ready_files()), host).code == 0
    assert (host,) in app.asked


@pytest.mark.parametrize(
    "how",
    [
        "no folder",
        "no .git",
        "another branch",
        "a commit ahead",
        "no head",
        "a link to itself",
    ],
)
def test_rule_30_a_folder_that_isnt_a_clone_at_its_default_branch_is_refused(clone_of, run, how):
    clone = clone_of(ready_files())
    match how:
        case "no folder":
            shutil.rmtree(clone)
        case "a link to itself":
            shutil.rmtree(clone)
            clone.symlink_to(clone)
        case "no .git":
            shutil.rmtree(clone / ".git")
        case "another branch":
            (clone / ".git/HEAD").write_text("ref: refs/heads/other\n")
        case "a commit ahead":
            (clone / ".git/refs/heads/main").write_text("b" * 40)
        case "no head":
            (clone / ".git/refs/remotes/origin/HEAD").unlink()

    ran = run(clone)

    assert ran.code == 2
    assert not ran.out.exists()
