# sds

SDS: everything an instance runs. The Python code is `sds`, with one area for each of the model's
seven stages, its modules, its six foundations, Change Manager, and the landlord. No other area may
import the landlord's, because its code never ships in an instance.

The model is the `MODEL-FOR-AGENTS.md` file in the sds-hq repository (`plan/MODEL-FOR-AGENTS.md`).
It's the authority on what each area is for, and on every rule and word used here.

## Layout

- `src/sds/<area>/` holds an area's code. The docstring in its `__init__.py` is the area's
  statement: its name, what it takes in, and what it gives out.
- `tests/<area>/` holds the area's tests, and is part of the area.
- `src/sds/checks/areas.py` is the one home for the list of areas.
- `tests/end_to_end/` holds the tests that start every part together, and `tests/fakes/` the fakes
  they share with an area's tests.
- `images/<name>/Dockerfile` builds an image (below), and `deploy/<kit>/` holds a deploy kit's
  scripts and examples: `deploy/server/` puts SDS on a server (`docs/operations/server-run.md`) and says
  where a client's onboarding stands (`docs/operations/onboard-a-client.md`), and
  `deploy/dev/` checks the dev Coolify run (`docs/operations/dev-coolify-run.md`). A kit's Python is linted and formatted with the areas',
  and its tests sit in an area's tests.

## Commands

You need uv, Python 3.12 or later, git, make, and a PostgreSQL 16 server, the version CI runs, that
the tests can reach. `SDS_TEST_DATABASE` holds its address:

```sh
docker run --detach --name sds-test --publish 127.0.0.1:5432:5432 \
  --env POSTGRES_HOST_AUTH_METHOD=trust --env POSTGRES_DB=sds_test postgres:16
export SDS_TEST_DATABASE=postgresql://postgres@127.0.0.1:5432/sds_test
```

- The database is named `sds_test`, or starts with `sds_test_`. The tests refuse any other.
- The address names a host and a user that can create roles and databases. Each run makes its own,
  and drops them when it ends.
- The server lets the roles that the tests make sign in without a password, as `trust` does. Use one
  that's only for tests, and that only this machine can reach.
- The user is a superuser, as the one above is. A test of a password makes the group
  `sds_test_password_roles`, and writes two rules to the server's `pg_hba.conf` that ask it for one.
  Both stay there for the next run.
- When the variable is missing, the tests check answers couldn't check, and runs no test.
- `SDS_TESTS_SIDE_BY_SIDE` is optional: the number of parts, 1 to 16, that `make check` runs the
  tests in at the same time. Unset, it's 1. Each part is a pytest process of its own, so more parts
  take less time and more memory.

| Command | What it does |
|---|---|
| `uv sync --frozen` | Creates `.venv` with the tools that `uv.lock` pins |
| `make check` | Runs lint, format, types, suppressions, tests, rule tests, areas, words, secrets, secret files, pins, image pins, uv version, release list, exception text, secret names, and client names, prints one answer for each, and counts the recorded failures |
| `make fix` | Applies Ruff's fixes and formatting |

## What `make check` answers

Each check answers passed, failed, or couldn't check. The last line is the combined answer: any
failed gives failed; otherwise any couldn't check gives couldn't check.

The command that `make check` runs exits 0 for passed, 1 for failed, and 3 for couldn't check. Make
doesn't pass that code on: `make` exits 0 only when every answer is passed, and prints the code on
its own `Error` line otherwise.

A test that's skipped, filtered out, or marked as an expected failure isn't a pass. The tests take
a few minutes, because `tests/checks/test_make_check.py` runs the real `make check` in copies of
this tree. Each copy leaves out that one file, and is a git repository of one commit, so that the
secrets check has a history to read. One proof runs it over the whole copy. The others
run it in a copy that also leaves out the areas' tests, `tests/checks/` among them. That copy keeps
each file that the list of word exceptions or of recorded failures names, and the few test files
that a proof relies on, so the proofs' time doesn't grow with the tests. It also keeps each
`conftest.py` in those files' areas, each one above a kept file, and each one a kept file imports,
so a listed test's fixtures are there. A `conftest.py` that loads another by its path, as
`tests/instance/web/conftest.py` does, isn't followed: a listed test in that area can't run in the
copy. A proof whose `types`
answer doesn't depend on real pyright may put a stand-in that passes every file at the copy's
`.venv/bin/pyright`; every other proof, and the clean tree's, runs real pyright.

