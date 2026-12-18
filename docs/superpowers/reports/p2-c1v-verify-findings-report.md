Outcome: done

# C1v: close Verify's open findings (X-002, INV-004, INFRA-005)

## Per finding

- **X-002: fixed** in 2e17650 and 3043219. This adds `src/sds/checks/assigned_secrets.py`, which finds a secret-named key (`password`, `passwd`, `secret`, `token`, `api/access/auth/private/secret_key`) assigned a literal of at least 12 characters with a letter, a digit, and at least 3.0 bits of entropy per character. It leaves these alone: placeholders (`changeme`, `example`, `test`, `your`, `xxxx`, `dummy` …), `${VAR}`, templates, `<…>`, empty values, lookups, calls, UUIDs (a secret's id), dotted references (`process.env.X2`) and values that are mostly words (phrases). `secrets_check` uses it on files, the index, history versions and commit messages. Tests: `tests/checks/test_assigned_secrets.py` and `tests/checks/test_secrets_check.py::test_a_secret_named_key_assigned_a_literal_is_failed_and_named` (plus the history and placeholder tests). `assigned_secrets.redacted` replaces an assigned value in a message with its kind, after `secret_shapes.redacted`.
- **INV-004: already held, and the reason now names the file** (fixed in 2e17650 and 3043219). The hold itself was already in `src/sds/verify/checks_untouched.py:56` (`_found` fails any path under `.github/`, and a manifest whose scripts differ). Verify runs it whatever the approved list holds (`stage.py:183`). `tests/orchestrator/verify/test_the_members_checks.py::test_a_candidate_that_changes_a_workflow_file_fails_and_reads_no_scripts` already proved this at stage level, with the workflow on the approved list. The new part: the failed reason names each workflow path, with any secret shape redacted, and names `package.json` for a script change. Tests: `tests/verify/test_rule_34.py::test_rule_34_a_candidate_that_changes_a_workflow_file_fails_naming_it`, `::test_rule_34_a_workflow_file_on_the_approved_list_still_fails`, `::test_rule_34_a_workflow_files_name_never_repeats_a_secrets_shape`, `::test_rule_34_a_workflow_files_name_never_repeats_an_assigned_secret` and `::test_rule_34_a_candidate_that_changes_a_script_fails_naming_the_manifest`. The Release-PR-merge half of the finding is built (B6a).
- **INFRA-005: fixed** in 2e17650. `_objects` in `secrets_check.py` read a `git cat-file --batch` output cut short as fewer, shorter objects, so the check passed on what it had read. It now stops at an object whose bytes don't end where the header says. Each object git didn't answer becomes "git's output ended after N of M objects", which is couldn't check. Test: `tests/checks/test_secrets_check.py::test_a_history_read_that_ends_partway_is_couldnt_check`. A crash partway was already couldn't check through `run_check` (`run_check.py:38`). `::test_a_scanner_that_dies_halfway_is_couldnt_check` proves it.

## Checks

- Targeted tests: `tests/verify`, `tests/orchestrator/verify` and `tests/checks/test_secrets_check.py` + `test_assigned_secrets.py` gave 724 passed.
- The secrets check over this repository: passed (1957 files, 4207 versions, 289 commits), with no false positive from the new shape.
- Noise sample: the new shape on 4294 tracked files across `~/Projects` repos gave 2 hits, both fake values in other repos' test fixtures. Before the UUID and word rules it gave 34, mostly BWS secret ids.
- `make check` (local): lint, format, types, areas, words, secrets, secret files, pins, image pins, exception text and secret names passed, and recorded failures was 0. Tests on HEAD: 18318 passed, 1213 errors and 4 failures. The errors are all `SDS_TEST_DATABASE isn't set` (there's no local Postgres, as earlier reports found). The failures are the two end-to-end tests (same cause), `test_make_check::test_the_clean_tree_is_passed` (which sees those errors), and `test_a_missing_tool_is_couldnt_check[pytest]`, whose nested pyright couldn't check under load. That one passes 3 of 3 on its own. CI is the judge of the database tests.
- `/code-review` (medium): 4 nits, none changed. They are the tradeoffs below, and a bad `int()` that `run_check` already turns into couldn't check. The `code-standards risk` verdict was high-risk (secrets paths), so I ran a vendor review too: Claude and Codex both finished, and agy is off by configuration. Codex raised 2 high findings, and I fixed both with tests first. A dotted reference with digit-bearing segments was flagged, which is permanent once it's in the history. A workflow path holding an assigned secret was printed in the rule-34 reason. Claude raised 1 low finding, the substring tradeoff below.

## Concerns

- The shape trades recall for few false positives (D-110 costs a round per false positive). It misses keys with a suffix after the secret word (`DB_PASSWORD_PROD`), typed assignments (`password: str = "…"`), passwords under 12 characters or without a digit, and a random value that happens to contain a placeholder word such as `test`.
- The shape is in the secrets check only, not in `SECRET_SHAPES`. The record's screens, alerts and `redacted` don't use it. Adding it there would touch every rule-23 test in other workers' areas.
- No checks-foundation check runs on a member's candidate today. Verify reads the member through GitHub, so "a file a check in the checks foundation names as its configuration" names no file yet. A member's own tool configs (`.eslintrc`, `vitest.config.*`, `tsconfig.json`) can change what its CI checks, and rule 34 doesn't hold them. That would be a new client-visible failure, so it's HQ's call.

## Calls

- A separate module (`assigned_secrets`), not an entry in `SECRET_SHAPES`: it's a heuristic with filters, not a regex, and it keeps rule-23 screens elsewhere unchanged.
- UUIDs are never secrets for this shape: the estate references secrets by UUID in code.
- The thresholds (12 characters, 3.0 bits) are constants in the module, not settings, per HQ's call.
- The workflow reason names the paths after `assigned_secrets.redacted` (token shapes and assigned values). Stage lines still carry no reasons, so rule 23 holds.

## Rules followed

- 5: Verify's verdicts still only move work forward. A failed check fails the round.
- 6: unchanged. Each check still gives its line.
- 9, 10: the security and rule-34 checks still gate acceptance. A truncated read can no longer pass.
- 11: no record change.
- 16: n/a (no step done by hand).
- 21: git's existing time limit holds. A timeout or a partial read is couldn't check, and a retry is safe (the checks are read-only).
- 23: findings and reasons name a file, a line's kind and a path with any secret shape redacted, never a value. Test values are joined from short pieces.
- 25: the checks read only. Nothing is deleted.
- 27: unchanged.
- 28: no record writes.
- 30: git output is checked against its own headers before use.
- 34: a candidate changing `.github/` or npm scripts fails even when approved, naming the file. Rule tests are in `tests/verify/test_rule_34.py`.
- 35, 37: n/a.

## Standards followed

- Code Brain 3: no logging added.
- Code Brain 4: no swallow. A partial read is recorded as unchecked, and a crash goes to `run_check`'s couldn't check.
- Code Brain 5: a finding names the file and the kind, never the matched value (`assert_failed_without_the_value`).
- BWS standards: no token in any file. Test fixtures are built from parts shorter than the shape's minimum.

## Follow-ups

- Decide whether a member's tool-config files fall under rule 34.
- Decide whether `assigned_secrets` should also screen record entries.
