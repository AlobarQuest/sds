"""The readiness report on made-up apps: one ready, one with nothing, and ones SDS can't serve."""

import json
import os
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest

from sds.checks.result import Answer, Result
from sds.identity_and_secrets.outbound import Reply
from sds.instance import readiness_report
from sds.instance.readiness_report import DRAFT
from sds.members_and_directives.onboarding_file import (
    OnboardingFileError,
    checks_hold_secrets_from,
    creates_from,
    onboarding_from,
)
from sds.members_and_directives.update_readiness import LOCK_FILE_ITEM, WORKSPACES_ITEM
from sds.modules.github.reader import LOCK_FILE, MANIFEST
from sds.modules.health.answers import HealthAnswer
from sds.modules.https_redirect.reader import REDIRECT_CHECK
from sds.modules.running_commit.answers import Report
from sds.orchestrator.actors import Actor, ActorKind
from tests.instance.readiness.conftest import (
    ANSWERS,
    HOST,
    LOCK_TEXT,
    answered,
    git,
    questions_in,
)
from tests.instance.readiness.conftest import test_members_files as ready_files

WARDEN = Actor(ActorKind.WARDEN, "Made-up Warden")
NOW = datetime(2026, 12, 24, tzinfo=UTC)
MIGRATES = {
    MANIFEST: json.dumps(
        {
            "scripts": {"migrate": "a", "lint": "b", "test": "c"},
            "dependencies": {"pg": "8.0.0"},
        }
    ),
    LOCK_FILE: LOCK_TEXT.replace("/ms", "/pg"),
    "db/migrations/1.sql": "select 1;\n",
}


def link_out(file):
    """Moves the file out of the clone, and leaves a link to it."""
    outside = file.parents[1] / "outside"
    file.rename(outside)
    file.symlink_to(outside)


def onboarded(text):
    """What `sds-onboard` reads from the file, by its own readers."""
    entry = onboarding_from(text, "client-a", WARDEN, NOW)
    checks_hold_secrets_from(text)
    return entry, creates_from(text, entry, "change-manager", "change.example.test")


def test_a_ready_app_is_served_and_each_value_says_where_it_was_found(clone_of, run, app):
    ran = run(clone_of(ready_files()), f"https://{HOST}/")

    assert ran.code == 0
    assert ran.line["kind"] == "passed"
    assert ran.line["features"] == {
        "Update": "couldn't check",
        "Deploy": "couldn't check",
        "Backups": "couldn't check",
        "Migrations": "failed",
    }
    lines = ran.draft.splitlines()
    for value, where in {
        "npm = true": f"{MANIFEST} is at the repository's root",
        'commands = ["test"]': f"{MANIFEST}'s scripts",
        'branch = "main"': "the clone's default branch",
        "port = 3000": "Dockerfile, line 8",
        f'health_host = "{HOST}"': "the address this was run with",
        'health_path = "/health"': "server.js, line 18",
        'running_commit_path = "/running-commit"': "server.js, line 10",
    }.items():
        assert lines[lines.index(value) - 1].startswith(f"# Found: {where}")
    assert "# The app's checks: found in its workflows, test.yml." in lines
    assert "# The app is built from its Dockerfile, found at the repository's root." in lines
    assert app.asked == [(HOST, "/running-commit"), (HOST, "/health"), (HOST,)]


def test_an_app_with_nothing_ready_is_told_what_to_do_and_no_value_is_guessed(clone_of, run, app):
    ran = run(clone_of({}))

    assert ran.code == 2
    assert set(questions_in(ran.draft)) == set(ANSWERS) - {
        "migrations.path",
        "migrations.databases",
    }
    assert ran.line["questions"] == len(questions_in(ran.draft))
    assert "Missing: a Dockerfile at the default branch. **What to do:**" in ran.section("Deploy")
    assert "the clone holds no workflow" in ran.section("Update")
    assert ran.line["features"]["Backups"] == "couldn't check"
    assert app.asked == []


def test_every_thing_that_isnt_passed_says_what_to_do(clone_of, run):
    lines = [
        line
        for line in run(clone_of({})).report.splitlines()
        if line.startswith(("- Missing: ", "- Couldn't check: "))
    ]

    assert lines
    assert all(line.split("**What to do:** ")[1].strip() for line in lines)


