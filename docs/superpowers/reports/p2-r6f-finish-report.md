Outcome: done

# R6f, the instance reads its record (finished by W-627, from W-625 and W-622)

## What I built
- W-627: merged `origin/hq/p2-r6f-instance-reads-record-cont` (`ca8f19e`) onto `origin/main` (`7c15152`),
  and committed W-625's one uncommitted change (S15's runbook lines rewrapped).
- W-627's one fix: `tests/instance/run/test_start.py` hung, and CI's tests ran past their 1200 s limit. The test
  sent SIGTERM from its alert-hub fake and expected `NotStoredYet`'s two couldn't-check alerts. On the real
  readers an empty record sends no alert, so the runner never ended. Now the runner's `wait` hook sends SIGTERM
  after the one pass, and the test asserts that an empty record sends no alert.
  W-625's draft follows, with the pending checks filled in.
- W-625 merged W-622's local branch `hq/p2-r6f-instance-reads-record` (its tests commit `3c65b0c`), carried its
  uncommitted work over unchanged, and committed it. Then it checked it against the handoff, fixed lint and
  types, and merged `origin/main`.
- **Readers (item 1).** `outside.py` joins every reader to the record through `MembersOnTheRecord`: members,
  whats_known, version_limits, release_parts, make_parts, databases, and repositories. npm goes through
  `NpmOnTheRecord`, built in `wire` on the secret store station for its GitHub token.
  `Outside.npm` is now a factory `(GitHubTokens, clock) -> NpmDependencies`. `not_yet.NotStoredYet` is
  removed, and only the person's station (`NoReplyYet`) is left there. No record table was added: onboarding's
  entry (with B5b's `databases`), `DirectiveSet`, and `VersionLimitSet` already hold every fact.
- **Secret-ID start check (item 2).** The new `sds.instance.secret_id_settings` maps each by-name secret to
  its ID setting. `check_the_secret_ids` runs B6c's `check_secret_ids` as the eighth cross-setting check in
  `read_the_instances_settings`, and anything other than passed refuses the start, naming the secret.
- **Inventory names (item 3).** `instance_secrets.py` imports `RECORD_PASSWORD`, `ALERT_HUB_TOKEN`, and
  `CHANGE_MANAGER_CREDENTIAL` from `identity_and_secrets.inventory`. Its ID maps come from `secret_ids_of`.
- **End-to-end (item 4).** `tests/end_to_end` now onboards the member on the record from its footprint
  file, as the Warden does by hand, and runs on the real readers. Only the model is still a fake, and an
  Update never calls it. `started_record` moved to `tests/record/conftest.py` so both test areas share it.
- **Runbook (item 5).** Gap 5 is closed. S15 is no longer blocked. The test member's footprint file, which
  S12 onboards, has the optional `databases = [...]` line.

## Checks
- `make check` (local, on a throwaway trust-auth PostgreSQL on port 5625): lint, format, types, areas,
  words, secrets, secret files, pins, image pins, exception text, secret names, and recorded failures all
  passed. tests: couldn't check, because pytest ran past `make check`'s 1200 s limit on this shared machine.
- The touched tests (`tests/instance/start`, `tests/end_to_end`, `tests/instance/run/test_serving.py`):
  435 passed, including the 2 end-to-end tests on the real readers.
- W-627, after the merge: the touched test files (`tests/instance/start/outside/test_readers.py`,
  `tests/instance/start/test_rule_20.py`, `tests/end_to_end`, `tests/instance/run/test_serving.py`,
  `tests/members_and_directives/on_the_record/test_npm_on_the_record.py`) on a PostgreSQL 18 under the
  worktree's `.tmp/`: 57 passed, none skipped. After the fix, `tests/instance/run` and
  `tests/landlord/dev_kit/test_settings_examples.py`: 91 passed. `make check`'s other targets: lint, format, types, areas, words,
  secrets, secret files, pins, image pins, exception text, and secret names all passed.
- Full pytest: not run locally (the machine's memory killed W-625 doing it). CI on the PR at `bd91000`:
  `make check` passed (14m54s), with every check passing, the whole test suite among them. CI's run before
  the fix answered tests: couldn't check, past the 1200 s limit, because of the hang above.
- CI on the PR is the authority for the whole suite.

## Concerns
- `code-standards risk` gives `high-risk` (secrets: `instance_secrets.py`, `secret_id_settings.py`). `vendor-review` ran:
  Claude and Codex both approved, with 0 findings and none dropped; agy is off by configuration.
- W-625's trust-auth cluster under `/tmp/w625-pg` (port 5625) was its own. W-627's cluster (port 5627,
  under the worktree's `.tmp/`) is stopped and removed.

## Calls
- `record_password`: its Bitwarden ID stays a setting. HQ decided this: the process that creates the
  instance places it before the record can be read.
- A missing ID setting is already refused, by name, by `read_settings`. The new check covers the
  inventory's side: a by-name secret with no ID setting, or an ID setting the inventory doesn't list.
- I kept W-622's `npm` factory on `Outside`. It lets `wire` hand `NpmOnTheRecord` the secret store station,
  so only that station holds the landlord caller (rule 26).
- Stage call sites touched: none. `wiring.py` changed only for the npm factory.

## Rules followed
- 1, 2, 7, 8, 31: Decide's coverage reads the client's real directives and version limits from the record.
  Nothing new approves work.
- 4: the npm reporter still files through Intake. It now reads members from the record.
- 5, 6, 9, 10, 16, 27, 34, 36, 37: stage behaviour is unchanged. The end-to-end Update still passes all seven stages.
- 21: a reader that can't read the record raises `MemberUnreadError` or gives `Unread`, so the work waits
  and the runner raises it.
- 25: each reader reads only the member its work names.
- 30: footprints come from onboarding's checked entry, and the npm versions from GitHub through the existing checked reader.
- 11, 28: no new table. Onboarding's entry names the Warden, and the record is still only added to.
- 12, 18, 23, 26: no secret value is logged or kept. The GitHub token is asked of the secret store station only.
- 19, 33, 35: unchanged.
- 14, 15: every instance gets the readers through the same wiring. Only settings differ.
- 20: a missing or unlisted secret ID refuses the start and names it (`tests/instance/start/test_rule_20.py`).
- 32: a secret-ID map that can't be read is couldn't check, and that refuses the start.

## Standards followed
- Code Brain 3: no logging was added. The existing structured JSON logs are unchanged.
- Code Brain 4: no exception is swallowed. Couldn't-read is raised or answered as `Unread`.
- Code Brain 5: no secret is logged. A refusal names the secret and never its ID.
- BWS: secrets by ID from settings, never printed or committed.