The tests line says how many tests were collected and how many passed. A test that was collected and
didn't run gives couldn't check, and one that ran in two parts gives failed. After it, `make check`
prints `recorded failures: n failed` on its own line, and then one indented line for each recorded
failure, naming the test and what fixes it. When the tests ran and didn't pass, it then prints
`why the tests didn't pass: n`, and one indented line for each reason, such as a test that failed.
Both are left out when the check stops before it has a report to judge, as when the list can't be
read.

The lint, format, and types checks run Ruff and Pyright with the root `pyproject.toml` named as
their configuration. The suppressions check fails on anything that turns them off elsewhere: a
comment that either tool takes as an instruction, such as Ruff's `noqa` or a type checker's
`ignore`, in any Python file; a `ruff.toml`, `.ruff.toml`, `pyrightconfig.json`, or second
`pyproject.toml` anywhere; and a configuration file that the root one names to extend. A finding
names the file, and a comment's line. It gives couldn't check when a Python file or the root
`pyproject.toml` can't be read.

- `src/sds/checks/suppressions_check.py` says what it reads.

The rule tests check fails when a rule of the model, 1 to 37, or a house rule has neither a test
nor an entry on the list of rules with no test yet (below).

The words check examines each file's text, whatever its kind, and each file and directory name. It
fails on a word in the model's "Don't use these words" table: the whole word, in any case, with its
plural, and as a part of an identifier. A file that isn't UTF-8 text gives couldn't check.
A word that the table lists in one sense fails in every sense. Other forms, such as a verb's "-ed"
and "-ing" forms, aren't examined.

- `src/sds/checks/word_list.json` is a generated copy of that table. To write it again, run
  `.venv/bin/python -m sds.checks.word_list_generator <path to MODEL-FOR-AGENTS.md>` from the root
  of this repository. The model has to match its latest commit.
- `src/sds/checks/word_exceptions.toml` is the one list of exceptions. Write each value in double
  quotes, on its key's line. An entry that excuses nothing fails. An entry has one of two shapes:
  - An `[[exception]]` has a `file`, the exact `phrase`, and the `reason` a tool requires it. It
    excuses the phrase in that one file. Use it for a word that one file needs.
  - An `[[assigned_name]]` has a `folder`, a `name` that's a Python identifier, and the `reason`.
    It excuses the name where a line starts by assigning it with no annotation (`name = ...`), in
    each file directly in that folder, and nowhere else. Use it for a variable that a tool reads
    from every file in a folder, such as the two that Alembic requires in each migration. A new
    file there then needs no entry.
- `src/sds/checks/words_check.py` says what is left out, and why.

The secrets check fails on the shape of a secret, such as a private key or an access token, in
the tree or its git history. It reads every file that git tracks or would track, the staged
version of each file that differs from the tree, and every version of a file and every commit
message reachable from `HEAD`. A finding names the file, the commit for the history, and the
shape's kind, never the matched text. A secret's shape in any message, even in a path, is replaced
by its kind. It gives couldn't check when the tree isn't the top of a git repository, git can't be
read, the history is shallow, or a file can't be read.

- `src/sds/checks/secret_shapes.py` is the one list of shapes, copied from security-standards'
  scanner. It says from which commit.
- A tracked file that's been deleted from the tree is left to the index and the history, which
  hold its text.
- Another repository inside the tree, such as a submodule, is left to its own check.

The secret files check fails when the tree's own `.gitignore` files don't ignore a pattern on the
list of files that hold secrets. For each pattern, it asks git about a
path the pattern names at the root and in two folders, such as `x.env`, `x/x.env`, and
`sds-probe/x.env`, so a pattern anchored to the root, or a rule for one folder, fails. A path
counts only when the pattern that decides it is in a `.gitignore` in the tree and isn't a negation
such as `!x.env`: `.git/info/exclude` and a person's own excludes files don't travel with the
repository. That pattern must also be in the root `.gitignore`, be bound to no folder, and match
every name the listed pattern matches, as `*.env`, `**/*.env`, and `*` do and `/*.env`,
`config/*.env`, and `x.env` don't; git names only the last pattern that matches, so `*.env`
followed by `/*.env` fails, and the finding names each path a narrower pattern ignores with its
file and line. It also fails on a negation in any of the tree's `.gitignore` files, listed by
`git ls-files`, when some name, in any case, matches both its last path part and a pattern, such
as `!production.env`, `!config/*.env`, or `!prod*`. A finding names the pattern and the paths
that aren't ignored, or the pattern and the negation's file and line. It gives couldn't check when the tree isn't the top of a git
repository, git fails, or a `.gitignore` can't be read.

- `src/sds/checks/secret_files.py` is the one list of patterns, copied from security-standards'
  rule `bws.secret-files-gitignored`. It says from which commit, and why `*-migration/` isn't
  there.

