Outcome: done

# R6a: the end-to-end test in CI (W-600)

## What I built

`tests/end_to_end/test_end_to_end_update.py` starts the instance (`read_the_instances_settings`, `outside_parts`, `wire`, `Runner`), the landlord (its entry point's `landlord_from`, with the reaper), and Change Manager (its `main`), each serving HTTP on a localhost port. One router stands in for the HTTPS sender of all three. One npm Update (left-pad 1.3.0 to 1.3.1) runs through all seven stages: the client signs in at Change Manager through the fake login service and approves; Make builds through the landlord's launch asks; Release merges through a pull request and deploys through Coolify; Watch and report reads the merged commit and deletes the round branch. The test asserts each stage's done line, the approval's client login and fingerprint, the merged commit in Release's and Watch's lines, the deploy, and that no fake got a request it didn't know. The failure path: the app isn't on the landlord's list, so the deploy is refused (403). The work is stuck at Release with the refusal in the record (D-143), and nothing is pinned or deployed. Both tests run in about 3 seconds.

Fakes: new stateful GitHub (git objects, protection, pull requests, App tokens, GraphQL), Coolify, and app fakes in `tests/fakes/github` and `tests/fakes/hosting`. The fake Docker, Bitwarden SDK, and alert-hub moved into `tests/fakes/`, and their old homes import them.

## Gaps the test found

1. **Nothing serves the instance's paths.** Not fixed. `web_application` has no caller in `src/`, there is no production `ServerErrorSetup`, and nothing gives the instance Change Manager's credential's fingerprint. So on the dev Coolify, Change Manager can't reach its instance. Accepting that credential is W-602's (B2), so this is a piece of work, not a smallest fix. HQ should schedule it before R6's run. The test builds the paths from the instance's settings and serves them.
2. **Parts `not_yet` doesn't store** (members, npm, what's known, version limits, repositories) stop production from running any work. Already known (B7). The test gives these parts and nothing else.
3. **Fixed:** a launch's run that raised wasn't logged, though its 503 says the log names it (`src/sds/landlord/launch_steps.py`). It is now logged by its type. Test: `tests/landlord/test_launches.py::test_a_run_that_raises_is_logged_by_its_type_and_answered_as_stopped`.
4. **Fixed:** the areas check refused `tests/end_to_end/` and `tests/fakes/`. They now sit outside the areas. Tests are in `tests/checks/test_area_check.py`.
5. Seams: `landlord_from(settings, sender, docker)`, and Change Manager's `main` takes `credential_file` and `sender`. Production passes the real ones.

## Checks

- `make check`, against a trust-auth PostgreSQL: `all checks: passed`. Lint, format, types, areas, words, secrets, pins and exception text all pass. Of 18,356 tests, 18,355 passed; the one left is the listed rule-33 test, as on `main`. `origin/main` had nothing new to merge.
- Broken wiring makes the test fail, and each break was restored after:
  - renaming the running-commit station's key fails it with `waited 40.0 seconds for a line at Watch and report`;
  - `DecideStage(kinds=frozenset())` fails it with `waited 40.0 seconds for the answer form`.
- `code-standards risk`: high-risk (auth: an import move in `tests/modules/bitwarden/test_placed_token.py`).
- `/code-review high`: 6 nits, 5 fixed. The areas-check exemption is scoped to the two directories on purpose.
- `vendor-review`: Claude and Codex ran, both ok; agy is off by configuration. Codex kept 2 findings:
  - high, cited: the fixture serves the instance's paths itself. This is gap 1, already reported.
  - medium, cited: nothing would catch a skipped health read. Fixed: the fake app records its reads, and the test asserts them in order (health before the merge, then Release's version read, then Watch's version and health reads).

## Concerns

- I ran locally against a throwaway trust-auth PostgreSQL 18; CI uses 16.16. This machine's own server wants passwords, so about 1,180 record tests fail there, as on `main`.
- The test sets the runner's wait to 0.05 s and Watch's wait to its minimum of 1 s, to stay well under 60 s.

## My calls

- Threads, not subprocesses: the start can't run work (gap 2), so the test builds the parts as `run.main` does.
- The refusal is the landlord's own (the app isn't on its list). Coolify failing gives 503, couldn't check, which is retried, not refused.
- The new fakes no area shares yet still live in `tests/fakes/`, beside the moved ones.
- The fake's `main` requires a pull request with strict checks, so Release takes the pull-request path (B6a), as the dev repository will.

## Rules followed

- 4, 5, 6, 21: the work enters at Intake and runs one way. The test asserts a done line for every stage, in order. A wait past 40 s fails the test and names the stage.
- 1, 2, 7, 31, 11: the client approves at Change Manager. The test asserts that the record's Answered names the client's login and the version's fingerprint.
- 9, 10, 16, 27, 34, 36: Verify passes the candidate, Release merges that candidate, and Watch reads the merged commit live. The test asserts this; no rollback path is changed.
- 18, 19, 26, 12, 23: only the landlord reaches Coolify, and the refusal path proves that it refuses an app not on its list. Credentials are made-up, placed at mode 0o400, and never logged. The new launch log names the error by its type only.
- 25, 28, 30: the record is append-only. The branch deletion is named by the work. The test asserts that no fake got a request it didn't know.
- 14, 15, 20, 32, 33, 35: the instance starts from its settings file through the production path. Every setting is unchanged, and no pins changed. The stop file is placed and not touched.
- 8, 24, 37: not touched. There are no house-rule, exposed-secret, or model paths in an npm Update.
- Build qualities: fakes have one home (1); unknown requests are asserted, never passed (2); proved to fail on broken wiring (5); no dead code (6).

## Standards followed

- Code Brain 5: no credential is logged; the new log line carries the error's type, not its text.
- Code Brain 4: the one new swallow says why and logs.
- Code Brain 3: it logs through the repo's structured JSON `log`.
- Infra Brain 2, 591–593: only made-up values; no env file or token in any file.
- Infra Brain 3, 9: no image changed.
- Infra Brain 211: the PR targets `main`.
- Roads `linting-formatting`, `ci-gate`, `testing-strategy`: everything passes `make check`, and the end-to-end test runs in it.
- Secrets doc: credentials are placed files read at run time.
