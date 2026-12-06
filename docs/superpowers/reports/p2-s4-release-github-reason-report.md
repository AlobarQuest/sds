Outcome: done

# Report: the write's reply carries GitHub's reason (step 4, Release; D-127, piece 1a)

Worker W-473, branch `hq/p2-s4-release-github-reason`, base `91cfb38`. `origin/main` had no new
commits at the final merge.

## What I built

Each of the following items follows one of HQ's choices.

1. **One field, one home.** `PutAnswer` gains `githubs_reason: str | None = None`.
   `__post_init__` allows it only on `why is Why.GITHUB`. It must be text that fullmatches
   `GITHUBS_REASON`; anything else raises `ValueError` with fixed words. `GITHUBS_REASON` moved
   from `writer.py` to `write_answers.py`, and the writer and `put_call` import it.
2. **The writer fills it.** `_githubs_reason` returns the message or `None`. `_refusal` still
   builds its `reason` text from the raw message, as before. Both `Why.GITHUB` paths, the case told
   and the "branch couldn't be read" case, pass the message to `_refused`. `_refused` gives it as
   `githubs_reason` only when scrubbing the token changes nothing; otherwise it gives `None`.
   `Why.BRANCH_MOVED` and `Why.CANDIDATE` never pass it.
3. **The "branch couldn't be read" case** stays refused with `Why.GITHUB`, and its `reason` still
   says the case couldn't be told.
4. **The reply.** `put_call.reply` writes `githubs_reason` only when the answer holds one.
   `read_reply` accepts the key set `WITH_GITHUBS_REASON` only on a refused reply. It resolves `why`
   first, then accepts the key only for `Why.GITHUB`. It checks that the value is `str` and
   fullmatches `GITHUBS_REASON`. Any other placement, type, or shape raises `CouldntCheck` with a
   fixed reason that never repeats the text. `PutAnswer.reason` from `read_reply` stays
   `why.value`.
5. **Documents.** I rewrote the `put_call.py` module docstring and the `put_call` line in
   `modules/github/__init__.py`. I also updated the docstrings of `write_answers.py` (module and
   `PutAnswer`) and of `writer._refusal` and `_githubs_reason` to match the code (build quality 7).
6. **Tests.** I wrote each test before the code it guards and confirmed it failed first.
   - `tests/modules/github/put/conftest.py`: `GITHUBS`, an answer
     `"refused: GITHUB, with GitHub's reason"` in `ANSWERS`, and the helper `refused_by_github`.
   - `put/test_rule_23.py`: the two tests still assert `MARKER` (SDS's `reason`) never reaches the
     reply. The expected keys gain `githubs_reason` for an answer that holds one.
   - `put/test_put_call.py` adds four tests:
     - Each answer comes back with its `githubs_reason` or `None`.
     - A GitHub refusal round-trips to an equal `PutAnswer` with the field, and the reply's JSON
       holds the message.
     - A GitHub refusal without the field round-trips without it.
     - The same message gives the same text, and a different message or none gives different text.
   - `put/test_rule_30.py` adds twelve refused shapes: the key on done, already there, couldn't
     check, `BRANCH_MOVED`, and `CANDIDATE`; and a value that's too long, empty, on two lines, not
     printable ASCII, a number, a list, or JSON `null`.
   - `writes/test_writes.py`:
     - Asserts `githubs_reason` on both `Why.GITHUB` paths, and `None` for a body with no message
       or a deeply nested body.
     - Asserts it's absent on `BRANCH_MOVED`, even when GitHub's message is in the reason.
     - Adds ten wrong-shape `PutAnswer` cases and a test that a GitHub refusal may hold `None`, a
       message, or 200 characters.
   - `writes/test_rule_30.py`: a message that doesn't match gives `None`, and a short plain message
     is given.
   - `writes/test_rule_23.py`: a message that echoes the token gives `None` on both `Why.GITHUB`
     paths. The test asserts that the message fullmatches `GITHUBS_REASON`, so the scrub is what
     it tests.
   - `tests/release/test_rule_23.py` gains one test, parametrized over every secret sample that
     fits `GITHUBS_REASON` (7 of 7). The test runs through `releasing`, the conveyor, so the reply
     reaches the record through `_keep`. `AtRelease` builds the record by hand and bypasses
     `_keep`, so I didn't use it. The work stops at the record's screen: the reason names the kind
     only, Release has no `Replied`, and nothing kept holds a shape.

`release/stage.py` didn't change, and it still raises `NotBuiltError` for `Why.GITHUB`.

## Tests and checks run

- `make check` with `SDS_TEST_DATABASE` naming my own database, `sds_test_hq_w_473`:
  - `tests: passed (8808 tests collected, 8808 passed …)`. The base was 8,764, so this change adds
    44.
  - Final line: `all checks: passed`, on the tree with this report committed.
- No timing-only failure happened, so nothing needed a rerun.
- Mutations: I applied each one alone, ran `tests/modules/github` and `tests/release`, and
  restored the file. After all three, the 858 tests in those paths passed.
  1. **Allow `githubs_reason` on `BRANCH_MOVED`** (`write_answers.py`). It's caught by
     `tests/modules/github/writes/test_writes.py::test_an_answer_of_the_wrong_shape_is_refused[fields12]`.
  2. **Drop the scrub of the message** (`writer.py`: `githubs_reason = message`). It's caught by
     `writes/test_rule_23.py::test_rule_23_githubs_reason_that_echoes_the_token_is_given_as_none`
     for both the case told and the case untold, and by
     `test_rule_23_a_refusal_that_echoes_the_token_never_repeats_it` for 401, 403, 422, and 409.
  3. **Let `read_reply` accept a value that doesn't fullmatch `GITHUBS_REASON`** (type check
     only). It's caught by `put/test_rule_30.py::test_rule_30_a_reply_of_any_other_shape_is_couldnt_check`
     for too long, empty, on two lines, and not printable ASCII.
