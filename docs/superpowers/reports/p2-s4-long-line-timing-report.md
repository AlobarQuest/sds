Outcome: done

# Report: p2-s4-long-line-timing

Worker W-450. Branch `hq/p2-s4-long-line-timing`, from `main` at `63e9fb7`. PR: https://github.com/AlobarQuest/sds/pull/88.

## What I built

The secret files check's long-line test no longer times the whole check, git included. It's
replaced by three tests in `tests/checks/test_secret_files_check.py`:

- `test_a_long_line_is_passed` (five cases): runs the whole check on each of the five long lines
  and asserts the answer is passed. It has **no time bound**: the growth tests guard the readers,
  and git's time is outside what this test can bound honestly (see Concerns).
- `test_a_lines_readers_take_time_that_grows_with_its_length` (five cases): times
  `_negations(".gitignore", line)` on each line's shape at a tenth of its length and at its full
  length, with no subprocess. `_negations` is how the check reads a line: `_trim`, then for a
  negation `_tokens` (with `_scan_ends` and `_bracket_end`) and `_overlap` against each pattern.
  git names none of the five lines for a probe, so `_covers` and `_every_name` don't read them.
- `test_a_rules_leading_folders_take_time_that_grows_with_its_length` (the sixth case, added
  under the scope amendment): times `_covers` directly on `"**/" * n + "*.env"` against `*.env`,
  at n = 20,000 and n = 200,000, with no git.

The five lines are unchanged. Each is written as a head, a repeated part, a count, and a tail
(`LONG_LINES`), and `long_line()` builds exactly the same text the old test listed.

The growth bound: each case finds how many calls of the reader on the shorter line take at least
0.03 s (doubling from one), takes the fastest of three timings of that many calls on each line,
and asserts the longer line's time is under `10**1.5` (about 31.6) times the shorter's. Linear
time gives a ratio of 10 and quadratic gives 100; 31.6 is their midpoint on a log scale. A runner
that's uniformly slow changes both times alike, so the ratio holds; a quadratic reader can't stay
under it.

`src/sds/checks/secret_files_check.py`, `_covers` only: the leading `**/` are counted with
`text.startswith(ANY_DEPTH, start)` and the rule is cut once, instead of being copied once for
each `**/`. Answers are the same for every input: an optional `/` is skipped only when the rule
starts with `/**/`, then every `**/`, as before.

## Scope amendment

HQ's answer to my question, copied as HQ asked:

> HQ's answer: A, with these limits (HQ, cycle 2026-12-05 ~20:10 UTC). HQ read `_covers` at
> origin/main 63e9fb7, lines 232-233: the strip loop is as you describe. Copy this answer into your
> report under "Scope amendment".
>
> 1. Scope. You now own `src/sds/checks/secret_files_check.py` too, and in it only the
>    leading-`**/` strip in `_covers`. `_covers` gives the same answer for every input as before; no
>    existing assertion changes, and nothing else in `src/` changes.
> 2. The sixth case calls `_covers` directly, with no git in the timed path: a rule of
>    `"**/" * n + "*.key"` and a pattern from `SECRET_FILES`. Pick sizes where the time is
>    measurable and the ratio stable (for example tens of thousands to millions of `**/`), whether
>    or not git would name the rule. Same growth-ratio design as the five lines (minimum of several
>    runs, a measurable base).
> 3. Prove the guard fires: write the sixth case first, run it on the unfixed loop and show it
>    fails, then fix, and show it passes. Quote both runs (sizes, times, ratio) in the report.
> 4. One home for `**/` (build quality 1): the fix uses the `ANY_DEPTH` constant, for example an
>    index walk with `text.startswith(ANY_DEPTH, i)` and one slice, not a regex literal that
>    restates it.
> 5. git's own quadratic matching (your point 2): report only, as a concern in the report. No
>    bound, no timeout, no change to what the check answers; HQ queues that question separately.
>    The check has no timeout on the git call at 63e9fb7 (HQ grepped); say so in the concern.
> 6. Standards for the `src/` change: Code Brain BLOCK rules 3 (structured JSON logs to stdout),
>    4 (never silently swallow an exception; a deliberate swallow carries an inline justification
>    and logs), and 5 (never log secrets, credentials, tokens, or full request bodies) apply to the
>    changed function; the fix adds no logging and no exception handling. Follow
>    `~/Developer/code-standards/STANDARDS.md`; no new suppression comments. Report them under
>    `Standards followed`, with the handoff's rules under `Rules followed`.
>
> Every other stop point in the handoff still holds.

