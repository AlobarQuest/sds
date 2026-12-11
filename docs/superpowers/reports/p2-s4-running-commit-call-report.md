Outcome: done

# Report: the running-commit read as a module call (p2-s4-running-commit-call)

## What I built

- `src/sds/modules/running_commit/call.py` (new), built like `identity_and_secrets/deploy_call.py`:
  - `MODULE = "running-commit"`, the station name a `ModuleCall` uses.
  - `ask(host, path)` writes `{"host","path"}` with `checks/json_text.compact_text`. A host that
    doesn't fit `outbound.HOST` or a path that doesn't fit `outbound.PATH` raises `ValueError`.
  - `asked(text)` gives `(host, path)` back. Any other shape (bytes, not JSON, a repeated key,
    extra or missing keys, a value that isn't text, a bad host or path) raises `ValueError` in fixed
    words that never repeat the ask. The read goes through `checks/json_object.object_from`.
  - `reply(host, path, answer)` writes host, path, and the answer by `Report`'s value, plus
    `commit` only when the answer is reported. It never writes a reason. Anything but a
    `RunningCommitAnswer` raises `ValueError`. The same answer gives the same text.
  - `read_reply(text, host, path)` is strict and never raises on the reply. Each of these gives
    `Report.COULDNT_CHECK` with a fixed reason from `REASONS`:
    - not an object (`NOT_AN_OBJECT`)
    - an unknown answer (`NOT_AN_ANSWER`)
    - the wrong keys for its answer (`NOT_ITS_KEYS`)
    - another host or path (`NOT_ASKED`)
    - a commit that isn't 40 lowercase hex (`NOT_A_COMMIT`)
    - a reply of couldn't check (`COULDNT_READ`)

    A host or path from the caller that isn't one raises `ValueError`. The read compares the
    commit with nothing.
- `modules/running_commit/__init__.py` gains one docstring line naming `call`.
- `reader.py`, `replies.py`, and `answers.py` are unchanged. Release, the orchestrator, the
  station, and the registration are untouched (choice 7).

## Tests (written first; they failed on collection before `call.py` existed)

- `tests/modules/running_commit/test_call.py` (new) covers:
  - the module name
  - the ask round trip, and that the ask holds only host and path
  - `ask` refusing a host with a port, an upper-case host, a bare name, and non-text, and a path
    without a leading `/`, with a query, and non-text
  - `asked` refusing extra keys, missing keys, a non-object, a repeated key, and bytes, without
    repeating the ask
  - round trips of reported (the commit) and couldn't check (`COULDNT_READ`, not the reader's
    reason)
  - the reply's exact keys for each answer
  - the same answer giving the same text
  - `reply` refusing anything but a `RunningCommitAnswer`
  - `reply` and `read_reply` refusing a bad host or path
  - 22 malformed replies giving couldn't check, with a reason in `REASONS`
  - the read comparing nothing
- `test_rule_30.py` adds:
  - each malformed call reply gives couldn't check, never raises, and has a reason in `REASONS`
    that doesn't contain the marker
  - another host, another path, an upper-case commit, a short commit, and a null commit each give
    the exact reason expected
- `test_rule_23.py` adds:
  - no malformed reply's text reaches a reason or `repr`
  - a reply's text never holds the reader's reason
- `test_rule_25.py` adds: the call asks for the named host and path and nothing else.
- `conftest.py` adds `MARKER`, `OTHER_COMMIT`, `call_reply`, and `malformed_replies(echo)`. They
  are shared by the tests above. No existing test changed.

## Checks run

- `pytest tests/modules/running_commit`: 211 passed.
- `ruff check` and `ruff format --check`: clean.
- `make check` locally: these passed:
  - recorded failures (0)
  - areas
  - words
  - secrets
  - secret files
  - pins
  - exception text

  `tests` failed locally, and only on PostgreSQL connections: `fe_sendauth: no password
  supplied`. The record's conftest creates per-run LOGIN roles that have no password. This host's
  server refuses those roles over TCP, though it accepts `devon`. No other test failed (checked by
  filtering the failures). CI is the proof (below).
- `code-standards risk --repo .`: `normal`, so no vendor review was needed.
- `/code-review` (medium) gave 3 nits:
  1. `reply` doesn't check a reported commit's shape. Not valid: `RunningCommitAnswer.__post_init__`
     already refuses a reported answer without 40 lowercase hex.
  2. `OTHER_COMMIT` was unused. Fixed: the compares-nothing test now uses it.
  3. The key check comes before the host/path check, so a couldn't-check reply about another host
     gives `NOT_ASKED`. I kept this. It is the same order as `deploy_call.read_reply`, and only a
     reply about what was asked is believed.

## Proof

