Outcome: done

# Report: the Bitwarden token and Change Manager's credential read from placed files (D-168, second piece)

Worker W-580. Branch `hq/p2-s4-placed-token-and-cm-credential`, from `origin/main` at `8202bc9` (sds #222).
`origin/main` hadn't moved when I merged it before the push, so the merge brought nothing in.

## What I built

1. **The placed source's contract has one home.** `CredentialAnswer` and `PlacedCredential` moved from
   `identity_and_secrets/landlord_replies.py` into `identity_and_secrets/placed_file.py`, beside `PlacedFile`.
   - `PlacedCredential`'s docstring now covers any placed value: the landlord credential, the Bitwarden token, or Change
     Manager's credential.
   - `placed_file.py` gained `read_placed(placed, named, shape=None)`, which gives the value or a reason. The reason
     names the value as `named`, never holds it, and says which of these happened: the source raised (only the error's
     type is named), gave what isn't an answer, was not there, couldn't check, or gave a value that doesn't fully match
     `shape`.
   - `read_credential` in `landlord_replies.py` is now `read_placed(placed, "the landlord credential",
     LANDLORD_CREDENTIAL)`. Its reasons are the same text as before, and the landlord tests' assertions are unchanged.
   - `landlord_replies.py` imports only `PlacedCredential` and `read_placed` from `placed_file`; it no longer uses
     `CredentialAnswer`. `landlord.py` imports both moved names from `placed_file` and still re-exports them in its
     `__all__`. The test imports that named `landlord_replies` for a moved name now name `placed_file`.
   - The old import direction, `placed_file` → `landlord_replies`, is reversed, so no import cycle is added.
2. **The BWS access token's shape is declared once.** `checks/secret_shapes.py` adds `BWS_ACCESS_TOKEN: Final`, and
   `SECRET_SHAPES` uses it. The pattern's text is unchanged, and a test pins it.
3. **The Bitwarden `Account` reads its token at each login.** Its `token` parameter, and the same parameter of
   `BitwardenStore`, `BitwardenWriter`, and `BitwardenTemporarySecrets`, is now a `PlacedCredential`.
   - The `_token` slot holds the source. The constructor refuses anything without a callable `read`, the same check the
     landlord caller makes.
   - `_login` calls `read_placed(self._token, "the Bitwarden access token", BWS_ACCESS_TOKEN)` before it builds the
     SDK. A reason raises `Unusable(reason)`, which reaches callers as the couldn't-check answer a failed login already
     gives. The value is a local of `_login` and goes only into `sdk.login`.
   - The kept session works as before. After a call with it fails, the next login reads the file anew, so a rotated
     token takes effect at the next login.
   - `Account.reason` now uses `redacted(str(unusable))` from the shapes list.
   - The module docstring says all of this.
4. **Change Manager's `Caller` reads its credential at each call.** Its `credential` parameter is a `PlacedCredential`;
   `_credential` holds the source.
   - `read` and `_posted`, which both `answer` and `accept` go through, each call `read_placed(self._credential,
     "Change Manager's credential")` once. This happens after the inputs are checked and before anything is sent.
   - A reason gives couldn't check, logged with no status as before, and nothing is sent.
   - The value read is passed to `_send` for the `HeaderSecret`, for its scrub, and to `read` for the "reply holds a
     secret" check and the scrub of a reply's reason.
   - There is no shape check, by HQ's call. A comment beside `CREDENTIAL` says so.
5. **Docstrings.** These now say the values are read from a placed source at each login or call: `placed_file`,
   `landlord_replies`, `modules/bitwarden/account.py`, `change_manager/caller.py`, `change_manager/__init__.py` (I
   re-wrapped the paragraph I edited), and `identity_and_secrets/__init__.py`.

## Departures from the handoff

- **One existing assertion changed, by HQ's answer (option A).** The test
  `tests/identity_and_secrets/landlord/test_rule_26.py::test_rule_26_no_part_outside_identity_and_secrets_names_the_placed_credential`
  is renamed `test_rule_26_only_the_parts_that_read_a_placed_value_name_a_placed_source`.
  - Its assertion now allows `identity_and_secrets/`, `modules/bitwarden/`, and `change_manager/` (the `HOMES`
    tuple). Its docstring and the module docstring say why: under D-130 the Bitwarden adapter is part of the secret
    store module, and Change Manager holds its own credential.
  - The scan-mechanics test and the other two tests in that file are unchanged.
- **The Bitwarden test fixture's made-up token now has the BWS shape.** It is built at run time as `0.`, a UUID, `.`,
  a client secret, `:`, and a key. The old `made-up-bitwarden-token-<hex>` would fail the new shape check at every
  login.
  - `Made` gained a `source` that gives that token, and `store()`, `writer()`, and `temporary()` pass it. One direct
    `Account(...)` in `test_writer.py` passes `made.source`.
  - No assertion changed. `test_an_accounts_reason_never_holds_the_token` still passes: the token is now redacted to
    `<BWS access token>`, so the reason still starts with "made-up text holding" and doesn't hold the token.
- **The vendor review's directory is outside the worktree.** The handoff asked for a new directory under the worktree,
  but `code-standards review-prepare` refuses: "--out must be outside the repository". I used its default, a new
  directory under `~/.cache/code-standards/review/`.
- **HQ's answered question file is kept.** My first commit (`git add -A`) picked up
  `p2-s4-placed-token-and-cm-credential-question-answered.md`, which HQ placed in the worktree. I took it out in
  `d175bc7` to meet "leave no question file in the PR". I then saw that `main` keeps every earlier piece's
  `-question-answered.md`, so I put it back in the last commit. The PR holds no unanswered question file. If HQ wants
  it gone, it's one `git rm`.

## Small choices the model left open

- I added a shared helper, `read_placed`, instead of copying `read_credential`'s five branches into the account and
  the caller (build quality 1). `read_credential` keeps its name and its exact reasons.
- A test fake, `Source` (with `source_of`), lives in `tests/identity_and_secrets/placed_file/conftest.py`. It counts
  reads, and `holds()` rotates its value. The Bitwarden and Change Manager tests import it. The landlord tests keep
  their own `Placed` fake, which I didn't touch.
- The Bitwarden token is read before the SDK is built, so a failed read builds nothing (`built_for == []`).
- The read happens inside `_login_lock`. Calls at once already share one login, and the file is a few dozen bytes.
  `/code-review` raised this as a nit, and I kept it.

## Tests and checks

Tests were committed before the code they guard, in separate commits: `5bf1b87` → `92263f4`, `057b281`/`5b53d8c` →
`020c077`, and `7057265` → `8c36182`.

- **New: `tests/identity_and_secrets/placed_file/test_read_placed.py`.** The moved contract is the same object
  through `landlord`. A value is given, and given with its shape. Four values are not fully of the shape. Each failed
  read gives its reason and never the value or a path, with one read each. A real `PlacedFile` (mode `0o400`) is read
  at each call. `read_credential` keeps its wording.
- **New: `tests/checks/test_secret_shapes.py`.** The list holds `BWS_ACCESS_TOKEN` once, the pattern's text is
  unchanged, and a made-up token matches and is redacted.
- **New: `tests/modules/bitwarden/test_placed_token.py`.**
  - A good token logs in, through the fake source and through a real `PlacedFile` (`0o400`).
  - The token is read at login, not when the store is built. A counting source shows 0 reads, then 1, then still 1.
  - A token rotated in place, changed between a failed call and the next login, is the one sent: the logins are
    `[old, new]`.
  - Not there, couldn't check, a raising source, a non-answer, and a value not of the BWS shape each fail as
    `Unusable`. Each reaches the caller as couldn't check with its exact reason, no value, no login, and no SDK
    built.
  - `Account.get` raises `Unusable`.
  - `reason` redacts a BWS-shaped text.
- **`tests/modules/bitwarden/test_rule_23.py`** gains `test_rule_23_no_attribute_of_the_account_holds_the_token_after_a_login`.
- **New: `tests/modules/bitwarden/test_rule_26.py`.** The account holds the source, never a value. No part offers the
  token.
- **New: `tests/change_manager/test_placed_credential.py`.**
  - A good credential is sent in its header, through the fake and through a real `PlacedFile` (`0o400`).
  - It is read once per read, answer, and acceptance, never at construction.
  - A rotated value is sent on the next call.
  - Each of the four failed reads gives couldn't check with its exact reason for a read, an answer, and an
    acceptance. Nothing is sent: the recording instance's `sent` list stays empty.
- **`tests/change_manager/test_rule_23.py`** gains two tests. The "reply holds a secret" check finds the rotated
  credential read for that call. No attribute of the caller, apart from the outbound guard, holds the value.
- **New: `tests/change_manager/test_rule_26.py`.** The caller holds the source, never a value, and offers only
  `accept`, `answer`, and `read`.
- **Targeted runs, before the final check:**
  - `tests/identity_and_secrets` with `tests/checks/test_secret_shapes.py`: 3,362 passed.
  - `tests/modules/bitwarden`: 266 passed.
  - `tests/change_manager`: 813 passed, including `test_light_import`, so the caller still pulls in nothing heavy.
  - `ruff check`, `ruff format --check`, and `pyright` on the changed sources are clean.
- The full suite ran only for the final `make check`. See "Final check": CI passed on `4da1270` with 17,029 tests
  collected.

## Reviews

- **`/code-review` (high).**
  - One important finding: a 140-character line in `change_manager/__init__.py`. Fixed in `de30f65`.
  - Three nits:
    - Change Manager's credential has no shape check. Kept, by HQ's call, and a comment now says why.
    - The file is read under the login lock. Kept; see "Small choices".
    - The constructor's `read` check is duck-typed. Kept, to match `LandlordCaller`.
- **`code-standards risk`: `high-risk`** (secrets and auth paths), so I ran `vendor-review`.
- **`vendor-review`: not approved.** The run completed, with 2 of 2 seats succeeding and agy off by configuration. It
  ran on `d175bc7`, diff sha256 `a5dd4359…`.
  - Claude approved. Codex said needs-attention, with one kept finding and none dropped.
  - **[high] Change Manager forwards credentials meant for other services** (`src/sds/change_manager/caller.py:172-175`,
    Codex): *reproduced*. A placed source that gives a landlord-shaped value is sent in `X-Change-Manager-Credential`.
    - Reproduction: `<review dir>/repro/test_cm_forwards_landlord_shaped.py`, run with
      `PYTHONPATH=. uv run --frozen pytest --rootdir . <file>`. It fails with
      `assert ['sdsl_made-u...'] == []` (three sends).
    - This is the behavior HQ chose: no shape check for this credential in this piece. It would bite only if the
      wiring pointed Change Manager at another value's path.
    - I didn't change the code against the handoff. It's under Concerns, with the fix I'd suggest.

## Files changed

- `src/sds/identity_and_secrets/placed_file.py`, `landlord_replies.py`, `landlord.py` (an import and a comment), and
  `__init__.py` (docstring)
- `src/sds/checks/secret_shapes.py` (the one constant)
- `src/sds/modules/bitwarden/account.py`, `store.py`, `writer.py`, and `temporary.py`
- `src/sds/change_manager/caller.py` and `__init__.py` (docstring)
- Tests: under `tests/identity_and_secrets/placed_file/`, `tests/identity_and_secrets/landlord/` (imports, and rule
  26's change), `tests/modules/bitwarden/`, `tests/change_manager/`, and `tests/checks/test_secret_shapes.py`
- This report

## Self-review

- No attribute of `Account` or `Caller` holds a value; the tests show this. The value is a local of one login or one
  call.
- Every failed read becomes the existing couldn't-check answer, and no new outcome, setting, or entry kind was added.
- Every reason is a fixed phrase, or a fixed phrase plus an exception's type name.
- No log line was added. The caller's existing log line still carries only the path, the status, and the answer.
- `read_credential` keeps its behavior: every landlord test passes with its assertions unchanged.
- No file outside the handoff's list changed.

## Concerns

- **Change Manager's credential has no shape or kind check.** Vendor review reproduced this.
  - Until the piece that makes the credential declares its shape, a wiring mistake that points Change Manager at the
    landlord credential's or the Bitwarden token's path would send that secret to the instance in the header.
  - Suggested follow-up, in the piece that declares the shape: pass the shape to `read_placed` in the caller. Until
    then, refusing any value that `kinds_in` recognizes would cover the mix-up. HQ's call.
- **Follow-up from HQ's answer:** the landlord credential's own guard moves to the wiring piece. That piece needs a
  test that only `identity_and_secrets/` builds a `PlacedFile` from the landlord credential's path.
- **Other follow-ups, from the handoff:**
  - the fixed paths, and checking a placed path's parent directories (sds #222's follow-up);
  - Change Manager's credential's shape and generation;
  - building the store, writer, temporary part, and caller in the wiring.
- **The handoff's Standards section and the vendor-review tool disagree** on where the review directory goes (see
  Departures).