The sixth case's rule ends in `*.env`, from `SECRET_FILES[0]`, rather than `*.key`; any pattern
from `SECRET_FILES` fits item 2, and the strip loop doesn't depend on which.

## Measurements

### The failed CI run

Run 47552566738, attempt 1: the failed case was the fourth line, `"!a" + " " * 200000 + "a"`
(`test_a_long_line_is_read_in_a_3`), `assert (116.909370509 - 111.379380589) < 5`, 5.53 s, inside
the nested `make check` (`tests/checks/test_make_check.py:244`).

### Each line, locally, before any change (Apple M-series, 10 cores, git 2.54.0)

Readers: `_negations` on the line, fastest of 3. Whole check and `git check-ignore`: one run.

| Line | Length | Readers | Whole check | git check-ignore |
|---|---|---|---|---|
| `"!" + "[" * 20000` | 20,001 | 0.057 s | 0.090 s | 0.009 s |
| `"!" + "[\\]" * 20000` | 60,001 | 0.110 s | 0.148 s | 0.010 s |
| `"!" + "[[:" * 20000` | 60,001 | 0.163 s | 0.213 s | 0.010 s |
| `"!a" + " " * 200000 + "a"` | 200,003 | 0.550 s | 0.642 s | 0.011 s |
| `"*" + "[" * 20000` | 20,001 | under 1 ms | 0.035 s | 0.010 s |

The readers are the time; git is about 10 ms. In CI the fourth line's whole check took 5.53 s
against 0.64 s here, so under the nested run the readers ran about ten times slower. That's load,
not growth: an absolute bound on the readers alone would fail the same way.

The same measurement under load, on the final code. With `make check` in its tests phase
beside it (load average 3.6 on ten cores) every time was within 3% of the idle table. With twelve
busy processes on ten cores (load average 3.4 rising to 6.4 during the run):

| Line | Readers | Whole check | git check-ignore |
|---|---|---|---|
| `"!" + "[" * 20000` | 0.119 s | 0.126 s | 0.014 s |
| `"!" + "[\\]" * 20000` | 0.248 s | 0.263 s | 0.019 s |
| `"!" + "[[:" * 20000` | 0.389 s | 0.403 s | 0.017 s |
| `"!a" + " " * 200000 + "a"` | 1.478 s | 1.568 s | 0.021 s |
| `"*" + "[" * 20000` | under 1 ms | 0.063 s | 0.023 s |