- Merged `origin/main` at `2d22764` (sds #145; #146 hadn't merged). Its count was 10,643 (#145's
  final run, 48673486523).
- **CI run 48679327793**, at `3121367` (the merge plus this report), concluded success:
  `tests: passed (10766 tests collected, 10766 passed: …)`. That is 10,643 + 123.
  `recorded failures: 0 failed`, `all checks: passed`. The words and exception text checks passed
  in the same run, and also locally.
- 123 added tests: `pytest --co tests/modules/running_commit` collects 211 on this branch and 88 at
  `origin/main`.
- Locally, `tests/checks/test_make_check.py::test_the_clean_tree_is_passed` also fails. It runs
  `make check` inside itself, so it hits the same PostgreSQL login refusal. It passes in CI.

## Files changed

- `src/sds/modules/running_commit/call.py` (new)
- `src/sds/modules/running_commit/__init__.py` (one docstring line)
- `tests/modules/running_commit/test_call.py` (new)
- `tests/modules/running_commit/conftest.py` (helpers added)
- `tests/modules/running_commit/test_rule_23.py`, `test_rule_25.py`, `test_rule_30.py` (tests
  added; no existing test changed)
- this report

## Self-review

- `call.py` checks the host and path with the same `outbound.HOST` / `outbound.PATH` patterns and
  the same `ValueError` words as `RunningCommitReader.__init__`. The patterns have one home, but
  the four lines that check them are a near copy of the reader's. The handoff doesn't let
  `reader.py` change, so I left it. See concerns.
- Bytes are refused by both `asked` and `read_reply`, as `deploy_call` does. A call's text is `str`.
- Small choices I made: the reason wording, `NOT_A_COMMIT` as its own reason, the order of the
  checks (the same as `deploy_call`), and putting the shared malformed-reply table in `conftest.py`.

## Concerns

- Local PostgreSQL: the record tests can't run on this host as set up. The per-run roles have no
  password and the server refuses them over TCP. I dropped my test database. HQ may want to look at
  the host's `pg_hba` for workers.
- The host/path check is written twice: in `reader.py` and in `call.py`'s `_asking`. A later piece
  could give it one home, for example a function in `reader.py` that both use (build quality 1).

## Rules followed

- **5**: Not touched. Nothing here moves work between stages.
- **6**: Not touched. No stage record is written.
- **21**: The reply is the same for the same answer, and the ask and the read have no side effects,
  so asking again does no harm. Repeated reads and pacing are b2b's.
- **25**: The ask holds only the host and path the footprint names, and nothing else
  (`test_rule_25_the_call_asks_for_the_named_host_and_path_and_nothing_else`).
- **30**: `read_reply` checks every reply before use: the object shape, the answer, the keys for the
  answer, the host and path asked, and the commit's shape. Anything else is couldn't check, and it
  never raises (`test_rule_30_a_call_reply_*`).
- **9, 10, 27, 36**: Not touched. The read compares nothing. Release's comparison is b2b's.
- **11, 28**: Not touched. Nothing is written to the record.
- **18**: Not touched. No hosting credential.
- **19**: The ask names the app's address, for the instance to read from. The app is never given
  anything to call back.
- **23**: No reply text and no reader reason reaches a reason or a reply. Every reason is a fixed
  constant (`test_rule_23_no_call_replys_text_reaches_the_reason_its_read_gives`,
  `test_rule_23_a_call_reply_never_holds_the_readers_reason`).
- **26**: Not changed. The reader's permit is untouched.
- **14, 15, 33**: Not touched. No setting, no instance creation, and no dependency is added.
- **35**: Not touched.

## Build qualities

1. JSON reading and writing go through `object_from` and `compact_text`. The host and path patterns
   come from `outbound`, and the commit pattern comes from `word_list.COMMIT`. The four lines that
   check them repeat the reader's; this is listed under concerns.
2. Every reply that can't be read is couldn't check, never reported.
3. `call.py` is about 110 lines and has one job: the call's text, both ways.
4. The ask and reply contract is stated in the module docstring, and the tests check both ways.
5. The tests run in CI. There are no skips or marks.
6. Nothing dead is left. The unused `OTHER_COMMIT` found in review is now used.
7. The docstrings say what the code does: the module's, and the package's new line.
8. The words and exception text checks pass on the new code.

## Standards followed

- **Code Brain 5**: No reply text, ask text, or reader reason reaches a reason or an error message.
- **Code Brain 4**: No exception is caught in `call.py`. `object_from` turns a parse error into
  `None`, and that path is commented in its own home.
- **Code Brain 3**: No log lines are added.
- **Code Brain 8**: The answers hold fixed reasons only. No error text.
- **Roads (`linting-formatting`, `ci-gate`, `testing-strategy`)**: ruff is clean, `make check`
  gates in CI, and the tests were written before the code.