- **Local PostgreSQL:** see "Final check".

## Rules followed

- **1, 2, 7, 8, 31 (Decide):** don't apply. The change makes no decision or approval and changes no directive. It
  only changes how a credential reaches the caller that sends an approval.
- **5, 6:** don't apply. No stage flow or stage record changes.
- **21:** each placed read is one local file read with no wait, and a failed read is an answer, never a hang.
  Repeating a call reads the source again, which is harmless.
- **25:** the caller's permit and the store's IDs are unchanged. A failed read sends nothing, so no module acts on
  anything.
- **30:** a placed value is outside data, and it's checked before use. It must be a `CredentialAnswer`, the value
  answer, and for Bitwarden of the BWS shape. Anything else couldn't check.
- **9, 10, 27, 34, 36, 37:** don't apply. Nothing touches Verify, Release, acceptance, rollback, or a model's budget.
- **11, 28:** don't apply. Nothing writes to the record.
- **12:** each client's account still reads only its own token, now from its own placed source, so one client's token
  can be rotated in place alone.
- **18:** unchanged. No part gains the hosting credential, and the landlord credential's reader is unchanged.
- **19:** doesn't apply.
- **23:** the token and the credential go from the placed file to the SDK login or the header and nowhere else. No
  attribute, reason, `repr`, or log holds them (the rule 23 tests in both areas). Reasons are redacted by shape.