(Readers are the fastest of three and the whole check is one run, so a reader's time can come
close to the whole's.) Under load the readers grow with the load and git stays near 20 ms.

CI's reader times aren't measured; that item of step 0 isn't met. The failed run logged one
total (5.53 s), and CI prints no per-test times. The new tests assert a ratio and print nothing.
CI passing them twice shows each ratio stayed under 31.6 there.

### The growth tests' sizes, times, and ratios after the fix

From a script that calls the test's own helpers (`/tmp`, not committed), idle machine:

| Case | Shorter to longer | Calls | Shorter | Longer | Ratio |
|---|---|---|---|---|---|
| 1 `[` | 2,001 to 20,001 chars | 8 | 0.0422 s | 0.4359 s | 10.3 |
| 2 `[\]` | 6,001 to 60,001 | 4 | 0.0425 s | 0.4385 s | 10.3 |
| 3 `[[:` | 6,001 to 60,001 | 2 | 0.0320 s | 0.3294 s | 10.3 |
| 4 spaces | 20,003 to 200,003 | 1 | 0.0521 s | 0.5538 s | 10.6 |
| 5 `*[` | 2,001 to 20,001 | 65,536 | 0.0488 s | 0.3429 s | 7.0 |
| 6 `**/` | 60,005 to 600,005 | 32 | 0.0325 s | 0.3173 s | 9.8 |

Under load, on the revision before the calibration cleanup (the helper then timed the shorter
line again after calibrating; the bound and sizes were the same), with twelve busy processes on
ten cores while `make check` ran, load average 21: case 1: 0.0547 s to 0.6837 s, ratio 12.5; case 4: 0.1675 s to 1.8314 s, ratio 10.9; case 6:
0.1040 s to 1.0599 s, ratio 10.2. With `make check` alone running beside it: every ratio between
7.2 and 10.8.

### The sixth case on the unfixed loop, then fixed

The test was written first and run on `63e9fb7`'s `_covers`:

```
E       AssertionError: assert (3.4675056660198607 / 0.033632082981057465) < 31.622776601683793
```

That is 60,005 to 600,005 characters, 4 calls: 0.0336 s to 3.4675 s, ratio 103.1 (an earlier
run: 0.0331 s to 3.3146 s, ratio 100.1). After the fix, it passes: 32 calls, 0.0325 s to
0.3173 s, ratio 9.8.

### How far the `**/` rule reaches through the whole check (from my question)

| Line length | Readers in the whole check | git check-ignore | Answer |
|---|---|---|---|
| 6,005 | 0.0013 s | 0.101 s | passed |
| 20,003 | 0.0040 s | 1.077 s | passed |
| 60,005 | 0.0257 s | 9.406 s | passed |
| 100,004 | 0.1041 s | 26.506 s | passed |
| 150,005 | | (whole check 59.4 s) | passed |
| 200,003 | | git exits -11 | couldn't check |

## The mutation and its result

Mutation: `_bracket_end` scans forward for `]` from each `[` instead of reading the table
`_scan_ends` fills once, which is the quadratic reading the table exists to prevent:

```python
    while at < len(pattern) and pattern[at] != "]":
        at += 1
    return at if at < len(pattern) else -1
```

`test_a_lines_readers_take_time_that_grows_with_its_length`: 2 failed, 3 passed in 131 s.

```
E       assert 92.21348737715722 < 31.622776601683793
E       assert 96.59365728133125 < 31.622776601683793
```

The failures are cases 1 and 3 (`[` and `[[:`, where no `]` closes the bracket). Case 2 closes
each bracket at once, and cases 4 and 5 hold no bracket a negation reads, so they stay linear.
Restored with `git checkout` afterward; `git diff` against the commit was empty.

That run was on the revision before the calibration cleanup. On the final code I reran the same
mutation for the first line only:
`test_a_lines_readers_take_time_that_grows_with_its_length[shape0]`, 1 failed in 18.6 s,
`assert (6.081893874972593 / 0.06640491698635742) < 31.622776601683793`: 1 call, 0.0664 s to
6.0819 s, ratio 91.6. Restored afterward; `git status` showed no change to tracked files.

A first attempt, `_bracket_end` calling `_scan_ends(pattern)` for every bracket, also made the
end-to-end cases quadratic (minutes each). I stopped that run by its task id and restored the file
before using the mutation above.

## Ten runs, and the runs under load

`pytest -k "grows or long_line"` on the final code, ten times in a row: 11 passed each time, 10.1
to 10.3 s.

Under load: three runs on the final code while `make check` ran, 11 passed each (10.6 s,
10.6 s, 11.3 s). Three runs on the revision before the calibration cleanup with twelve busy
processes on ten cores during `make check`, 11 passed each (20.2 s, 25.0 s, 20.4 s).

## Tests and checks run

- `make check` with `SDS_TEST_DATABASE` naming `sds_test_hq_w_450`, after merging `main` (already
  up to date at `63e9fb7`): `all checks: passed`; lint, format, and types passed (533 Python
  files); `tests: passed (7178 tests collected, 7178 passed ...)`; recorded failures 0 failed;
  areas passed (534 files of code); words passed (542 files); secrets passed; secret files passed
  (3 patterns of secret files). An earlier `make check` on the first version also passed with 7178.
- Count against `main`: `tests/checks/test_secret_files_check.py` goes from 105 to 111. The five
  cases of `test_a_long_line_is_read_in_a_few_seconds` become the five of
  `test_a_long_line_is_passed`, and the new cases are the five of
  `test_a_lines_readers_take_time_that_grows_with_its_length` and
  `test_a_rules_leading_folders_take_time_that_grows_with_its_length`. So main's local count is
  7172.
- CI: on `159b48e`, the code commit (run 47565628342): `all checks: passed`, `tests: passed
  (7178 tests collected`, `test_secret_files_check.py 111`. On `c84e51e`, which changes only this
  report (run 47566408320): passed, 7178 collected. On main at `63e9fb7` (run 47560882018): 7172
  collected. The difference of 6 is the cases named here.
- A third `make check`, used as load for the measurements: `all checks: passed`, 7178.
- `ruff check` and `ruff format --check` on both files: passed.
- `code-standards risk --repo .`: `high-risk` (secrets: both files, by name), so I ran both
  `/code-review` and `vendor-review`. Results are in the self-review.

## Files changed

- `src/sds/checks/secret_files_check.py`: the leading-`**/` strip in `_covers`.
- `tests/checks/test_secret_files_check.py`: the timed test replaced by the three tests in the
  first section.
- `docs/superpowers/reports/p2-s4-long-line-timing-report.md`: this report.

## Self-review

- The `_covers` change keeps every answer. Before: `removeprefix("/")` only when the rule starts
  with `/**/`, then strip `**/` while it leads. After: start at 1 under the same condition, step
  over each `**/` from there, slice once. The existing cases for `**/*.key`, `/**/*.key`,
  `**/**/*.key`, and `**/**` pass unchanged.
- The growth tests time the readers through the module's private functions, as the file's other
  tests do (`_tokens`, `_every_name`). They don't touch git.
- `/code-review` (medium) found no correctness bug in the source change and gave three nits about
  the tests, which I kept as they are, for these reasons:
  1. Wall-clock ratios can be noisy. The fastest of three timings, a base of at least 0.03 s, and
     a bound three times the linear ratio held under a load average of 21 (worst ratio 12.5).
  2. Nothing bounds the whole check's time. That's the handoff's design: the readers are bounded
     by growth, and git's time is a concern HQ holds (item 5).
  3. A quadratic regression fails slowly (131 s in the mutation run). It fails; it doesn't hang.
- vendor-review (`/tmp/vendor-review-u33xxgow`): 2 of 2 seats ran; agy off by configuration.
  Claude approved, Codex approved with no findings, and none was dropped. The one kept finding,
  low, from Claude: a quadratic regression makes the growth test slow before it fails
  (`tests/checks/test_secret_files_check.py:505-509`). Label: `cited`. The mutation run in this
  report shows the slowness (2 failed in 131 s), but no repro was written under the review
  directory, which the skill requires for `reproduced`. Kept as is, for the reason in nit 3.

## Concerns

1. **git's own matching is quadratic on a rule of many `**/`** (HQ's item 5: report only). On
   `"**/" * n + "*.key"` in the root `.gitignore`, `git check-ignore` takes 1.1 s at 20,003
   characters, 9.4 s at 60,005, and 26.5 s at 100,004. The whole check took 59.4 s at 150,005.
   Past about 200,000 characters git 2.54.0 crashes (exit -11) and the check answers couldn't
   check, which is right. The check sets no timeout on its git calls at `63e9fb7`, so one
   `.gitignore` line can hold Verify for about a minute. I changed nothing here.