@pytest.mark.parametrize(
    ("files", "why"),
    [
        ({LOCK_FILE: ""}, LOCK_FILE_ITEM),
        ({LOCK_FILE: '{"lockfileVersion": 1}'}, "the lock file's version isn't 2 or 3"),
        ({MANIFEST: '{"workspaces": ["a"]}'}, WORKSPACES_ITEM),
    ],
    ids=["no lock file", "an old lock file", "workspaces"],
)
def test_an_app_sds_cant_serve_is_told_so_first_with_the_reason(clone_of, run, files, why):
    given = {path: text for path, text in {**ready_files(), **files}.items() if text}

    ran = run(clone_of(given), HOST)

    assert ran.code == 2
    assert ran.line["kind"] == "failed"
    first = ran.report.split("\n## ")[0]
    assert "SDS can't serve this app as it is" in first
    assert why in first


@pytest.mark.parametrize(
    ("spoil", "answer", "why"),
    [
        (Path.unlink, "failed", f"Missing: {LOCK_FILE_ITEM}. **What to do:** Run npm install"),
        (
            lambda lock: lock.write_text("{"),
            "failed",
            "the lock file isn't one JSON object with each key named once. **What to do:** Change",
        ),
        (
            link_out,
            "couldn't check",
            f"Couldn't check: {LOCK_FILE_ITEM}: it isn't a plain file that can be read: OSError."
            " **What to do:** Have it be a plain file",
        ),
    ],
    ids=["no lock file", "malformed", "a link out"],
)
def test_migrations_arent_passed_without_a_lock_file_sds_can_use(clone_of, run, spoil, answer, why):
    clone = clone_of(MIGRATES)
    spoil(clone / LOCK_FILE)

    ran = run(clone)

    assert ran.line["features"]["Migrations"] == ran.line["kind"] == answer
    assert why in ran.section("Migrations")


NOT_LOCKED = (
    "a package-lock.json that SDS can read: the lock file has no entry for a direct dependency"
)


def test_a_lock_file_with_no_entry_for_a_dependency_fails_the_kind_update_and_migrations(
    clone_of, run
):
    ran = run(clone_of({**MIGRATES, LOCK_FILE: LOCK_TEXT}))

    assert ran.code == 2
    assert ran.line["kind"] == "failed"
    assert f"- {NOT_LOCKED}\n" in ran.report.split("\n## ")[0]
    for feature in ("Update", "Migrations"):
        assert ran.line["features"][feature] == "failed"
        told = f"- Missing: {NOT_LOCKED}. **What to do:** Run npm install"
        assert told in ran.section(feature)


def test_an_app_with_no_dependencies_and_a_good_lock_file_is_served(clone_of, run):
    manifest = json.dumps({"scripts": {"migrate": "a"}})

    ran = run(clone_of({**MIGRATES, MANIFEST: manifest, LOCK_FILE: LOCK_TEXT}))

    assert ran.code == 0
    assert ran.line["kind"] == ran.line["features"]["Migrations"] == "passed"
    assert LOCK_FILE not in ran.section("Update")


def test_a_version_locked_in_another_form_fails_update_alone(clone_of, run):
    lock = MIGRATES[LOCK_FILE].replace("2.0.0", "file:a")

    ran = run(clone_of({**MIGRATES, LOCK_FILE: lock}))

    assert ran.line["kind"] == ran.line["features"]["Migrations"] == "passed"
    assert ran.line["features"]["Update"] == "failed"
    assert f"a full version in {LOCK_FILE} for pg" in ran.section("Update")


def test_migrations_arent_passed_for_an_app_with_workspaces(clone_of, run):
    manifest = json.dumps({**json.loads(MIGRATES[MANIFEST]), "workspaces": ["a"]})

    ran = run(clone_of({**MIGRATES, MANIFEST: manifest}))

    assert ran.line["features"]["Migrations"] == "failed"
    assert WORKSPACES_ITEM in ran.section("Migrations")


