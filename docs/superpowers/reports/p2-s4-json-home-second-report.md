Outcome: done

# Report: the strict JSON object read's second piece (p2-s4-json-home-second)

PR: AlobarQuest/sds#145 (branch `hq/p2-s4-json-home-second`, not merged). It merges `origin/main` at `3708be9`, which includes sds #144.

## What I built

Five reads of a reply from outside SDS now parse with `checks/json_object.object_from`. I made each of HQ's choices as written:

1. **alert-hub's reply** (`modules/alert_hub/replies.py`): I removed `_object_from` and `_refuse_constant`. `answer_from` calls `object_from(reply.body)` and keeps its own couldn't send for `None`, with the same reason as before. New refusal: a body that names a key twice.
2. **GitHub's reply** (`modules/github/replies.py` `object_from`): it keeps its name, its status checks, and `CouldntCheck`, and parses with the home. I removed `_refuse_constant`. On `None` it gives one reason: "GitHub's reply isn't a JSON object". New refusals: a repeated key, and a too-deep body, whose `RecursionError` used to escape. The callers are unchanged.
3. **GitHub's reason** (`modules/github/writer.py` `_githubs_reason`): it parses with the home. `None` still means no reason, and the shape is unchanged.
4. **The published keys** (`identity_and_secrets/login_tokens.py` `_published_keys`): it parses with the home. On `None` it raises `_CouldntCheck("the keys reply isn't a JSON object")`. `_keys_from` is unchanged. New refusals: a repeated key, and `NaN`/`Infinity`.
5. **Bitwarden's 404** (`modules/bitwarden/replies.py` `is_not_found`): it parses the text after `NOT_FOUND` with the home, and `None` gives `False`. The `# text-branch:` comment is untouched.
6. All five files are on `SITES` in `tests/checks/test_json_object_home.py`.
7. The files left out by name are unchanged. The PR body says why `change_manager/reading.py:102` is left out.

A small choice: `modules/github/replies.py` defines its own `object_from`, so it imports the home as `object_from as _json_object_from` to avoid shadowing it.

## Tests (written first; all 9 new test cases failed before the code changed)

- `tests/modules/alert_hub/test_rule_30.py::test_rule_30_a_reply_naming_a_key_twice_is_couldnt_send`
- `tests/modules/github/test_rule_30.py::test_rule_30_a_body_naming_a_key_twice_nesting_too_deep_or_holding_nan_isnt_an_object`, with three cases: a repeated key, a too-deep body, and `NaN`. Each must give the exact reason "GitHub's reply isn't a JSON object" from a reader's answer.
- `tests/modules/github/writes/test_rule_30.py::test_rule_30_a_refusal_body_that_isnt_one_json_object_gives_no_githubs_reason`, with two cases: a repeated key and `NaN`. The reason is exactly "GitHub answered 422" and `githubs_reason` is `None`. The file sits under `tests/modules/github/writes/`, beside the existing tests of GitHub's reason.
- `tests/identity_and_secrets/test_rule_30.py`: `..._a_keys_reply_naming_a_key_twice_gives_couldnt_check` and `..._a_keys_reply_holding_nan_gives_couldnt_check`. In each, the rest of the reply is valid; before the change both gave "who it is".
- `tests/modules/bitwarden/test_rule_30.py::test_rule_30_a_404_whose_json_names_a_key_twice_isnt_bitwardens_404`. Before the change this gave not there; now it gives couldn't check.
- Pre-authorized edits: `tests/modules/github/test_files_changed.py:148` and `test_lines_changed.py:247` now match "isn't a JSON object". No assertion in `tests/identity_and_secrets/` needed a change: none matched the old reasons. `SITES` gained the five files.

That makes 14 new collected tests: 9 rule 30 cases plus 5 `SITES` cases.

## Proof

- CI run **48671666549**, at `a047bd0` on top of `9e3afe8`, concluded success: `tests: passed (10601 tests collected, 10601 passed: …)`. That is 10,587 + 14. `recorded failures: 0 failed`, `words: passed (806 files)`, `exception text: passed (797 files of Python)`, `all checks: passed`.
- sds #144 then merged, and its last PR run (48671625149) collected 10,629. My branch merged `origin/main` at `3708be9` cleanly; none of my files overlap #144's. The expected count is 10,629 + 14 = **10,643**. The final push's CI run is the one to quote for that number. I pushed this report with that merge and did not wait on that run here.
- Locally, with my files only: `pytest tests/modules tests/identity_and_secrets tests/checks/test_json_object_home.py tests/change_manager/test_light_settings_and_application.py` gave 2,981 passed, before and after the merge. Ruff check and format passed.
- Local `make check` (`SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_505`) gave `all checks: failed: tests`. All 15 failures and 1,003 errors are PostgreSQL role logins (`fe_sendauth: no password supplied`) or tests built on them, such as `test_make_check`'s clean-tree run. The handoff says this happens on this host and CI proves those tests, and CI passed them. Every other check passed locally: recorded failures 0, areas, words, secrets, secret files, pins, and exception text. I dropped my test database afterwards.