The pins check fails when a direct requirement in `pyproject.toml` isn't pinned to one version
with `==`, or is pinned to a version that `uv.lock` doesn't hold for its name. The direct
requirements are `[project].dependencies` and every list under `[project.optional-dependencies]`
and `[dependency-groups]`. It also fails when a dependency in `uv.lock` isn't from a registry, has
no sdist or wheel, or has an sdist or a wheel without a sha256 hash; the project's own entry, with
an editable or virtual source of `.`, is left out. A finding names the file and the dependency or
the requirement, never a hash. It gives couldn't check when either file is missing, can't be read,
or isn't valid TOML, when the lock isn't version 1, when a table isn't the shape it reads, when
`[project].dependencies` is missing, when `[project].dynamic` names `dependencies` or
`optional-dependencies`, or when it examines nothing.

- `src/sds/checks/pins_check.py` says what it reads.

The image pins check fails when an image that a Dockerfile under `images/` pulls, by `FROM` or
`COPY --from=`, isn't pinned by a sha256 digest, or when an action that a workflow under
`.github/workflows/` uses isn't pinned by its full commit id. It fails, too, when an `image:` in a
workflow or a compose file has no digest, when a deploy kit or a runbook names an SDS image by a tag,
when a Dockerfile's `ADD` from an address has no checksum, and when a Dockerfile installs what no lock
file pins. A finding names the file and the line. It gives couldn't check when there's no Dockerfile or no workflow, or a file can't be read.
A Dockerfile may take an image of `images/base/Dockerfile` as a build argument with no default.

- `src/sds/checks/image_pins_check.py`, `image_names.py`, and `dockerfile_fetches.py` beside it say
  what it reads.

The uv version check fails when the places that name uv's version don't name one: the `uv` image in
`images/base/Dockerfile`, `uv_build` in `pyproject.toml`, and each workflow's `setup-uv` step. A
step that names no version fails too. It gives couldn't check when the image or the build backend
can't be read, when there's no workflow, or when a workflow names `setup-uv` in a form the check
doesn't read.

- `src/sds/checks/uv_version_check.py` says why, and `docs/operations/dependency-updates.md` how to
  move uv.

The release list check fails when `deploy/releases.toml`, the list of approved releases, isn't of its
shape, or when an entry that a commit put there was changed or taken away since. It gives couldn't
check when the list or its history can't be read.

- `src/sds/checks/release_list.py` is the one home of the list's shape, and
  `docs/operations/releases.md` says how to add a release.

The exception text check fails on code that reads meaning out of an exception's text, by comparing
it, matching its start or end, or running a pattern over it. A line that has to is excused only by a
dated, approved comment on it or alone above it. It gives couldn't check when a file can't be read
as Python.

- `src/sds/checks/exception_text_check.py` says what it follows, and the comment's form.

The secret names check fails when the code asks the secret store for a name that isn't in the secret
inventory, and when an entry in the inventory isn't used. It notes where a name can't be followed.

- `src/sds/checks/secret_names_check.py` says what it follows.
- `src/sds/identity_and_secrets/inventory.py` is the inventory.

The client names check fails when a file in `src/`, `images/`, or `deploy/`, or its path, holds a
client's name: instances differ only in settings and secrets (rule 14). A finding names the file and
the line. It gives couldn't check when the list can't be read, when one of the three folders holds no
file, or when a file can't be read.

- `src/sds/checks/client_names.toml` is the list: the tests' two made-up clients, and App Wardens'
  own. A real client's name never goes there, because this repository is public.
- The list and `deploy/server/server.example.toml`, an example of a settings file, are the only files
  left out.

## Images

Three images are built from the repository's root, each with the full commit id, `COMMIT`, and the
base images as its build arguments. Each runs as a user that alone can read `/run/sds`, where its secret files are
placed.

- `images/instance/Dockerfile` builds the instance's. It runs `sds-instance` on
  `/etc/sds/settings.toml`, and holds the commit id in `/opt/sds/commit`.
- `images/change_manager/Dockerfile` builds Change Manager's. It runs `sds-change-manager`, with the
  same two paths.
- `images/landlord/Dockerfile` builds the landlord's. It runs `python -m sds.landlord`, with its
  settings and the commit id in its environment, and keeps its state in `/var/lib/sds-landlord`.
- `images/base/Dockerfile` builds nothing. It's the one home of the Python and uv images the three
  are built from, each with its tag and digest; the server kit's probe runs its Python.

The `Images` workflow builds all three for a pull request, and runs each as its own user to check that
the user can't write the installed code (rule 3, `src/sds/checks/image_code_check.py`): only passed is
green. For a push to `main` it builds and runs them the same way, and then pushes them to GHCR, tagged
by the commit id, with each digest in the job's summary.