def test_an_update_that_fails_for_another_reason_leaves_migrations_as_they_are(clone_of, run):
    manifest = MIGRATES[MANIFEST].replace('"8.0.0"', '"latest"')

    ran = run(clone_of({**MIGRATES, MANIFEST: manifest}))

    assert ran.line["kind"] == "passed"
    assert ran.line["features"]["Update"] == "failed"
    assert "the clone holds no workflow" in ran.section("Update")
    assert ran.line["features"]["Migrations"] == "passed"


def test_a_dependency_sds_cant_update_doesnt_make_the_app_one_sds_cant_serve(clone_of, run):
    manifest = ready_files()[MANIFEST].replace('"2.0.0"', '"latest"')

    ran = run(clone_of({**ready_files(), MANIFEST: manifest}), HOST)

    assert ran.code == 0
    assert ran.line["features"]["Update"] == "failed"
    assert "a full version" in ran.section("Update")


@pytest.mark.parametrize(
    ("files", "address"),
    [(ready_files(), HOST), (MIGRATES, None), ({}, None)],
    ids=["ready", "migrates", "nothing"],
)
def test_the_finished_draft_is_onboardings_entry_as_it_is(clone_of, run, files, address):
    answers = {**ANSWERS, "databases": '["database-resource-1"]'}

    entry, creates = onboarded(answered(run(clone_of(files), address).draft, answers))

    assert (entry.owner, entry.repository) == ("example-owner", "example-app")
    assert entry.npm is (files != {})
    assert entry.deploys is not None and creates.app is not None
    assert entry.deploys.health_path == "/health"
    assert (creates.app.branch, creates.app.port) == ("main", 3000)
    if files is MIGRATES:
        assert entry.commands == ("test", "lint")
        assert entry.migrations is not None
        assert (entry.migrations.command, entry.migrations.path) == ("migrate", "db/migrations")


@pytest.mark.parametrize("left", sorted(ANSWERS))
def test_a_draft_with_one_question_left_is_refused(clone_of, run, left):
    files = {MANIFEST: '{"scripts": {"migrate": "a"}}', LOCK_FILE: LOCK_TEXT}
    draft = run(clone_of(files)).draft
    answers = {**ANSWERS, "databases": '["database-resource-1"]'}
    onboarded(answered(draft, answers))

    with pytest.raises(OnboardingFileError):
        onboarded(answered(draft, {key: each for key, each in answers.items() if key != left}))


def test_npms_manifest_that_cant_be_read_leaves_what_it_says_as_questions(clone_of, run):
    ran = run(clone_of({**ready_files(), MANIFEST: "{"}), HOST)

    assert {"commands", "migrations"} <= set(questions_in(ran.draft))
    assert ran.line["features"]["Migrations"] == "couldn't check"
    answers = {**ANSWERS, "commands": "[]", "databases": '["database-resource-1"]'}
    with pytest.raises(OnboardingFileError):
        onboarded(answered(ran.draft, answers))
    migrations = '{ command = "migrate", path = "a", databases = ["database-resource-1"] }'
    entry, _ = onboarded(answered(ran.draft, {**answers, "migrations": migrations}))
    assert entry.migrations is not None


def test_signs_of_a_database_are_named_and_its_name_is_still_a_question(clone_of, run):
    ran = run(clone_of({**MIGRATES, "a.js": "process.env.DATABASE_URL"}))

    assert "It may use one: it names pg, DATABASE_URL." in ran.draft
    assert "databases" in questions_in(ran.draft)
    assert ran.line["features"]["Migrations"] == "passed"


@pytest.mark.parametrize(
    "files",
    [
        {"a.js": 'get("/health"); get("/api/health")', "Dockerfile": "FROM a\nEXPOSE 1 2\n"},
        {"a.test.js": 'get("/health")', "test/b.js": 'get("/health")', "Dockerfile": "EXPOSE $P"},
        {"a.js": "// answers /health", "Dockerfile": "FROM a\nEXPOSE 3000\n  FROM b\n"},
        {"node_modules/a/b.js": 'get("/health")', "Dockerfile": "FROM a\nEXPOSE 99999\n"},
    ],
    ids=["more than one", "only in tests", "not as a path", "not the app's"],
)
def test_a_value_that_isnt_plainly_there_is_a_question(clone_of, run, files):
    questions = questions_in(run(clone_of(files)).draft)

    assert {"deploys.health_path", "creates.app.port"} <= set(questions)


