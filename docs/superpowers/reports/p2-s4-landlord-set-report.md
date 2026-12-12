Outcome: done

# Report: the landlord's set ask, one named variable of one app (D-160 A; piece P2)

Worker W-549. Branch `hq/p2-s4-landlord-set`, PR AlobarQuest/sds#191 (not merged). Base `e987bf5`, with
`origin/main` merged in (`eee50f3`, sds #190).

## What I built

- **The contract**, in the new `src/sds/identity_and_secrets/landlord_set.py`. It's shaped like `landlord_deploy.py`.
  - The ask: one `POST` to `SET_PATH` (`/v1/set-variable`), with the body exactly `{"resource", "name", "value"}`
    (`set_body`).
  - A variable's name matches `VARIABLE_NAME` (`[A-Za-z_][A-Za-z0-9_]*`) and is at most `LONGEST_VARIABLE_NAME` (128)
    characters. A value is text, not blank, that UTF-8 can encode (`is_a_value`). `check_variable` raises `ValueError`
    for either before anything is read or sent, and its words hold neither.
  - `200`: exactly `{"resource", "name"}` (`set_echo`), each equal to the ask. A body that echoes the value has an extra
    key, so it's couldn't check.
  - `403`: the one refusal (`is_the_refusal`). Anything else is couldn't check, and the landlord's text never reaches a
    reason.
  - The answers: `SetVariable` (`SET`, `REFUSED`, `COULDNT_CHECK`) and `SetAnswer` (answer, resource, name, refusal,
    reason). `__bool__` raises on both. `__post_init__` holds each answer to its own fields. No field holds the value.
  - `set_permit_for(host)` allows only `POST` to `SET_PATH` on that host.
- **The caller.** `LandlordCaller.set_variable(resource, name, value) -> SetAnswer` is built like `deploy`:
  1. Check the variable (`ValueError`).
  2. Refuse a resource of another shape as `not_a_name`, with nothing read or sent.
  3. Read the credential at the ask.
  4. Send through the one `_send` with `self._set_permit`.
  5. Read the reply with `set_answer_from`.
  6. Scrub the credential from the reason.

  One addition, from the code review, which I reproduced: a value that holds the landlord credential is couldn't check,
  and nothing is sent. The guard's `_judge_body` looks for the credential in the body as sent, and `json.dumps` escapes
  `"` and `\`. So a credential holding either would have reached the landlord inside the value: the test failed with
  `SET` before the fix. The set ask is the first whose body holds free text, so the caller checks the value with
  `scrub(value, [credential]) != value` before it builds the body. It never calls `reveal()`.
- **The module call**, in the new `src/sds/identity_and_secrets/set_call.py`. It's shaped like `deploy_call.py`:
  - `ask(resource, name, value)` and `asked(text)`. The ask holds the value.
  - `reply(resource, name, answer)` and `read_reply(text, resource, name)`. A reply never holds the value.
  - The fixed reasons are in `REASONS`, and a couldn't check reply gives `COULDNT_SET`. `read_reply` never raises on the
    reply.
- **One home for what the two calls share** (build quality 1). The reply's `ANSWER` key and the refusal lookup
  (`refusal_named`) moved to `landlord_replies.py`, and `deploy_call.py` imports both. No call text changes:
  `ANSWER` is still `"answer"`, and the lookup is the same expression. The deploy call's tests, and Release's and Watch
  and report's tests that read its text, all pass unchanged.
- **Docs.**
  - `identity_and_secrets/__init__.py` gains the one sentence about the set ask.
  - `landlord.py`'s and `landlord_replies.py`'s docstrings name `landlord_set`.
  - The stand-in landlord's docstring in `tests/.../landlord/conftest.py` names it too.

## Pre-authorized changes to existing assertions (only these)

- `tests/identity_and_secrets/landlord/test_rule_26.py`: both public-name lists gain `"set_variable"`.
- `tests/identity_and_secrets/landlord/test_rule_21.py`: the `vars(caller)` set gains `"_set_permit"`.
- `tests/identity_and_secrets/landlord/conftest.py`: the stand-in landlord answers `SET_PATH` from the imported
  contract (`SET_PATH`, `NAME_KEY`, `SET_STATUS`). Its docstring names the third contract.
- `tests/identity_and_secrets/landlord/test_rule_25.py`: the token permit's refusals gain the row
  `("POST", HOST, "/v1/set-variable")`.

## Tests and checks

The tests were written first: collecting them failed with `ModuleNotFoundError` before `landlord_set.py` and
`set_call.py` existed. The credential-escape test failed with `SET` before its fix.

The new `tests/identity_and_secrets/landlord/set/` directory holds 323 tests:

- `test_set.py`: set; the one POST; the body's three keys; the credential only in Authorization.
  - Refused: `not_on_the_list`, and `not_a_name` with nothing read or sent.
  - Raises with nothing read or sent, without repeating either input: 12 malformed variable names, and 8 values
    (blank, whitespace, lone surrogates, not text).
  - Couldn't check:
    - the credential is not there, unreadable, or not an answer, or its source raises;
    - no answer;
    - the guard refused;
    - each of 10 statuses the contract doesn't name;
    - a value holding the credential.
  - Each answer holds only its own fields, and `bool` raises.
- `test_set_call.py`: the ask both ways; 15 asks of other shapes refused without repeating them; each answer both
  ways; fixed reasons; 23 malformed replies; replies about another app or variable.
- `test_rule_21.py`: asking twice sends two POSTs, each answered set. The credential is read once for each ask. An ask
  after no answer is sent again. The caller holds neither the credential nor the value.
- `test_rule_23.py`: neither the credential nor the value is in any answer, reason, call reply, or `repr`. That holds
  when the landlord echoes either (16 replies), when the source or sender raises with them, for the call's malformed
  replies echoing either, and for a credential with `"` or `\` inside the value. The value goes only into the body. The
  made-up value and credential are joined at run time.
- `test_rule_25.py`: a set reaches only `SET_PATH`. Each ask's permit allows only its own path. The token and deploy
  permits refuse `SET_PATH`. The set permit refuses 12 other method, host, and path combinations.
- `test_rule_26.py`: a set's answer offers nothing that gives the credential or the value.
- `test_rule_30.py`: one test for each reply check, in the caller and in `set_call.read_reply`:
  - a body that isn't a JSON object;
  - an extra key, or a missing key;
  - a set that echoes the value;
  - a key given twice;
  - another name, or another variable;
  - a `403` with another reason.

Results:

- `uv run pytest tests/identity_and_secrets`: **1659 passed**.
- `make check` locally, on the committed tree, with
  `SDS_TEST_DATABASE=postgresql://devon@localhost:5432/sds_test_hq_w_549`:
  - **Passed:** lint, format, types, areas (`1061 files of code`), words (`1070 files`), secrets (`1277 files, and
    2631 versions of files and 221 commits`), secret files, pins, and exception text.
  - `recorded failures: 0 failed`.
  - `tests: failed (13211 tests collected, 12085 passed …)`.
  - **Every local failure is the host's PostgreSQL login.** A pytest run alone gave 15 failed and 1111 errors. Each
    one is `psycopg.OperationalError … fe_sendauth: no password supplied` (2246 lines, all of them), plus
    `test_make_check.py::test_the_clean_tree_is_passed`, whose nested `make check` fails the same way. The record's
    fixtures log in as their own roles, and this server trusts only `devon` over TCP, as earlier reports say. None of
    the failures is in `identity_and_secrets`. I created the database `sds_test_hq_w_549` for this run and dropped it
    when I finished.
- **CI on the PR:** below.

**CI on the PR** (run 48998177521, on `232e901`, the code before this report's commit): `make check` passed. From
the log:

- `tests: passed (13211 tests collected, 13211 passed …)`. That's 12,811 at `e987bf5`, plus the tests merged from
  sds #190, plus the 323 added here.
- `recorded failures: 0 failed`
- `areas: passed (1061 files of code)`
- `words: passed (1070 files)`
- `secrets: passed (1277 files, and 2632 versions of files and 223 commits)`
- `all checks: passed`

The final push, which adds only this report, runs CI again on the PR.

## Reviews

**`/code-review` (high):** three nits.

1. `tests/checks/test_json_object_home.py`'s `SITES` doesn't list `landlord_set.py` or `set_call.py`. The test passes:
   it's a hand-kept list, not a check that finds every site. Changing it is outside my files, so I left it as a
   follow-up.
2. A credential holding `"` or `\` would get past the guard inside the value. I reproduced it and fixed it, as above.
3. The value has no upper length bound. It's a concern below.

**`code-standards risk`:** `high-risk` (secrets paths), so I ran `vendor-review`.

**`vendor-review`:**

- Seats: claude ok (approve), codex ok (needs-attention). agy: off by configuration.
- Dropped: 0. The review completed for the seats that ran. It did **not** approve: codex said needs-attention.
- Both kept findings **reproduced** narrowly. The reproduction was
  `uv run pytest <review dir>/repro/test_repro.py`: 2 failed, for the reasons stated.
  - **[high, codex] A retry can overwrite a newer value.** The landlord applies A, and its reply is lost. Then B is
    set, and then A is retried: A wins. This is last-write-wins under the contract the handoff states: rule 21's "asking
    again is safe" holds only while no newer set of the same variable has come between. Changing it means an operation
    id or an expected revision in the landlord's protocol, which is HQ's contract and not in this piece. I stated the
    limit in `landlord_set.py`'s docstring ("a caller never asks again for an older value after asking for a newer
    one") and raise it below for P3.
  - **[low, claude] The value has no upper length bound.** It's below as well.
- The review directory was the sibling `/home/devon/Projects/sds/.worktrees/hq-W-549-vendor-review`.
  `review-prepare` refuses any `--out` inside the repository ("--out must be outside the repository"), so it couldn't
  be under the worktree. Earlier workers did the same. I deleted it when I finished.

## Files changed

- New: `src/sds/identity_and_secrets/landlord_set.py`, `src/sds/identity_and_secrets/set_call.py`, and
  `tests/identity_and_secrets/landlord/set/` (`conftest.py`, `test_set.py`, `test_set_call.py`, `test_rule_21.py`,
  `test_rule_23.py`, `test_rule_25.py`, `test_rule_26.py`, `test_rule_30.py`).
- Changed:
  - `src/sds/identity_and_secrets/landlord.py`: `set_variable`, `_set_permit`, and the docstring.
  - `landlord_replies.py`: `ANSWER`, `refusal_named`, and the docstring.
  - `deploy_call.py`: imports both. No call text changed.
  - `__init__.py`: one sentence.
  - `tests/identity_and_secrets/landlord/conftest.py`, `test_rule_21.py`, `test_rule_25.py`, `test_rule_26.py`: as
    pre-authorized.
- This report.

## Self-review

- Every reason in `landlord_set.py` and `set_call.py` is fixed text, or a status number, or the guard's or credential
  reader's own reason. None of those is built from the body. The caller scrubs the credential from each reason.
- A value is plain text, not a `SecretValue`: the contract says it's no secret (rule 23 keeps secrets out of this ask).
  It's still held out of every answer, reason, reply, and `repr`, and tested so.
- `set_variable` raises for a bad variable before it refuses a bad resource, as `deploy` raises for a bad commit first.
  That's a small choice the handoff left open.
- `set_call.ask` checks the variable's name twice: once in `check_variable` and once in `_asking`, which `reply` and
  `read_reply` share. It's harmless, and it keeps one shape check for all four functions.
- No exception text is read. The one new `except` (`UnicodeEncodeError` in `is_a_value`) has its not-swallowed comment
  and keeps none of the error's text.

## Concerns

1. **Retrying after a newer set (from codex).** For P3: Release must never ask again for a value it has since replaced.
   If two proposal versions can set the same variable in flight, the contract needs an operation id or an expected
   revision. That's HQ's call. The handoff also leaves "unchanged" not settled.
2. **No longest value.** The landlord's limit isn't known, since the landlord isn't built. A huge value is sent whole,
   and its failure shows only as no answer or an unnamed status. Settle a `LONGEST_VALUE` when the landlord's contract
   is.
3. **`tests/checks/test_json_object_home.py`'s `SITES`** doesn't list the two new files. A one-line follow-up in
   `checks/`, which this piece doesn't own.
4. **The vendor-review directory** couldn't be under the worktree. See Reviews.
5. **Standards the handoff doesn't cover:** none found. No log line was added, so Code Brain 3 didn't come up.

## Rules followed

- **5** (the flow runs one way): doesn't apply. No stage or flow is touched.
- **6** (every stage is accounted for): doesn't apply. No stage record is touched.
- **9** (a change that breaks the app never rolled out): doesn't apply. No rollout, rollback, or acceptance is touched.
- **10** (two acceptances): doesn't apply. No acceptance is touched.
- **11** (the record names who acted): doesn't apply. No record entry is written.
- **12** (an instance holds only its own client's secrets): waits for step 6, as the handoff says. No test written.
  Asks name only the client's own resources, and the landlord refuses others (`not_on_the_list`).
- **18** (no instance holds the full hosting credential): waits for step 6. No test written. The caller holds only the
  landlord credential, read at each ask.
- **21** (work never waits silently; a retry is safe): `set/test_rule_21.py` covers two POSTs each answered set, one
  credential read for each ask, a resend after no answer, and nothing held between asks. The limit codex found (a retry
  after a newer set) is stated in the contract and raised under concerns.
- **23** (a secret goes from the store to what uses it): `set/test_rule_23.py`. The credential goes only in
  Authorization and is never in an answer, reason, reply, or `repr`. A value holding the credential is never sent. The
  value is never shown either. A secret is never set this way: the contract says so.
- **25** (a module acts only on what its work names): `set/test_rule_25.py`, plus the new row in
  `landlord/test_rule_25.py`. Each ask's permit allows its own path alone. Nothing is deleted.
- **26** (only the secret store module holds the landlord credential; the handoff names it as rule 26):
  `set/test_rule_26.py`, plus `landlord/test_rule_26.py`'s lists with `set_variable`. Only the answer comes back.
- **27** (Release puts live the exact candidate): doesn't apply. No candidate is touched, and Release is P3.
- **28** (SDS only adds to the record): doesn't apply. The record is untouched.
- **30** (everything from outside is checked before it's used): `set/test_rule_30.py`, one test for each reply check in
  the caller and in `set_call.read_reply`. `set/test_set_call.py` covers asks of other shapes.
- **35** (the Warden's stop): doesn't apply. No lane or acting is touched.
- **36** (a rolled-back change is held): doesn't apply. No rollback is touched.

## Build qualities

1. **One home for each fact.**
   - The contract is stated once, in `landlord_set.py`.
   - `set_body` is built from `set_echo`.
   - `ANSWER` and `refusal_named` moved to `landlord_replies` for both calls.
   - The stand-in landlord imports the contract.
   - One copy remains: the enum lookup by value in each call's `read_reply` (`Deploy` and `SetVariable`). A generic
     helper over two enums wasn't worth it. It's named here as a possible follow-up.
2. **Couldn't check is never fine:** every unnamed status, malformed body, echo, or failure gives couldn't check.
3. **One part, one job:** the contract, the caller's method, and the call are each in their own place and small.
4. **A stated contract, checked:** `landlord_set.py`'s docstring and constants. The stand-in landlord answers from
   them, and the rule 30 tests check every reply shape.
5. **Tests prove behavior and run:** 323 new tests, all passing.
6. **Nothing dead stays:** each new name is used. `Refusal` left `deploy_call`'s imports when it stopped being used.
7. **Docs say what the code does:** the area sentence, each docstring that lists the asks' files, and the retry limit.
8. **A standard that matters is checked by a machine:** the rule tests above, and the words, areas, secrets, and
   exception text checks all pass.

## Standards followed

- **Code Brain 5 (BLOCK, never echo secrets or full bodies):** no reason, answer, reply, or `repr` holds the
  credential or the value. The request body is never put in a reason. Tested in `set/test_rule_23.py`.
- **Code Brain 4 (BLOCK, never silently swallow):** the one new `except`, in `is_a_value`, becomes the caller's
  `ValueError`, and its comment says why it isn't swallowed. The caller reuses `_send`'s commented handlers.
- **Code Brain 3 (BLOCK, structured logs):** no log line was added.
- **Code Brain 8 (WARN, no internals in an answer):** reasons name a status or a fixed fact, never an error's text.
- **Lesson 6 (the credential only in a header):** the credential goes only in Authorization, never in the URL. Tested.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format pass, and so do the types.
  `make check` is the gate, tests come first, and there's no suppression comment.
