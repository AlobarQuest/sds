Outcome: done

# Report: the running-commit read (step 4, Release's module; D-140 A, D-142 D)

Worker W-498, branch `hq/p2-s4-running-commit-read`, from `0b435fe`, with `origin/main` (`b635299`)
merged in.

## What I built

The module `src/sds/modules/running_commit/`, laid out as `modules/alert_hub/` is:

- `reader.py`: `RunningCommitReader(host, path, outbound, *, timeout)`, with one public method,
  `read() -> RunningCommitAnswer`.
  - Construction refuses a host that isn't the guard's `HOST` shape, a path that isn't its `PATH`
    shape, and a timeout `seconds()` refuses, each with `ValueError`.
  - `permit_for(host, path)` allows only `GET` on that host and that path.
  - Every send passes `credential=None`, no query, and no body. The headers are `Accept` and a
    `User-Agent`. `__repr__` names only the host and path.
  - A `Refused` or `NoAnswer` from the guard is couldn't check, with the guard's reason. That
    reason names an error's type, never its text.
  - The docstring says the following:
    - The guard sends `https://` only, with no port. This is the guard's limit, not a rule about
      the footprint's address, because HTTPS for a public domain is on the model's not-settled
      list.
    - The read compares the commit with nothing. That comparison, and waiting out a rolling
      deploy, are the join's.
    - The read adds no tries beyond the guard's.
- `replies.py`: `COMMIT_FIELD: Final = "revision"`, the one place the literal is written, and
  `answer_from(reply)`, the rule 30 check.
  - Reported needs all of these: status 200; a body that is one JSON object; each key named once;
    no `NaN` or `Infinity`; the field the model names; and text matching `sds.checks.word_list.COMMIT`
    (imported, not copied).
  - Other fields are ignored.
  - Any other status, 503 included, is couldn't check. The docstring says 503 stays couldn't check
    until Release's health check settles whether a 503's commit counts.
  - The JSON object reader is this module's own small one (choice 7).
- `answers.py`: the `Report` enum, with `REPORTED` and `COULDNT_CHECK`, and `RunningCommitAnswer`.
  `__bool__` raises on both. `__post_init__` enforces three shapes:
  - Only reported gives a commit, and it's always 40 lowercase hex.
  - Couldn't check gives a non-blank reason.
  - Reported gives no reason.
- `src/sds/modules/__init__.py` gains one "Takes in" sentence and one "Gives out" sentence (choice 9).
- `src/sds/checks/word_exceptions.toml` gains one `[[exception]]` for
  `COMMIT_FIELD: Final = "revision"` (choice 8, as HQ answered).

Nothing calls the reader yet. Its tests use a fake app that stands where the HTTPS sender stands,
under the real `Outbound` guard.

### Choice 8: an accepted departure from the name `REVISION_KEY`

The handoff named the constant `REVISION_KEY`. The words check splits identifiers on underscores,
so every import and use of that name was flagged (10 lines in three files), beyond the one
allowed entry. I stopped and asked
(`docs/superpowers/reports/p2-s4-running-commit-read-question-answered.md`). HQ chose option A: rename
the constant to `COMMIT_FIELD`, keeping the literal as D-142 names it. The entry stays one
`[[exception]]`, with `phrase = "COMMIT_FIELD: Final = \"revision\""`, the same file, and the same
reason. Every use and test imports `COMMIT_FIELD`. After the rename, the words check flags nothing.

### Small choices I made

- **Duplicate keys and constants are refused at every depth, not only at the top.** One test
  covers a duplicate key inside another field. Choice 5 makes "no constant JSON doesn't have" a
  check on the body. That check can only ever fire inside another field, since the named field
  must be text. So the body-wide checks, uniqueness included, outrank "other fields are ignored,
  whatever they hold". The five existing copies do the same.
- **A body that isn't UTF-8 is couldn't check.** `json.loads` raises `UnicodeDecodeError`, which is
  a `ValueError`.
- **The path isn't resolved at construction.** A path of the guard's shape that holds dot segments,
  such as `/status/../api/health`, is accepted. The guard then refuses it before sending, because
  the permit is asked about the resolved path. The "guard refusing" test uses this case.
- **The read doesn't catch `ValueError` from the guard.** The guard raises it only for headers, a
  body, or a timeout of the wrong shape. The reader's headers are fixed, it sends no body, and it
  checks the timeout at construction. So a `ValueError` here would be a programming error, and it
  propagates rather than being reported as couldn't check (Code Brain 4).
