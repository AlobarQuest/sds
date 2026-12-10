Outcome: done

# Report: the landlord's deploy as a module call, and one home for a call's JSON text (p2-s4-deploy-call)

Worker W-503. Branch `hq/p2-s4-deploy-call`, PR AlobarQuest/sds#143 (not merged). Base `origin/main` `cc9c70c`;
`origin/main` hadn't moved when I merged it before the final push.

## What I built

- **Choice 1, one home for a call's JSON text.** New `src/sds/checks/json_text.py` with `compact_text(body)`, the
  same `json.dumps(..., separators=(",", ":"), ensure_ascii=False, allow_nan=False)` call. `text_of` is removed from
  `modules/github/_call_json.py`, along with its `json` and `Mapping` imports, and the module's docstring now says
  it holds only the strict read. The five call modules (`files_changed_call`, `head_call`, `locked_version_call`,
  `put_call`, `same_change_call`) import `compact_text` from `sds.checks.json_text` directly, with no alias and no
  re-export. Each changes only in its import line and its call sites' name. The function body is the same call,
  so every call text is byte-for-byte the same. Their tests ran unchanged and passed.
- **Choice 2.** `propose/proposal_version.py` and `make/candidate.py` aren't touched.
- **Choice 3.** `MODULE: Final = "secret-store"` in `identity_and_secrets/landlord_replies.py`, with a bullet in its
  docstring saying why (D-130). It passes the words check.
- **Choice 4, `src/sds/identity_and_secrets/deploy_call.py`,** on `put_call.py`'s pattern:
  - `ask(resource, commit)` writes `landlord_deploy.deploy_body`, so the ask is the contract's body by
    construction. A name that fails `is_a_name`, or a commit that fails `is_a_commit`, raises `ValueError`.
  - `asked(text)`: anything but the ask's shape raises `ValueError` in fixed words. That covers text that isn't a
    str, isn't one JSON object, has keys other than the two, has values that aren't text, or holds a bad name or
    commit.
  - `reply(resource, commit, answer)`: `{"resource", "commit", "answer"}`, plus `"refused"` holding the refusal's
    value for refused. It never holds `DeployAnswer.reason`. Anything but a `DeployAnswer`, a bad name or commit,
    or a started answer about another name or commit raises `ValueError`.
  - `read_reply(text, resource, commit)` reads with `checks.json_object.object_from` and never raises on the
    reply. Each malformed case gives `DeployAnswer(COULDNT_CHECK)` with one of five fixed reasons:
    `NOT_AN_OBJECT`, `NOT_AN_ANSWER`, `NOT_ITS_KEYS`, `NOT_ASKED`, or `NOT_A_REFUSAL`. A couldn't-check reply
    gives `COULDNT_DEPLOY`. `REASONS` holds all six, so tests can show that a reason is always one of them.
- **Choice 5.** No station, no sender, no network.

Small choices the model leaves open, made here:

- `read_reply` raises `ValueError` for the caller's own bad `resource` or `commit`, which is the caller's mistake,
  not the reply's. `put_call.read_reply` does the same.
- Only a `str` reply is read. Bytes give couldn't check, because a call's reply is text.
- A refusal of either kind, `not_on_the_list` or `not_a_name`, is read back. `ask` refuses names that aren't
  names, so `not_a_name` can't come back from a correct module, but the contract's `Refusal` names it and the
  handoff asked for both.
- Malformed replies get distinct fixed reasons, not one, so a log or record line can tell the cases apart without
  repeating the reply.
- The malformed cases live once, in `tests/identity_and_secrets/landlord/deploy/conftest.py` (`malformed(echo)`).
  The call's tests use it with a marker, rule 30 uses it with a marker, and rule 23 uses it with the credential
  echoed back.

## Tests (written first; each failed on collection before its code existed)

- `tests/checks/test_json_text.py`, 7 tests: same body gives same text, compact, key order kept, non-ASCII kept,
  and NaN, +inf, and -inf refused.