- `code-standards risk --repo .` gave `normal`, so I didn't run `vendor-review`.
- `/code-review` (medium) found three nits, and I applied two:
  - I reworded `put_call`'s docstring to say the writer keeps the message only when it doesn't hold
    the token, because `read_reply` doesn't check for the token.
  - The Release test now runs over every fitting secret sample, instead of taking index 2.
  - I didn't apply the third nit, because GitHub's reason may be all spaces. For more information,
    see the "Concerns" section.

The PR's CI result is on the PR.

## Files changed

- `src/sds/modules/github/write_answers.py`
- `src/sds/modules/github/put_call.py`
- `src/sds/modules/github/writer.py`
- `src/sds/modules/github/__init__.py` (the `put_call` line only)
- `tests/modules/github/put/conftest.py`, `test_put_call.py`, `test_rule_23.py`, and `test_rule_30.py`
- `tests/modules/github/writes/test_writes.py`, `test_rule_23.py`, and `test_rule_30.py`
- `tests/release/test_rule_23.py` (one added test, its imports, and its `FITS` list)
- `docs/superpowers/reports/p2-s4-release-github-reason-report.md`

## Self-review

- `PutAnswer.reason` from `read_reply` is still SDS's own words. GitHub's message reaches the reply
  only as `githubs_reason`, and the existing `MARKER` tests still pass unchanged.
- `read_reply` raises `CouldntCheck` itself for a bad `githubs_reason`, so `PutAnswer`'s
  `ValueError` never escapes it (mutation 3 shows this). Every fixed reason is a constant string.
- `_keys` returns the allowed key sets as a tuple, which keeps a single check of
  `set(body) not in _keys(put)`.
- Small choices the model leaves open:
  - `_refused` takes the message as an optional fourth argument rather than a separate method.
  - The constant is named `WITH_GITHUBS_REASON`, after `WITH_WHY`.
  - The Release test uses the `SECRET_SAMPLES` ids by kind, not by value.

## Concerns

- **Stale test docstring outside my scope.** The module docstring of
  `tests/release/test_rule_23.py` says no entry holds "any of GitHub's words". After this change, a
  `Replied` entry holds GitHub's bounded message on a GitHub refusal. The handoff gives me "an
  added test only" in that file, so I left the docstring. It needs a rewrite in 1b or 1c, or by HQ
  (build quality 7).
- **GitHub's reason may be all spaces.** `GITHUBS_REASON` accepts 1 to 200 printable ASCII
  characters, which includes a string of only spaces. I moved the pattern unchanged, as choice 1
  says. Requiring a non-space character would change the writer's `reason` text and the handoff's
  stated bound, so that's HQ's call.
- **`read_reply` doesn't screen for secrets.** It checks only the shape. The record's screen, which
  the new Release test proves, is the guard for a secret's shape in a reply that didn't come from
  this writer.