## Reviews

- `/code-review` (medium) gave one nit: `instance/web/arriving.py` still holds its own copy of the read. Choice 7 leaves that file out by name, so I made no change.
- `code-standards risk`: **high-risk** (auth and secrets, through `login_tokens.py` and its rule 30 test), so I ran `vendor-review`, with its review directory at `/tmp/vr-w505-GSOo`. **The review is incomplete; it did not approve the change.** The Claude seat approved with no findings. The Codex seat failed: `sandbox preflight failed: exit code 1: cat: /tmp/vr-w505-GSOo/prompt.md: Permission denied`. That is the known G-135 failure, and I didn't work around it. The agy seat is off by configuration. No findings were kept or dropped.

## Files changed

- `src/sds/modules/alert_hub/replies.py`, `src/sds/modules/github/replies.py`, `src/sds/modules/github/writer.py`, `src/sds/identity_and_secrets/login_tokens.py`, `src/sds/modules/bitwarden/replies.py`
- `tests/checks/test_json_object_home.py`, `tests/modules/alert_hub/test_rule_30.py`, `tests/modules/github/test_rule_30.py`, `tests/modules/github/writes/test_rule_30.py`, `tests/modules/github/test_files_changed.py`, `tests/modules/github/test_lines_changed.py`, `tests/identity_and_secrets/test_rule_30.py`, `tests/modules/bitwarden/test_rule_30.py`
- This report.

## Self-review

- The change is net −47 lines, and two local copies of the guards are gone. No site keeps a `try`/`except` around the parse, so the home's comment explaining why nothing is swallowed covers all five.
- `login_tokens.py`: an object without a `keys` list still gets `_keys_from`'s own reason. A `[]` reply, which is not an object, now gets "the keys reply isn't a JSON object" where it used to get the keys-list reason. That is the pre-authorized change, and no test asserted the old reason.
- The new tests match only answers' reasons, never an exception's text.

## Concerns

- The vendor review is incomplete because the Codex seat failed (G-135).
- On this host, the local `make check` can't pass the record's PostgreSQL tests, so the full proof is CI's.
- The final CI count, 10,643, comes from the run after this report's commit. I quote the expected number here; HQ should confirm it on the PR.
- No standard was missing for the concerns this change touches.

## Rules followed

- **30**: this is the rule the change serves. Five more replies from outside SDS are checked as strictly as the home checks before they're used: a repeated key, `NaN`/`Infinity`, and a too-deep body are refused. Each refusal has a rule 30 test.
- **23**: no reply text, secret, or token reaches a reason. The new reasons are fixed text.
- **12, 18, 24**: secret handling and secret scope are unchanged. The Bitwarden and login-key reads only got stricter.
- **21**: every refusal is an answer at once, couldn't check or couldn't send. A too-deep GitHub body no longer escapes as a `RecursionError`. Retries are unchanged and safe.
- **25**: no module acts on anything new. Only parsing changed.
- **9, 10, 16, 27, 34, 36**: Verify and Release behavior is unchanged, apart from GitHub's reply being read more strictly, which can only give couldn't check where an ill-formed body used to be read.
- **1, 2, 4, 5, 6, 7, 8, 11, 28, 31, 35**: don't apply. Nothing about decisions, approvals, the record, Intake, the flow, or the Warden's stop changed.

## Build qualities

1. **One home:** five more sites use `checks/json_object.object_from`, and `SITES` checks that none keeps its own guards.
2. **Couldn't check isn't fine:** each new refusal is couldn't check or couldn't send, never a pass. Bitwarden's malformed 404 is couldn't check, not not there.
3. **One part, one job:** each site keeps only its own answer for no object.
4. **Stated contract:** `object_from` returns `dict | None`, and every site checks `None`.
5. **Tests prove behavior and run:** 14 new tests, all passing in CI. The 9 rule 30 cases failed before the change.
6. **Nothing dead:** both `_refuse_constant` copies, alert-hub's `_object_from`, and two unused `import json` lines are gone.
7. **Documents:** the module docstrings still describe what the code does, so none needed a change.
8. **Checked by a machine:** the home rule is checked by `test_json_object_home.py`.

## Standards followed

- **Code Brain 5 (BLOCK):** no reply text, body, or token is logged or echoed. The reasons are fixed strings.
- **Code Brain 4 (BLOCK):** no exception is caught at the sites any more. The home catches `ValueError`/`RecursionError`, and its comment says why that isn't swallowing: it becomes no object, which each caller gives as a named answer.
- **Code Brain 3 (BLOCK):** no log line was added.
- **Code Brain 8 (WARN):** no error text reaches an answer.
- **linting-formatting:** Ruff check and format are clean, and no suppression comment was added.
- **ci-gate:** `make check` passed in CI (run 48671666549). It passes locally except for the PostgreSQL logins, as noted.
- **testing-strategy:** each behavior change has its own test, written first and failing first, and the tests assert on the answers' fields.