- **24:** doesn't apply. Making rotation in place possible helps it, but no rotation logic is added.
- **26:** each part holds only the source, never the value (the rule 26 tests). The landlord test's allowed homes are
  the three parts that read a placed value, by HQ's answer.
- **14, 15, 33:** the paths stay the wiring's, and no instance-specific code is added. No dependency is added.
- **35:** doesn't apply.

## Build qualities

1. One home: the placed contract and `read_placed` are in `placed_file`, and the BWS shape is in the shapes list.
   `Account.reason` redacts by that list, and `read_credential` reuses `read_placed`.
2. Every failed read is couldn't check, never fine.
3. `read_placed` is one small function, and each changed part does the same job as before.
4. `PlacedCredential` is the stated contract, and `read_placed` checks each answer's type.
5. Behavior tests use a counting fake and real `0o400` files, and they run in `make check`.
6. Nothing dead stays: the scrub by token and `CredentialAnswer`'s old home are gone.
7. Each changed module's docstring says where its value comes from now.
8. Ruff, pyright, the areas check, the words check, and the secrets check run in `make check`.

## Standards followed

- **Code Brain 4 (never swallow):** a raising source becomes a reason naming only the error's type, with a comment
  saying why, in `read_placed`.
- **Code Brain 5 (never log or echo secrets):** no reason, `repr`, or exception text holds a value, as the tests
  show. Reasons are redacted by shape.