- **The enum is named `Report`, and the headers include `Accept: application/json`.**

## Tests and checks run

- `tests/modules/running_commit/`: 88 tests, written before the code, which failed on import
  first. They then passed.
  - `test_reads.py`:
    - The reported case: one GET to the host and path, no query, no body, a User-Agent, and no
      Authorization header.
    - Other fields ignored.
    - The guard refusing, with nothing sent.
    - No answer from the network, after three tries.
    - Construction refusing a host, path, or timeout of another shape.
  - `test_rule_30.py`: one test for each reply check:
    - A status other than 200: 201, 204, 404, 500, and 503 with a well-formed commit (the guard's
      3 tries, and no tries of the read's own).
    - An empty body, non-JSON, non-UTF-8, and not one object.
    - Two values, a key named twice at the top and inside a field, `NaN`/`Infinity`, and deep
      nesting.
    - A body past the sender's limit, and a missing field.
    - A value that isn't text, uppercase hex, the wrong length, and another character.
    - The well-formed case.
  - `test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py`, `test_rule_26.py`, and
    `test_answers.py`: see "Rules followed".
- `uv run ruff check` and `ruff format`: clean.
- `code-standards risk --repo .`: `normal`, so `vendor-review` wasn't needed.
- `/code-review` (medium) on `origin/main...HEAD`: no runtime-breaking finding. It made two nits:
  - The question file reads as an open question. It's HQ's record of the question and its answer,
    and this report records the outcome, so I left it as written.
  - `read()` doesn't catch the guard's `ValueError`. That's deliberate, as described in the
    preceding section.
- `make check`, locally with `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_498`: see
  "Proof".

## Proof

- **Local:** `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_498 make check` on `573b1e7`
  passed with `all checks: passed`, with the following lines:
  - `lint`, `format`, and `types`: each `passed (757 Python files)`.
  - `tests: passed (9863 tests collected, 9863 passed)`, of which 88 are in
    `tests/modules/running_commit/`.
  - `recorded failures: 0 failed`.
  - `areas: passed (758 files of code)`.
  - `words: passed (766 files)`.
  - `secrets: passed (920 files, and 1756 versions of files and 166 commits)`.
- **CI:** run `48570417918` on PR #135, at `573b1e7`, passed with `all checks: passed`, with the
  following lines from its log:
  - `tests: passed (9863 tests collected, 9863 passed)`.
  - `recorded failures: 0 failed`.
  - `areas: passed (758 files of code)`.
  - `words: passed (766 files)`.
  - `secrets: passed (920 files, and 1756 versions of files and 167 commits)`.

  CI counts one more commit than the local run, because it checks out the PR's merge commit.

## Files changed

- New: `src/sds/modules/running_commit/__init__.py`, `answers.py`, `reader.py`, `replies.py`.
- New: `tests/modules/running_commit/conftest.py`, `test_answers.py`, `test_reads.py`,
  `test_rule_21.py`, `test_rule_23.py`, `test_rule_25.py`, `test_rule_26.py`, `test_rule_30.py`.
- Changed: `src/sds/modules/__init__.py` (choice 9 only) and
  `src/sds/checks/word_exceptions.toml` (choice 8's one entry only).
- Docs: this report, and HQ's `p2-s4-running-commit-read-question-answered.md`.

## Self-review

- Nothing the app sends reaches a reason or a `repr`. Reasons name a status, a fixed description of
  what's wrong, or the guard's error type. `test_rule_23.py` checks this with a marker string in six
  reply shapes.
- No retry loop in the read. The 503 test shows the guard's three tries and no more.
- No file outside the owned set changed. No dependency, setting, migration, or recorded failure was
  added.

## Concerns

- **Follow-up: six copies of the strict JSON-object read.** They are:
  - `change_manager/json_object.py`
  - `identity_and_secrets/landlord.py`
  - `instance/web/arriving.py`
  - `modules/github/_call_json.py`
  - `propose/draft.py`
  - `modules/running_commit/replies.py` (`_object_from`, `_refuse_constant`, `_once_each`), added
    here.

  Choice 7 kept them separate. They belong in one shared helper that every area may import (build
  quality 1).
- **`sds.modules.github.repository.COMMIT` and `sds.checks.word_list.COMMIT` are the same pattern
  in two homes.** I used the word list's one, as the handoff said.
- The words check splits identifiers, so any constant naming a listed word needs care. The
  handoff's pre-authorized name couldn't work. HQ's rename resolved it.
- The standards section doesn't cover an outbound read with no credential specifically. The
  secrets-handling road wasn't fetched again this session, so I followed the handoff's text.

## Rules followed

- **5 (the flow runs one way):** doesn't apply. No stage is touched, and the read returns nothing
  to Decide.
- **6 (every stage accounted for):** doesn't apply. No stage or record is touched.
- **9 (a breaking change can be rolled back):** doesn't apply. Nothing is released or rolled back.
  The read only reports a commit.
- **10 (two acceptances):** doesn't apply. No acceptance is made.
- **11 (the record names who acted):** doesn't apply. Nothing is written to the record.
- **12 and 14 (instances differ only in settings and secrets):** wait for step 6, so I wrote no
  rule test. The module is shared code that every instance would have, with nothing
  client-specific.
- **15 (one repeatable process):** waits for step 6, and no test was written.
- **18 (no instance holds the full hosting credential):** waits for step 6, and no test was
  written. The reader holds no credential at all.
- **19 (a member's app can't reach its instance):** waits for step 6, per the plan's step 3 table,
  so no test claims to hold it. The module only sends a GET out to the app and takes nothing from
  it but the reply. It opens no route the app could call. A test that the instance reaches into
  the app, and not the other way, is possible only once an instance exists.
- **21 (work never waits silently; a retry is safe):** `test_rule_21.py`. Reading twice sends two
  GETs, and each gives the same answer, for both reported and couldn't check. The timeout bounds
  every send, and tries at the module-call level are the join's.
- **23 (a secret goes from the store to the thing that uses it):** `test_rule_23.py`. No request
  holds an Authorization header, including the guard's retried GETs. Nothing the app sends reaches
  a reason or a `repr`. The reader takes and holds no secret.
- **25 (a module acts only on what its work names):** `test_rule_25.py`. A read sends one GET, to
  the host and path it was made with, and nothing else. It deletes nothing.
- **26 (only the access its job needs):** `test_rule_26.py`. The permit refuses POST, PUT,
  DELETE, another path (including a trailing slash), another host, and a host that extends its
  own, each with nothing sent. It allows only a GET on its own host and path.
- **27 (Release puts live the exact candidate Verify checked):** doesn't apply. The read compares
  with nothing, and matching the commit is the join's.
- **28 (SDS only adds to the record):** doesn't apply. Nothing is written.
- **30 (everything from outside is checked before use):** `test_rule_30.py`, one test for each
  check in choices 5 and 6.
- **33 (everything pinned):** doesn't apply. No dependency was added.
- **35 (the Warden's stop):** doesn't apply. The module acts only when a caller calls it, and the
  caller is gated.
- **36 (a rolled-back change is held):** doesn't apply. Nothing is rolled back.

## Build qualities

1. **One home:** the literal is written once (`COMMIT_FIELD`). The commit pattern is imported from
   `word_list`, and the host and path shapes and `seconds` from the guard. The JSON reader is a
   seventh copy by HQ's choice 7, named as a follow-up.
2. **Couldn't check is never fine:** `Report` has two answers, neither readable as true or false.
   `test_answers.py` shows `__bool__` raising and wrong shapes refused.
3. **One part, one job:** three small files, each under 80 lines.
4. **A stated contract:** `RunningCommitAnswer.__post_init__` enforces the answer's shape, and the
   area statement in `modules/__init__.py` gives what the read takes and gives.
5. **Tests prove behavior:** 88 tests through the real guard, written first.
6. **Nothing dead:** every function is used. No commented-out code.
7. **Documents say what the code does:** the docstrings match the tested behavior, including 503
   as couldn't check and the guard's HTTPS limit.
8. **Checked by a machine:** the words, areas, and secrets checks ran on the change in
   `make check`.

## Standards followed

- **Code Brain 5 (BLOCK, never echo secrets):** the reader holds none and sends none. It never
  echoes the app's body, and `test_rule_23.py` checks reasons and `repr`.
- **Code Brain 4 (BLOCK, never swallow):** both `except` clauses turn the error into a named
  couldn't-check answer, with a comment saying why it isn't swallowed. `ValueError` from the guard
  propagates.
- **Code Brain 3 (BLOCK, structured logs):** no log line was added.
- **Code Brain 8 (WARN, no internals in an answer):** reasons name the error's type
  (`TimeoutError`, `BodyTooLarge`), never its text. The tests check that the made-up error text
  is absent.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** Ruff is clean. `make check`
  runs locally and in CI. Tests sit by area, with rule tests named `test_rule_<n>`.