def test_a_long_line_in_the_dockerfile_is_read_quickly(clone_of, run):
    clone = clone_of({"Dockerfile": f"FROM a\nEXPOSE 3000{' ' * 100_000}3000\n"})

    started = time.process_time()
    ran = run(clone)

    assert time.process_time() - started < 3
    assert "port = 3000" in ran.draft.splitlines()


def test_the_test_script_npm_writes_is_no_command(clone_of, run):
    manifest = {"scripts": {"test": 'echo "Error: no test specified" && exit 1'}}

    assert "commands = []" in run(clone_of({MANIFEST: json.dumps(manifest)})).draft


def test_an_address_that_answers_as_it_shouldnt_is_failed(clone_of, run, app):
    app.answers_health = HealthAnswer(Answer.FAILED, reason="the app answered 404, not 200")
    app.redirect = Result(REDIRECT_CHECK, Answer.FAILED, "plain HTTP answered 200")

    ran = run(clone_of(ready_files()), HOST)

    assert ran.line["features"]["Deploy"] == "failed"
    assert "a health address that answers 200" in ran.section("Deploy")
    assert "with plain HTTP redirected to it" in ran.section("Deploy")


def test_an_address_whose_path_isnt_known_is_never_asked(clone_of, run, app):
    ran = run(clone_of({}), HOST)

    assert app.asked == [(HOST,)]
    [line] = [each for each in ran.section("Deploy").splitlines() if "the app's health:" in each]
    assert "the app's files don't say its path" in line
    assert "**What to do:** Put its path in the draft" in line


def everything_in(folder):
    return {
        path.relative_to(folder): (
            path.lstat().st_mode,
            path.lstat().st_mtime_ns,
            None if path.is_dir() else path.read_bytes(),
        )
        for path in folder.rglob("*")
    }


def test_the_clone_is_unchanged_and_nothing_in_it_is_run(clone_of, run, tmp_path, monkeypatch):
    marker = tmp_path / "ran"
    runs = f"touch {marker}"
    scripts = {each: runs for each in ("test", "preinstall", "postinstall", "migrate")}
    files = {
        MANIFEST: json.dumps({"scripts": scripts}),
        LOCK_FILE: LOCK_TEXT,
        "server.js": f"require('child_process').execSync('{runs}')",
    }
    clone = clone_of(files)
    # A program that git would run, on any command that looks at the clone's files.
    git("config", "core.fsmonitor", runs, at=clone)
    before = everything_in(clone)

    def refused(*_, **__):
        raise AssertionError("the report started a program")

    monkeypatch.setattr(subprocess, "Popen", refused)
    for name in ("system", "posix_spawn", "fork", "execv"):
        monkeypatch.setattr(os, name, refused)
    ran = run(clone, HOST)

    assert ran.code == 0
    assert everything_in(clone) == before
    assert not marker.exists()


def test_nothing_is_written_in_the_clone_or_over_a_file_thats_there(clone_of, run, tmp_path):
    clone = clone_of(ready_files())
    before = everything_in(clone)
    kept = tmp_path / "kept"
    kept.mkdir()
    (kept / DRAFT).write_text("answered")

    assert run(clone, out=clone / "out").code == 2
    assert run(clone, out=kept).code == 2
    assert everything_in(clone) == before
    assert (kept / DRAFT).read_text() == "answered"


def test_the_apps_address_is_read_by_the_instances_guard_with_no_redirect_followed(monkeypatch):
    asked = []

    def sender(method, url, headers, body, timeout, *cap):
        asked.append((method, url, timeout))
        return Reply(302, b"", "https://other.example.test/")

    monkeypatch.setattr(readiness_report, "https_sender", lambda: sender)
    reads = readiness_report.the_apps_reads()

    assert reads.running_commit(HOST, "/commit").answer is Report.COULDNT_CHECK
    assert reads.health(HOST, "/health").answer is Answer.FAILED
    assert asked == [("GET", f"https://{HOST}{path}", 10.0) for path in ("/commit", "/health")]
