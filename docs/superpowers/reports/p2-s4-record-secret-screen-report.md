Outcome: done

# Report: the record's secret screen

Worker W-373. Branch `hq/p2-s4-record-secret-screen`, from main at `8a50e20`. PR
[AlobarQuest/sds#17](https://github.com/AlobarQuest/sds/pull/17), not merged.

**A behavior change to accept on merge.** The conveyor doesn't handle the new refusal. A model or module
reply, a stage's line, or a stop reason that holds a secret's shape makes `Orchestrator.step()` raise
`SecretInEntryError` (redacted). Nothing is kept, so the next step asks the station again, and a model
reply's cost is never counted, because cost is counted from kept `Replied` entries. The work never gets
a `Stopped` entry. Fixing that changes `src/sds/orchestrator/`, outside this handoff. See "Concerns".

## What I built

- **The screen**, `src/sds/record/secret_screen.py`. `screen(entry)` makes the row that `row_of` gives
  and reads every string in it, at any depth: its columns, its body, and the keys of any mapping in it.
  `kinds_in` from `sds.checks.secret_shapes` finds the shapes; no shape is copied or added. A value of a
  type the screen doesn't know is refused with `CantBeKeptError`, so a row it can't read is never
  passed as clean (Code Brain 68). No row holds one today, because `row_of` round-trips the body through
  JSON first.
- **The refusal**, `SecretInEntryError(RecordError)` in `src/sds/record/errors.py`. Its message is the
  entry's kind, stage, and round, then `holds a secret's shape:` and the shapes' kinds. It doesn't
  repeat the work at all. The handoff suggested passing `about(entry)` through `redacted()`, but
  `redacted()` replaces only the text a shape matches, and the private-key shape matches only the
  header line, so key text after the header in `work` would stay in the message. I confirmed that
  before the change. When `row_of` refuses an entry whose work holds a shape, its `CantBeKeptError`
  repeats the work, so the screen raises a `CantBeKeptError` that names only the kind, stage, and round,
  without its cause. Any other `CantBeKeptError` passes through unchanged.
- **Where it sits in `add`.** Both records call it after `check_kind`, before the repeat check, the reply
  check, and any database work. In `PostgresRecord.add` it's outside the transaction. The order matters
  for three reasons:
  - A repeat of a stored entry that holds a secret would otherwise return quietly as a repeat.
  - A conflict's `ConflictError` and a reply's `RefusedReplyError` both repeat `entry.work`.
  - No connection is opened for an entry that's refused.
- **The contract.** `Record.add`'s docstring states that an entry holding a secret's shape raises,
  without repeating it, that nothing is added, and that this is checked before the repeat check.
- **Both records meet it.** `PostgresRecord.add` and the shared `InMemoryRecord` each make one call to
  the screen. In `InMemoryRecord` the call goes through a `screen` method, as `check_kind` does, so a
  broken record can override it.
- **Conformance.** `conformance.py`'s `POINTS` gains `_a_secret_is_refused`. It adds a `Stopped` entry
  for each of the seven shapes, each in its own round, with the value as its reason. It also adds one
  entry of every kind whose work holds the first shape. It checks that each add raises
  `SecretInEntryError`, that no refusal repeats the value, and that `entries()` gives nothing for either
  work. `tests/record/test_conformance.py` gains four broken records that fail that point:
  - `SkipsTheScreen`
  - `ScreensOnlyStopped`
  - `RepeatsTheSecret`
  - `KeepsAnEntryThatHoldsASecret`
- **One home for the test values**, `src/sds/record/secret_samples.py`: one value per pattern in
  `SECRET_SHAPES`, in its order, each joined from pieces. There are seven, because two patterns share
  the kind "GitHub token". `tests/record/test_secret_screen.py` checks that the samples line up with
  the shapes, so a shape added to the list fails that test until it has a sample.
- **Rule 23's test**, `tests/record/test_rule_23.py`, on both records (49 tests):
  - Every kind of entry from `samples.every_kind`, with each shape after each distinct string the entry
    holds (its own fields, its actor's, its call's, its reply's, and those of the entry keys in `passes`), is refused.
    The refusal doesn't repeat the value and names the shape, and nothing is added.
  - A coverage test proves that every string a row holds is one the test puts a secret in, or a name the
    record's code fixes: kinds, enumeration values, the zone, mapping keys, and the empty name.
  - A clean entry of every kind is added.
  - The refusal is exactly the entry's kind, stage, and round and the shape's kind. With a secret and
    text after it in `work`, it repeats neither the work nor that text.
  - An entry that can't be made a row, with a secret and text after it in `work`, is refused without
    repeating either.
  - A secret at a taken key is refused as a secret, not as a conflict.
  - A repeat of a stored entry that holds a secret is refused. In memory, the entry is put in `kept`;
    on PostgreSQL, the row goes in through the `insert` fixture.

  No failure message shows a value. `refusal_of` hides its frame from pytest's traceback and turns any
  other error into an assertion that names only its type, and every check on a value asserts a
  computed boolean.
- **`README.md`**: unchanged. It has no section on the record and doesn't list what `add` refuses.

### Scope change that HQ approved

Six ordinary tests in `tests/record/test_replies.py`, a file outside the ones the handoff gave me, changed
their answer. Each adds a reply that can't be made a row and expected `RefusedReplyError`. The screen
now runs first, and `row_of` refuses the entry with `CantBeKeptError`. I stopped and asked
(`p2-s4-record-secret-screen-question-answered.md`). HQ chose option 1: change only those six tests.
`Record.add`'s contract says only that it raises without repeating the reply and names no error kind, so
the screen-first order keeps the contract.

In the file, five cases moved to `test_a_reply_that_cant_be_a_row_is_refused_and_not_repeated`:
`data` as bytes or `None`, `acted_on` as a list, and `cost` as `True` or a string. Those cases expect
`CantBeKeptError`. `test_something_that_is_not_a_reply_is_refused` also expects `CantBeKeptError`. Each
keeps its checks that the message doesn't repeat the value, has no cause, and that nothing is added. The
cases that can be made a row keep `RefusedReplyError`: `acted_on` or `deleted` outside what the call
allows, and `cost: -1`.

Both records raise the same kind for the same entry, because both screen first. No follow-up is needed
for that.

## Left out, and why

- **Version 1's key-name substrings (`SECRET_KEY_PARTS`).** An entry's fields are typed and named by the
  record's code; there are no free keys whose names could mark a secret.
- **Version 1's bearer-header shape and string-length limit.** A new shape goes in the one list,
  `sds.checks.secret_shapes`, through its own handoff. This change adds none.
- **Screening entries already stored.** Out of this handoff's scope. Rule 28 means a stored row can't be
  changed anyway; what to do about one is a Warden question.
- **A secret split across two strings.** The screen reads each stored string alone, as the secrets
  check reads each file.

## Tests and checks run

- **Probe before building the rest.** With the screen in `InMemoryRecord` only, `tests/record` and
  `tests/orchestrator` ran. No existing entry tripped the screen, and no rule test changed its answer.
  `TakesAnUnknownKind` stopped failing its point, because `row_of` checks the kind itself. I changed that
  broken record to skip the screen for an unknown kind too.
- **Record and orchestrator tests**, on `23e409e` (the code's final commit), with `SDS_TEST_DATABASE` naming
  `sds_test_hq_w_373` on the local PostgreSQL: 1,174 passed and 1 failed. The failure is the listed
  recorded failure `tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert`,
  as on main.
- **`make check`** on the code's final commit: see "Final check".
- **CI**: see "CI".
- **Reviews and the last change.** `vendor-review` and `/code-review` ran before `23e409e`, which takes
  the work out of the refusals. That change came from an advisor's review of the finished branch. The
  mutations, the output scans, and `make check` ran after it.
- **`code-standards risk --repo .`**: `high-risk` (the secrets rule matched `secret_samples.py`,
  `secret_screen.py`, and `test_secret_screen.py`). So I ran `vendor-review` as well as `/code-review`.
- **`vendor-review`** on `147be03`: Claude and Codex ran; agy was off by configuration. Codex found
  nothing. My own seat gave two findings, both cited and nothing dropped:
  1. Medium, **reproduced**: the conveyor doesn't handle `SecretInEntryError`. A reproduction outside the
     repo scripts a model reply whose data holds an AWS-key shape. `flow.run_accepted()` raises
     `SecretInEntryError: work-1: Replied at Make, round 1, holds a secret's shape: AWS access key` in
     place of stopping the work. See "Concerns".
  2. Low: each add on PostgreSQL makes the row twice, once in the screen and once for the insert. It's
     correct; I left it.
- **`/code-review` (medium)**: five findings. I took one and checked the other four:
  - Taken: a secret in a mapping key wasn't screened. No row has free keys today, but the screen now
    reads keys as well as values (`64789ec`), and a test proves it.
  - Re-raising as the base `CantBeKeptError` loses a subclass: `CantBeKeptError` has no subclasses, and
    `row_of` raises only it.
  - Refusing an unknown type can break a later field: `row_of` round-trips the body through JSON first,
    so a `Decimal` or a `date` is refused there before the screen sees it. Refusing what the screen
    can't read is deliberate (Code Brain 68, build quality 2).
  - The question file reads as open: it's HQ's answered copy, which main keeps for earlier handoffs too,
    and this report records the answer.
  - `reply_problem`'s type checks lose their coverage: `tests/orchestrator/test_conveyor.py`
    (`test_a_reply_with_a_wrong_part_stops_the_work_and_is_not_repeated`) still covers them through the
    conveyor.

### Mutations

Each mutation ran on `23e409e` against `tests/record` and `tests/orchestrator`; afterward I restored
only the mutated file. I scanned each run's whole output with `kinds_in`, and none held a secret's
shape. The text that follows a shape in the work appeared only in the test's own source lines, never
in a message. The failure counts include the recorded failure.

| Mutation | Result |
|---|---|
| `PostgresRecord.add` skips the screen | 31 failed: rule 23 on PostgreSQL, the real record's conformance, and the six reply tests |
| `InMemoryRecord.add` skips the screen | 27 failed: rule 23 in memory, and conformance on the record that meets the contract |
| Both skip it | 57 failed |
| The refusal repeats the work | 32 failed: rule 23's message tests, and conformance on both records |
| The screen's `CantBeKeptError` repeats the work | 15 failed: `test_rule_23_an_entry_that_cant_be_a_row_doesnt_repeat_its_secret` on both records |
| `PostgresRecord.add` screens after the repeat check | 3 failed: the repeat of a stored secret, and a secret at a taken key, on PostgreSQL |
| The screen skips mapping keys | 2 failed: `test_every_string_at_any_depth_is_read` |

### Final check

On `169aa0d` (the code is final at `23e409e`; later commits change only this report), with
`origin/main` still at `8a50e20` and `SDS_TEST_DATABASE` naming `sds_test_hq_w_373`, `make check` exited 0:

```text
lint: passed (173 Python files)
format: passed (173 Python files)
types: passed (173 Python files)
tests: passed (2511 tests collected, 2510 passed: ...)
recorded failures: 1 failed
  tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert: fixed by step 4, at The orchestrator
areas: passed (174 files of code)
words: passed (182 files)
secrets: passed (205 files, and 286 versions of files and 27 commits)
all checks: passed
```

An earlier run, on `64789ec`, failed `tests/checks/test_make_check.py::test_a_copy_leaves_out_only_the_proofs`,
because I created this report, untracked, while the run was going: the copy was made before the file
existed. With the report committed and nothing written during the run, it passed on `a0f3953`. A run on
`147be03`, before I screened mapping keys, also passed, with the same counts.

### CI

The tests check's time is from the `tests:` line's timestamp minus the `types:` line's, in the
`make check` job's log.

| Commit | Tests check | Collected | Passed | `make check` |
|---|---|---|---|---|
| main, `8a50e20` (run 46603888717) | 9 min 52 s | 2,455 | 2,454 | passed |
| `147be03` (run 46607654867) | 6 min 23 s | 2,511 | 2,510 | passed |
| `64789ec` (run 46607941833) | 6 min 0 s | 2,511 | 2,510 | passed |
| `169aa0d` (run 46611683812) | 6 min 13 s | 2,511 | 2,510 | passed |

The branch adds 56 tests. All three branch runs finished well inside 10 minutes. Main's run on `8a50e20`
took longer with fewer tests, so the difference is the runner's speed, not this change. Main's tests
check at 9 minutes 52 seconds is close to the 10-minute stop point on its own.

## Files changed

- `src/sds/record/secret_screen.py` (new): the screen.
- `src/sds/record/secret_samples.py` (new): one value of each shape, joined from pieces.
- `src/sds/record/errors.py`: `SecretInEntryError`.
- `src/sds/record/postgres_record.py`: one call to the screen in `add`.
- `src/sds/record/conformance.py`: the point `_a_secret_is_refused`.
- `src/sds/orchestrator/record.py`: `add`'s docstring only.
- `tests/orchestrator/conftest.py`: `InMemoryRecord` only, one call through a `screen` method.
- `tests/record/test_conformance.py`: four broken records, and `TakesAnUnknownKind` skips the screen for
  an unknown kind.
- `tests/record/test_rule_23.py` (new), `tests/record/test_secret_screen.py` (new).
- `tests/record/test_replies.py`: the six tests HQ approved.
- `docs/superpowers/reports/p2-s4-record-secret-screen-question-answered.md`: HQ's answered question.
- `docs/superpowers/reports/p2-s4-record-secret-screen-report.md`: this report.

## Self-review

- The screen is one function of about a dozen lines plus a walker of sixteen; both records call it once.
- No message, log, or test failure holds a matched value. I checked this by scanning the failing runs'
  output, not only by reading the code.
- Every token-shaped value is joined from pieces at run time. The secrets check passes on the branch's
  files and its history.
- `holding` and `texts_of` in the rule test read the entry's dataclasses generically. The coverage test
  stops a field added later from going untested without notice.
- Nothing is logged and nothing is printed.

## Concerns

- **The conveyor doesn't handle the new refusal (follow-up).** The conveyor adds entries without
  handling `SecretInEntryError` in `_ask` (a station's reply), `_add_line` (a stage's line), `_stop`
  (a stop reason), and `_place_call`. A reproduction outside the repo scripted a model reply whose data
  holds an AWS-key shape: `flow.run_accepted()` raised
  `SecretInEntryError: work-1: Replied at Make, round 1, holds a secret's shape: AWS access key`, in
  place of stopping the work. (That run was before I took the work out of the message.) Nothing is
  kept, so each later step asks the station again. A model's cost is counted from kept `Replied`
  entries (`src/sds/orchestrator/place.py`), so a refused reply's cost is never counted, and each
  retry spends more. The work never gets a `Stopped` entry, which is rule 21's concern. Nothing leaks:
  the message names no entry text. Fixing it changes code under `src/sds/orchestrator/`, which this
  handoff makes a stop point, and no part of this handoff needed that change, so I left it. A
  follow-up can catch `SecretInEntryError` where the conveyor adds a reply, a line, or a reason, and
  stop the work with a reason that names the shapes' kinds, as it does for `reply_problem`. A stop
  reason that itself holds a shape needs a reason that doesn't repeat it.
- **`redacted()` replaces only the matched span.** The private-key shape matches the header line only,
  so `redacted()` leaves the key's text after it. That's why the screen's messages leave the work out.
  Other code that passes entry text through `redacted()` has the same gap; the shape list isn't mine
  to change.
- **Two lists of sample values.** `tests/checks/test_secrets_check.py` keeps its own `VALUES`, and this
  change adds `src/sds/record/secret_samples.py`. That file isn't mine, so I didn't point it at the new
  one. A follow-up can make `secret_samples.py` the one home (build quality 1).
- **The tests check's time.** Main's own run on `8a50e20` took 9 minutes 52 seconds, close to the
  handoff's 10-minute stop point, while this branch's runs took 6 minutes. Runner speed varies that much,
  so a later change could cross 10 minutes on a slow runner without adding much.
- **Standards the handoff doesn't cover.** None found.

## Rules followed

| Rule | How this change meets it |
|---|---|
| 23 | The record's one path that adds an entry refuses any entry holding a secret's shape, in both records, before any other work, and no refusal repeats it. `tests/record/test_rule_23.py` proves it for every kind of entry, every string it holds, and every shape. |
| 28 | The screen only refuses; it never edits or removes a row. A refused entry adds nothing, which the rule test and the conformance point check. |
| 30 | What arrives from outside, such as a model's reply, reaches the record only through `add`, so the screen checks it before it's kept. |
| 11 | Unchanged: the refusal names the entry's kind, stage, and round, and the screen reads `by_name` with the rest of the row. |
| 21 | The screen is a pure check, so a retry is safe. The conveyor doesn't yet turn this refusal into a stop. See "Concerns". |
| 5, 6, 9, 10, 12, 16, 27, 34, 35 | Not touched: the change adds a refusal to the record and changes no stage, flow, release, rotation, or stop. |

Scope change: HQ approved changing six tests in `tests/record/test_replies.py`, outside my files, because
`Record.add`'s contract names no error kind. See "Scope change that HQ approved".

Build qualities: one list of shapes (1); an unreadable row is refused, not passed (2); the screen is one
small part (3); the contract is stated in `Record.add` and checked by conformance (4); tests, and the
mutations that each fail them (5); nothing dead (6); the docstring says what `add` does (7); the
conformance check and rule 23's tests run in `make check` (8).

## Standards followed

| Standard | How this change meets it |
|---|---|
| Code Brain 5 (BLOCK) | No refusal or test failure message holds the matched text: refusals go through `redacted()`, and the mutated runs' output held no shape. Nothing logs. |
| Code Brain 4 (BLOCK) | Nothing is swallowed. The screen raises `row_of`'s `CantBeKeptError` again with a redacted message, and the test helper turns an unexpected error into an assertion failure. |
| Code Brain 3 (BLOCK) | Nothing here logs; I added no logging. |
| Code Brain 6 (WARN) | No `print()`. |
| Code Brain 68 (WARN) | `texts_in` answers one question per case and refuses a value of an unknown type explicitly. |
| Infra Brain 591 and 592 (BLOCK) | No token-shaped literal in any file or commit: values are joined from pieces, and the secrets check passes on the branch's files and history. |
| Infra Brain 593 (BLOCK) | No bootstrap token anywhere on the branch. |
| Infra Brain 211 (BLOCK) | The PR targets `main`. |
| Infra Brain 2 | No secret or `.env` file is tracked. |
| Infra Brain 1, 3 to 6, 212, 1032 | Not applicable: nothing deploys, builds an image, migrates a database, or holds a credential. |