## In CI

For a pull request, and for each push to `main`, the `Check` workflow runs what `make check` runs,
split between jobs that run at the same time:

- `tests, part <n>` runs one part of the tests, with a PostgreSQL server of its own.
- `other checks` runs every other check.
- `make check`, the check that `main` requires, runs last, however the others ended. It reads the
  results they left and prints the lines and the combined answer that the command would.

A part that failed makes the answer failed. A job that was cancelled, was skipped, or stopped, or a
result that isn't there, makes it couldn't check. Each part's report names every test it collected
and each one it ran, and the last job compares the two: every collected test ran in one part, or the
answer isn't passed.

`src/sds/checks/parts.py` is the one home of which part runs a test, and the workflow's `matrix` of
how many parts there are. The tests are cut by their measured time, which
`src/sds/checks/part_seconds.json` holds. A new test lands in a part with no entry there. The last
job prints each part's seconds; when they drift apart, write the file again from a run's results:

```sh
gh run download <the run's id> --pattern 'tests-part-*' --dir <a new directory>
.venv/bin/python -m sds.checks.ci_checks seconds <the same directory>
```

## Updates and known vulnerabilities

`.github/dependabot.yml` has Dependabot open update pull requests weekly, for the Python
dependencies, the base images in `images/base/Dockerfile`, and the workflows' actions. None is
merged automatically. It doesn't cover the Claude Code CLI in the instance's Dockerfile, the image
Make's launches start from, the tests' PostgreSQL image, or the uv version that the workflows
install: those are moved by hand.

The `Advisories` workflow checks the locked dependencies against known vulnerabilities, as osv.dev
lists them, on each pull request and weekly. It isn't part of `make check`, because it needs the
network. It answers passed (exit 0), failed (1), naming the dependency, the advisory, and the fixed
version, or couldn't check (3), and only passed is green. To run it here:
`.venv/bin/python -m sds.checks.advisories_check`.

## Recorded failures

`src/sds/checks/recorded_failures.toml` is the one list of rule tests that can't pass yet. A rule's
test is named for its rule:
`tests/<area>/<any sub-directories>/test_rule_<n>.py::test_rule_<n>_<what it proves>`, with the same
number twice. The area is the first directory under `tests/`, and there may be no sub-directories.
Each entry names one test by its full pytest id, with a parametrized case's
`[...]` if it has one, and what fixes it: either a finding's id, or a Phase 2 step and the area's
name, as `areas.py` gives it.

```toml
[[failure]]
test = "tests/verify/test_rule_10.py::test_rule_10_the_client_accepts_the_result"
finding = "ORCH-070"

[[failure]]
test = "tests/verify/test_rule_27.py::test_rule_27_release_matches_the_fingerprint"
step = 4
area = "Release"
```

Every listed test runs with the others. One that fails in its call, after a setup and before a
teardown that both ran, is a recorded failure, and the tests check stays passed. Every other way a
listed test runs blocks:

- It passes: failed, until it's taken off the list.
- It's marked as an expected failure, by a mark or by `pytest.xfail()`: failed.
- It isn't collected, is skipped, or has an error in setup or teardown: couldn't check. This holds
  for a test that fails in its call and then errors in teardown.

The list is refused, with couldn't check, when it's missing, doesn't parse, or has an entry that
isn't one rule's test, or that has a missing, empty, or unknown key, or that's listed twice. An
empty list is valid. Nothing else excuses a failure: a mark, a `conftest.py` hook, a pytest
setting, and an environment variable can't add to the list or change how it's read.

An area's pull request adds an entry only for a rule's test that needs a later area or a later
step. The pull request that makes the test pass takes the entry off.

## Rules with no test yet

`src/sds/checks/rules_without_tests.toml` is the one list of rules whose tests are still owed. Each
entry has the rule's number and what brings its tests:

```toml
[[rule]]
number = 17
brought_by = "the held onboarding step"
```

A house rule's entry is a `[[house_rule]]`. After the rule tests line, `make check` prints how many
rules are listed, and one indented line for each.

A rule's test is found by its name, as above; a house rule's is named
`tests/<area>/<any sub-directories>/test_house_rule_<n>.py::test_house_rule_<n>_<what it proves>`.
Rule 8 needs no test of its own while every house rule has one, because their tests hold it. A
listed rule may have some tests already: take its entry off in the change that brings the last of
what it names. The check gives couldn't check when the list is missing or can't be read as written,
when a rule's test file isn't Python, or when `tests/` holds no Python file.