- **The test database.** `make check` needs `SDS_TEST_DATABASE`. I created `sds_test_hq_w_473` on
  the local server, which this repository's test conftest requires. The handoff names that pattern,
  and I'm leaving the database in place for HQ's cleanup, as earlier workers did.

## Rules followed

- **Rule 5 (the flow runs one way).** No flow change; Release still raises for `Why.GITHUB` and
  nothing returns to Decide.
- **Rule 6 (every stage is accounted for).** Doesn't apply: no stage's record changes.
- **Rule 21 (work never waits silently; a retry is safe).** The write is still sent once. The
  "branch couldn't be read" case stays refused, and a retry reads the branch again.
- **Rule 25 (a module acts only on what its work names).** The writer's permit and requests
  didn't change.
- **Rule 30 (everything from outside is checked before use).** `read_reply` checks
  `githubs_reason`'s placement, type, and shape, and refuses anything else as `CouldntCheck`.
  `PutAnswer` refuses it on any other case or shape. The writer keeps GitHub's message only when
  it fullmatches `GITHUBS_REASON`.
- **Rule 9 (a change that breaks the app never rolled out).** Doesn't apply: no rollout behavior
  changes.
- **Rule 10 (two acceptances).** Doesn't apply: acceptance isn't touched.
- **Rule 27 (Release puts live the exact candidate).** Unchanged. The reply still names the
  candidate and verified commits, and `read_reply` still refuses others.
- **Rule 36 (a rolled-back change is held).** Doesn't apply.
- **Rule 11 (the record names who acted).** Unchanged: the `Replied` entry names the module as
  before.
- **Rule 28 (the record is only added to).** Unchanged. A secret-shaped reply is refused at add,
  and the work is stopped with a new entry.
- **Rule 18 (no instance holds the full hosting credential).** Doesn't apply.
- **Rule 23 (a secret never appears in the record).**
  - The writer scrubs the token and gives `None` when scrubbing would change the message.
  - The record's screen stops work whose reply holds a secret's shape, naming kinds only. The new
    Release test proves this for each fitting sample.
  - `reason` never reaches the reply.
- **Rule 35 (the Warden's stop outranks everything).** Doesn't apply.

## Build qualities

1. **Every fact has one home.** `GITHUBS_REASON` lives only in `write_answers.py`, and GitHub's
   message has one field.
2. **Couldn't check is never "fine".** A reply of the wrong shape is `CouldntCheck`. The untold
   case stays refused, never fine.
3. **One part does one job.** `_githubs_reason` in `put_call` checks one key, and `_refused` builds
   one refusal.
4. **Parts talk through a stated contract, and something checks it.** The contract is the reply's
   keys and the bound on `githubs_reason`, stated in the docstring. `read_reply` and
   `PutAnswer.__post_init__` check it, and tests cover each refused shape.
5. **Tests prove behavior, and they run.** 44 tests were added, and three mutations are each
   caught.
6. **Nothing dead stays.** The `": message"` formatting moved into `_refusal`, and the old
   constant's home in `writer.py` is gone.
7. **A document says what the code does.** I rewrote the `put_call`, `__init__`, `write_answers`,
   and `writer` docstrings. One stale test docstring outside my scope is listed under "Concerns".
8. **A standard that matters is checked by a machine.** Doesn't apply: no new standard is added.

## Standards followed

- **Code Brain 4 (BLOCK), never silently swallow an exception.** Every error path gives an answer
  by name. A bad `githubs_reason` in a reply is `CouldntCheck` with a fixed reason. `PutAnswer`
  raises `ValueError`. The writer's existing `json.loads` catch still gives no message, with its
  comment.
- **Code Brain 5 (BLOCK), never log or echo secrets.** GitHub's message is scrubbed of the token (or
  dropped) and screened by the record. No refusal reason repeats the reply's text, and the
  Release test keeps the secret sample out of assertion output.
- **Code Brain 3 (BLOCK), structured logs.** Doesn't apply: no log line was added.
- **Code Brain 8 (WARN), no internals in an answer.** `CouldntCheck` reasons are fixed words that
  name what's wrong, never the value.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`.** Ruff lint and format, types,
  and tests all pass under `make check`. Tests are behavior tests, with rule tests named
  `test_rule_<n>_…` in the new structure.