2. **The growth tests cost about 10 s** of the suite, against about 1 s for the test they
   replace, and the nested `make check` runs them again. Most of it is the longer line's three
   timings. Lowering `LEAST_SECONDS` would cut it, at the price of a noisier base.
3. **A quadratic term with a tiny constant can pass.** A scan done in C (for example
   `str.find` from each `[`) adds about 0.02 s at 20,000 characters, too little to move the
   ratio at these sizes. The test catches a quadratic reading once it dominates the time, as the
   Python-level mutation and the old strip loop did.
4. **`_every_name` has no growth test.** No case reaches it with a long rule: git names none of
   the five lines, and the sixth case's rule reduces to `*.env`. Timings I took of `_covers`
   (which calls `_every_name`) on long rules, one run each, at about 20k, 60k, and 200k
   characters: `"*" * n + ".key"` 0.005 s, 0.013 s, 0.044 s; `"*" + "?" * n` 0.014 s, 0.041 s,
   0.135 s; `"*" + "[" * n + ".key"` 0.015 s, 0.047 s, 0.151 s. Each grows about as its line
   does. `_every_name` stops at its first failing run, and a rule of more than four fixed tokens
   fails at the first.
5. **Busy processes outlived a measurement.** Twelve `python3 -c "while True: pass"` processes I
   started at 15:06 local time on 2026-12-05 weren't stopped by my first `kill` (zsh passed their
   ids as one word) and ran until I stopped them by id at about 15:16. Any other worker's timed
   test on this machine in that window ran under that load. The later load run started and
   stopped its processes from one script, and all twelve exited.
