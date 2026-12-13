Outcome: done

# Report: the head read with no commit, for Make (piece L5b2c2a)

Worker W-566. Branch `hq/p2-s4-head-read-at-make`, based on `origin/main` at `d7d860b` (#206), which
was still the head of `origin/main` when I merged it before the push.

## What I built

`src/sds/modules/github/head_call.py` now holds the head read's second shape, beside the first:

- `ask_no_commit()` returns the ask with no commit, the empty JSON object `{}`.
- `asked_either(text)` is the station side. It returns the commit an ask about a commit names, or
  `None` for the ask with no commit. Any other shape (other keys, a `commit` that isn't a commit,
  text that isn't one JSON object) raises `ValueError` in fixed words. **The choice:** one function
  that returns the commit or None, so a station that answers the call reads either ask without
  trying one reader and then the other. `asked(text)` keeps its signature and behaviour. It now
  calls `asked_either` and refuses the None case, so the ask's parsing has one home.
- `reply_no_commit(read)` gives the reply's text with no commit: `{"answer":…}`, plus `"head"`
  only when the answer is the answer. Like `reply`, it refuses with `ValueError` a value that isn't
  a `GitHubAnswer`, and an answer of not there. Both build their text with the shared `_written`.
  `reply`'s text is byte-for-byte what it was (`commit`, `answer`, then `head`).
- `read_reply_no_commit(text)` is the strict reader that gives `GitHubAnswer[str]`. It shares
  `_answer_in` (the answer, refusal of not there, and the exact key set for the answer) and
  `_head_read` (the `GitHubAnswer` it gives) with `read_reply`. Each reader passes its own asked
  keys (`{"commit"}` or none), so each refuses the other shape's reply with "the reply's keys
  aren't the head read's for its answer".
- I rewrote the module docstring. Release and Watch and report ask about a commit they hold, and
  the reply echoes it. Make asks with none, and the reply holds no `commit`.
- I removed `REPLY_KEYS` and `WITH_HEAD`. Nothing outside the module used them, and `_answer_in`
  now builds the key set (build quality 6). `ASK_KEYS` stays because tests in Release and Watch and
  report read it.

**Nothing calls the new shape yet.** Until Make's stage arrives (L5b2c2), its only callers are the
tests in `tests/modules/github/head/`.

## Tests and checks

- I committed the tests first, in `04b25f4`, and ran them before the code existed: collection
  failed on the missing names. The code is in `7460ac4`. A follow-up fix to one test's helper call
  (`body(commit=MARKER)` instead of a duplicate keyword) went into the code commit.
- New file `tests/modules/github/head/test_head_call_no_commit.py` covers:
  - the ask's exact text, `{}`;
  - the station reading each shape, and refusing other keys, a `commit` with a branch, a bad
    commit, `[]`, `""` and `None`;
  - the round trip of `reply_no_commit` and `read_reply_no_commit` for the answer and for couldn't
    check;
  - the exact reply texts and the key set for each answer;
  - `reply_no_commit` refusing values that aren't a head read's answer;
  - each reader refusing the other shape's reply, checked against the fixed words;
  - a sample of the fixed refusal words.
- `test_rule_23.py` has two new tests: the no-commit reply and the no-commit read never hold the
  read's reason.
- `test_rule_30.py` has a new table, `MALFORMED_NO_COMMIT`, with 28 cases, each refused with
  `CouldntCheck` without repeating the marker, the other commit, or the capitalised head. Among
  them:
  - a reply with a commit, for the answer and for couldn't check;
  - not there, with and without a head;
  - the answer with no head;
  - an extra key, a reason, or a branch;
  - a head that isn't a commit, in capitals, not text, or a list;
  - text that isn't one JSON object, a NaN constant, a duplicate key, and deep nesting.

  There is also a well-formed read. The existing table already refuses a no-commit reply in the
  commit reader ("no commit"), and the new file checks that refusal again against its fixed words.
- No existing test or assertion changed.
- `uv run pytest tests/modules/github/head`: 132 passed. `uv run pytest tests/release
  tests/watch_and_report tests/orchestrator/watch_and_report tests/modules/github`: 2,883 passed
  (with `SDS_TEST_DATABASE` on my own `sds_test_hq_w_566`).
- `ruff check` and `ruff format --check` on the changed files: clean.
- `code-standards risk --repo .`: `normal`, so no vendor review was needed.
- `/code-review` (medium) gave two nits, both left as they are:
  1. `read_reply`'s refusal "the reply is about a commit that isn't Release's" names Release, but
     Watch and report calls it too. The text predates this piece, and the handoff keeps the commit
     shape exactly as it is, so I didn't change it. A later piece could reword it.
  2. `asked` is typed `text: str` but `asked_either` takes `text: object`. I kept `asked`'s existing
     signature unchanged. `asked_either` takes `object` because `json_object` checks the type, and
     a test passes `None`.
- Final `make check`: see "Final check" below.

## Files changed

- `src/sds/modules/github/head_call.py`
- `tests/modules/github/head/test_head_call_no_commit.py` (new)
- `tests/modules/github/head/test_rule_23.py` (tests added)
- `tests/modules/github/head/test_rule_30.py` (tests added)
- this report

## Self-review

- The commit shape is unchanged: the same ask text, the same reply text byte for byte, the same
  refusals in the same order (keys before the commit comparison). All 2,883 tests in Release,
  Watch and report, and the GitHub module pass unchanged.
- The answer parsing has one home (`_answer_in`, `_head_read`, `_written`), and every function
  stays short.
- Each refusal is fixed text. None repeats an ask or a reply.

## Concerns

- None blocking. `asked_either` reads `{}` as the no-commit ask. A station must therefore not
  assume an ask under this call's name always holds a commit. `asked` still refuses `{}` for
  callers that expect one.

## Rules followed

- **5 (the flow runs one way):** doesn't apply. This piece is a module call's text and doesn't
  move work between stages.
- **6 (every stage is accounted for):** doesn't apply yet. Make's record of its stage is L5b2c2.
  This piece gives that stage its start commit.
- **11 (the record names who acted):** doesn't apply. Nothing here writes to the record. The reply
  goes into the record through the existing call path, which names the module.
- **13, 34, 37:** don't apply, because no model is called.
- **21 (work never waits silently; a retry is safe):** `ask_no_commit()` is the same text every
  time, and the same answer gives the same reply text (`test_the_exact_texts`), so asking again is
  harmless. Time limits belong to the stage (L5b2c2).
- **23 (a secret never appears in a log or the record):** the reply holds only `answer` and `head`,
  never the read's reason. Held by
  `test_rule_23_a_reply_with_no_commit_never_holds_the_reads_reason` and
  `test_rule_23_a_read_reply_with_no_commit_never_holds_the_reads_reason`.
- **25 (a module acts only on what its piece of work names):** the ask names nothing beyond the
  read. The repository is the station's, and the ask holds no other key (the station refuses any).
  Held by `test_the_station_refuses_an_ask_of_another_shape`.
- **28 (SDS only adds to the record):** doesn't apply. Nothing here writes to the record.
- **30 (everything from outside is checked):** `read_reply_no_commit` is strict. Held by
  `test_rule_30_a_reply_with_no_commit_of_any_other_shape_is_couldnt_check` and
  `test_rule_30_a_well_formed_reply_with_no_commit_is_read`. The cross-shape refusals are in
  `test_head_call_no_commit.py`.
- **35 (the Warden's stop):** doesn't apply. This is text parsing and acts on nothing.

## Build qualities

1. **One home:** the second shape sits in `head_call.py`, and the answer parsing and reply writing
   are shared helpers. `asked` is built on `asked_either`.
2. **Couldn't check:** a reply of couldn't check gives `Read.COULDNT_CHECK` with `COULDNT_READ`,
   never the answer. A malformed reply raises `CouldntCheck`.
3. **Small parts:** each function is a few lines and does one job.
4. **Stated contract, checked:** the module docstring states both shapes, and the tests check each
   one exactly, including the exact texts.
5. **Tests prove behaviour and run:** they ran red before the code and green after.
6. **Nothing dead:** `REPLY_KEYS` and `WITH_HEAD` were removed when they stopped being used.
7. **Documents match the code:** the docstring is rewritten for both shapes.
8. **Checked by a machine:** the rule 23 and rule 30 tests run in `make check`.

## Standards followed

- **Code Brain 4 (no silent swallow):** `asked_either`'s one catch turns `CouldntCheck` into a
  `ValueError` with the same fixed reason, as `asked` did before. Nothing else is caught.
- **Code Brain 5 (never echo secrets or bodies):** every refusal is fixed text. The rule 30 tests
  check that no reason holds the reply's marker, the other commit, or the capitalised head.
- **Code Brain 3 (structured logs):** no log line was added.
- **Linting and formatting, CI gate, testing strategy (`STANDARDS.md`):** Ruff passes, and the tests
  were written first in their own commit. The final `make check` passed: see below.
- The handoff's standards covered everything this change touches.

## Final check

- **`make check` locally**, on the merged branch with the report committed (`ddb2f75`), with
  `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_566`, a database I created with
  `createdb`:
  - lint, format, and types: passed (1209 Python files).
  - areas: passed (1210 files of code).
  - words: passed (1219 files).
  - secrets: passed (1446 files, and 2987 versions of files and 237 commits).
  - secret files, pins, and exception text: passed.
  - `recorded failures: 0 failed`.
  - tests: failed, with **15,843 collected** and 14,691 passed. Every failure is this host's
    `fe_sendauth: no password supplied`: `pg_hba` admits only the `devon` role over TCP, so the
    record tests' own role logins fail. Earlier workers reported the same problem. It is the same
    1,152 failures as #206's local run (15,674 collected, 14,522 passed).
- **CI on PR #208** (run 49061679837, `make check`: success), from its log:
  - tests: passed, **15,843 collected, 15,843 passed** (15,674 at #206, +169).
  - `recorded failures: 0 failed`.
  - areas: passed (1210 files of code).
  - words: passed (1219 files).
  - secrets: passed (1446 files, and 2987 versions of files and 238 commits).
  - `all checks: passed`.
- `origin/main` was still at `d7d860b` when CI finished, so the branch is up to date with it.
- Cleanup: the throwaway logs were in `/tmp`, not the worktree, and are deleted. I left my test
  database `sds_test_hq_w_566` in place for reruns.