- `tests/identity_and_secrets/landlord/deploy/test_deploy_call.py`, 86 tests: `MODULE`; the ask/asked round trip;
  the ask's keys; each refused ask input; each ask of another shape refused without repeating its text; the
  reply/read_reply round trip for started, refused (both refusals), and couldn't check; the reply's keys; the
  fixed `COULDNT_DEPLOY`; the same answer giving the same text; the reply refusing what isn't a deploy's answer
  and a start about another name or commit; bad names and commits refused by `reply` and `read_reply`; each of 22
  malformed replies giving couldn't check in fixed words without the marker; and a reply about another app or
  commit, for each answer, giving couldn't check.
- `tests/identity_and_secrets/landlord/deploy/test_rule_23.py`, two new rule tests plus a docstring line:
  `test_rule_23_the_calls_reply_never_holds_a_couldnt_check_reason` (a reason holding the credential never
  reaches the reply's text or the read's reason) and `test_rule_23_no_call_replys_text_reaches_the_reason_its_read_gives`
  (22 malformed replies echoing the credential).
- `tests/identity_and_secrets/landlord/deploy/test_rule_30.py`, one new rule test plus a docstring line:
  `test_rule_30_a_call_reply_of_another_shape_couldnt_check_and_none_of_it_is_used` (22 cases; no name, commit, or
  refusal is used).
- `tests/checks/test_json_object_home.py`: `identity_and_secrets/deploy_call.py` added to `SITES`, as
  pre-authorized.
- No existing assertion changed. The five call modules' tests are untouched and pass.

## Proof