6. **CI's job time.** `make check` took 5m39s on main (run 47560882018) and 7m09s and 6m23s on
   this PR's two runs. The growth tests add about 10 s per suite, and run twice (the nested
   `make check` runs the suite again, under `test_make_check.py`'s 600 s timeout per command).
7. The handoff's stop point on readers that grow faster than their line was hit, and HQ answered
   with the scope amendment; no other stop point was reached.

## Other wall-clock bounds in `tests/`

None changed. Each could fail on a slow runner the same way:

- `tests/checks/test_tool.py:37`: a tool stopped at its limit of 1 s must return in under 30 s.
- `tests/checks/test_tool.py:23`, `:29`, `:43`: `run_tool(..., seconds=5)`, a 5 s limit on a
  real process (`:43` runs a shell script that has to finish in 5 s; `:23` and `:29` fail before
  anything runs).
- `tests/record/conftest.py:29`: `WAIT_SECONDS = 20`, how long `wait_until_held` polls
  PostgreSQL for connections waiting on a lock.
- `tests/checks/test_make_check.py:70`: `timeout=600` on each command of the nested
  `make check`, the outer bound on the whole inner suite.

The `timeout=` values in the outbound, landlord, alert hub, and GitHub tests are passed to fakes
and aren't waited on.

## Rules followed

| Rule | How |
|---|---|
| 5 | No stage is touched; the check and its tests only. Doesn't apply beyond that. |
| 6 | Doesn't apply: no stage's record is touched. |
| 21 | Doesn't apply to the change. Related: the check's git call has no time limit (concern 1). |
| 30 | The check reads a `.gitignore` from the tree, from outside SDS's code; the fix keeps it read in time that grows with the line, and the tests check that. |
| 9 | Nothing that worked before breaks: every existing assertion in the file passes unchanged, and `_covers` gives the same answers. |
| 10 | Doesn't apply: no acceptance path is touched. The check still blocks at Verify. |
| 16 | Doesn't apply: no step done by hand. |
| 27 | Doesn't apply: no fingerprint or release path. |
| 34 | The check Verify runs keeps its answers; only its speed on one kind of rule changes. Its tests gained cases and lost none. |
| 11 | Doesn't apply: no record entries. |
| 28 | Doesn't apply: no record rows. |
| 12 | Doesn't apply: no secrets are held or read. |
| 23 | No secret appears in the code, the tests, or this report; the test lines are made-up globs. |
| 35 | Doesn't apply: no lane or acting path. |

## Build qualities

| Quality | How |
|---|---|
| 1. One home | `**/` stays in `ANY_DEPTH`; the sixth case reads `IGNORE_FILE` and `SECRET_FILES` from the module. The five lines are listed once, in `LONG_LINES`, for both the end-to-end and growth tests. |
| 2. Three answers | `test_a_long_line_is_passed` still asserts `Answer.PASSED` on each line through `run_check`; the measurements show a crashing git gives couldn't check. |
| 3. One part, one job | `long_line` builds a line, `seconds` times reads, `assert_grows_with_the_line` compares; each test names one thing. |
| 4. A stated contract | `_covers`'s docstring is unchanged and still true; its tests check it. |
| 5. Tests prove behavior, and they run | The tests prove growth, not speed; the mutation and the unfixed loop make them fail, and they passed ten times in a row and under load. None is skipped or recorded as a failure. |
| 6. Nothing dead | The old test is removed; `time` is still used. No unused helper. |
| 7. A document says what the code does | The new comments state the bound's reasoning and which readers each test reads; `_covers`'s comment says why it cuts once. |
| 8. Checked by a machine | The growth bound is a test that blocks in `make check`. |

## Standards followed

| Standard | How |
|---|---|
| Code Brain rule 3 (structured JSON logs to stdout) | No logging is added in `src/` or the tests. |
| Code Brain rule 4 (never silently swallow an exception) | No `try` or exception handling is added. |
| Code Brain rule 5 (never log secrets, credentials, tokens, or request bodies) | Nothing is logged. |
| `testing-strategy` road (no rules returned); `STANDARDS.md` | Tests assert behavior (growth and the answer), not internals' shape; no new suppression comments (`# noqa`, `# type: ignore`); ruff and the type check pass. |