- **Code Brain 3 (structured logs):** no log line was added.
- **Security standards (BWS):** every test value is made at run time, and none is a real credential. No token is
  written into a tracked file: the made-up BWS-shaped token is built by f-string at run time.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff and format are clean, and no suppression
  comment was added. `make check` is the gate, and tests run on real files where it matters.

## Final check

- **CI, on `4da1270`:** the `make check` job of run 49634898069 on PR #223 passed. It gave
  `tests: passed (17029 tests collected, 17029 passed …)`, `recorded failures: 0 failed`, and `all checks: passed`.
  - That's 42 more tests than the 16,987 expected at `8202bc9`.
  - The merge of `origin/main` before the push brought nothing in.
  - The commits after `4da1270` change only this report and put back HQ's answered question file. No code or test
    changed after it.
- **Locally, on `8b4c070` (the report commit):** I ran
  `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_580 make check`. It ended `all checks: failed: types,
  tests`.
  - **Types:** pyright refused `"…" not in reason` in `test_read_placed.py` while `reason` is typed
    `SecretValue | str`. `4da1270` adds `assert isinstance(reason, str)`, and pyright on `src` and `tests` is then
    clean.
  - **Tests:** 17,029 were collected. The one named failure is
    `tests/checks/test_make_check.py::test_the_clean_tree_is_passed`, which comes from this machine's PostgreSQL and
    not from the change. Its `pg_hba.conf` trusts only `devon` over TCP, so the roles the record's tests create fail
    with `fe_sendauth: no password supplied`, as W-579's report found too. I didn't change the server's
    configuration. CI is the proof for the tests.
  - Every other check passed: lint and format (1283 files), areas (1284 files), words (1293 files), secrets (1535
    files, 3225 versions of files, 261 commits), secret files, pins, exception text, and recorded failures
    (0 failed).
- **Test database:** I created `sds_test_hq_w_580` with `createdb`, and dropped it when I finished. I also deleted the
  throwaway files under `/tmp`. The vendor review's directory, with its reproduction, is left under
  `~/.cache/code-standards/review/vendor-review-ky1devvx` for HQ to read.