- **CI run `48663615186`** on `7187d51`, the code commit (PR #143, workflow `Check`): conclusion `success`.
  Collected line: `tests: passed (10587 tests collected, 10587 passed`. That's up from 10,448 at `cc9c70c` by 139,
  the tests this change adds: 7 + 86 + 23 + 22 + 1 = 139. Also `recorded failures: 0 failed`,
  `words: passed (806 files)`, `exception text: passed (797 files of Python)`, and `all checks: passed`. The report
  commit after it changes only this file. Its CI run is on the PR.
- **Locally:** lint, format, types, areas, words, secrets, secret files, pins, exception text, and recorded
  failures (0) all passed. `pytest` gave 9,569 passed. The other 1,017 tests erred in setup only because they need
  `SDS_TEST_DATABASE`, and one, `test_the_clean_tree_is_passed`, failed because it runs `make check` itself and
  hits the same gap. This machine's PostgreSQL now asks for a password over TCP, and `tests/record/conftest.py`
  requires a TCP host. I created `sds_test_hq_w_503`, found I couldn't reach it without a password, and dropped
  it. I didn't change the server's auth. CI runs the whole suite.

## Files changed

- New: `src/sds/checks/json_text.py`, `src/sds/identity_and_secrets/deploy_call.py`,
  `tests/checks/test_json_text.py`, `tests/identity_and_secrets/landlord/deploy/conftest.py`,
  `tests/identity_and_secrets/landlord/deploy/test_deploy_call.py`, and this report.
- Changed: `src/sds/modules/github/_call_json.py` (`text_of` removed), the five call modules (import and call
  name only), `src/sds/identity_and_secrets/landlord_replies.py` (`MODULE`), and the pre-authorized test edits:
  `tests/checks/test_json_object_home.py` and the deploy directory's `test_rule_23.py` and `test_rule_30.py`.

## Self-review and reviews

- **`/code-review` (medium):** two nits, neither changed.
  1. The test of `MODULE` restates the constant, and nothing uses `MODULE` yet. The handoff's choice 3 sets it,
     and b2 is its first caller.
  2. `reply` doesn't compare the name and commit for a refused or couldn't-check answer. Those answers hold
     neither, so there's nothing to compare, and the reader rejects a reply about another pair as `NOT_ASKED`.
- **`code-standards risk`:** `high-risk`, on the `secrets` path rule for the `identity_and_secrets` files.
- **`vendor-review`** (review directory `/tmp/w503-vr.3Nna`): **Review incomplete: codex failed** (`sandbox
  preflight could not read the export: ... bwrap: execvp .../codex-linux-arm64/.../bin/codex: No such file or
  directory`). Claude's seat ran and approved with 0 findings. agy is off by configuration. The Codex failure is
  this machine's install, not a timeout or quota limit, so I didn't rerun it or run Codex another way. **The vendor
  review didn't approve the change.**

## Concerns

- The vendor review is incomplete because the Codex seat can't start in its sandbox on this machine (above).
  Someone needs to fix the Codex install before a three-vendor review can pass here.
- The local PostgreSQL no longer allows a TCP login without a password, so a worker can't run the record tests
  locally. Earlier reports used `postgresql://localhost/sds_test_hq_w_*` without one. CI is unaffected.
- `MODULE` has no caller until b2. That's on purpose (choice 3), but build quality 6 (nothing dead stays) holds
  only once b2 lands.
- The handoff's standards don't cover one concern this change touches: the call's text as a contract between two
  modules. Here it's pinned by tests, not by a shared schema. This follows the existing GitHub call modules.

## Rules followed

- **5** (the flow runs one way): no stage or flow code touched. The call is used only after the merge, in b2.
- **6** (every stage is accounted for): no stage changed. Not applicable.
- **21** (work never waits silently; retry is safe): every function is pure. Asking again gives the same text, and
  every malformed reply is one couldn't-check path for b2's tries.
- **25** (a module acts only on what its work names): the ask names exactly the name and the commit, and a reply
  about any other name or commit is couldn't check (`NOT_ASKED`); `reply` refuses a start about another pair.
- **30** (everything from outside is checked before use): `read_reply` reads strictly with `object_from` (no key
  twice, no NaN), checks the keys exactly for the answer, the answer and refusal against their enums, and the name
  and commit against the ones asked, before using any of it. `test_rule_30_a_call_reply_of_another_shape_...`.
- **9, 10, 16, 27, 34, 36** (Verify and Release behavior): no Verify or Release code touched. The GitHub call
  texts these stages read are byte-identical.
- **11** (the record names who acted): `MODULE` names the module the call goes to. Nothing is written to the
  record here.
- **28** (only adds to the record): no record access.
- **12** (an instance holds only its client's secrets): no secret handled.
- **18** (no instance holds the full hosting credential): the call carries a name and a commit only. The landlord
  credential stays in the landlord caller.
- **23** (a secret never appears in a log or the record): a reply never holds a reason, and the read's reasons are
  fixed words. Both rule 23 tests use the credential echoed back.
- **35** (the Warden's stop): no acting code. Not applicable.

## Build qualities

1. One home: `compact_text` is the one copy of the call text. The ask is `deploy_body`; the keys come from
   `landlord_deploy` and `landlord_replies`; `couldnt_deploy` and `is_a_commit` are reused. The malformed cases are
   one list in the tests.
2. Couldn't check is never fine: every reply the call can't read is `Deploy.COULDNT_CHECK`, never started.
3. One part, one job: `deploy_call.py` is about 110 lines, and `json_text.py` is one function.
4. A stated contract, checked: the module docstring states the ask and reply shapes, and the tests pin them.
5. Tests prove behavior and run: 139 new tests, all passing in CI.
6. Nothing dead: `text_of` is removed. `MODULE` waits for b2 (see concerns).
7. Documents match code: the `_call_json` and `landlord_replies` docstrings are updated, and the rule 23 and 30
   docstrings say what the new tests hold.
8. Checked by machine: `test_json_object_home` covers the new reader site.

## Standards followed

- **Code Brain 5** (never echo secrets or full bodies): no reply text reaches a reason, an error, or the call's
  reply. `asked`'s `ValueError` and `read_reply`'s reasons are fixed words. This is tested with a marker and with
  the credential.
- **Code Brain 4** (never swallow silently): no `except` is added. `read_reply` turns every malformed reply into a
  named couldn't-check answer. `object_from`'s existing catch is commented.
- **Code Brain 3** (structured logs): no log line is added.
- **Code Brain 8** (no internals in an answer): reasons are fixed words. No exception text is used, and the
  exception text check passes.
- **linting-formatting, ci-gate, testing-strategy:** Ruff lint and format and the type check pass. `make check` is
  unchanged and green in CI. Tests were written before the code and assert behavior, with no suppression
  comments added.
