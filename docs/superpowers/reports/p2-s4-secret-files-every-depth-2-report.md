Outcome: done

# Report: the secret files check holds at every depth

W-399 wrote the draft this work started from and stopped on the usage limit, with nothing
committed. W-402 (this worker) imported that draft, verified it, changed what verification found,
and finished it. Branch `hq/p2-s4-secret-files-every-depth-2`. PR [#43](https://github.com/AlobarQuest/sds/pull/43), not merged. The code's final commit is `4c0d1e2`; the commits after it change only this report.

## What I built

1. **A probe counts only when the rule git names for it covers the whole pattern, at every depth.**
   The check still asks `git check-ignore --no-index --verbose` about each probe, and keeps the
   source, line, and rule git names (`_rules`). For each pattern, `_uncovered` sorts the probes:
   - No rule, a negation, or a rule outside the tree (`.git/info/exclude`, an excludes file): the
     probe isn't ignored. The finding is #39's, unchanged:
     `*.key isn't ignored: x.key, x/x.key, sds-probe/x.key`.
   - A rule in one of the tree's `.gitignore` files that ignores the probe but doesn't cover the
     pattern (`_covers` is false): a second finding names each such probe with the rule's file and
     line, for example
     `*.key isn't ignored everywhere: x.key by .gitignore line 3, x/x.key by .gitignore line 4`.
     The rule's text isn't in the finding.
2. **Reading a line is linear.** `_scan_ends` fills, once per line and from the end, the place where
   git's scan for a bracket's `]` stops from each point, including the jump over a `[:class:]`.
   `_bracket_end` reads that table instead of rescanning to the line's end for each `[`. The
   trailing-space regex, also quadratic, is replaced by `_trim`, which reads trailing spaces as git's
   `trim_trailing_spaces` does: an odd run of backslashes before the spaces keeps the first one.
3. **Every current answer kept.** The two gaps #41 closed, the negation reading, the listing of
   `.gitignore` files, and the couldn't-check paths are unchanged. The sds tree passes.

`src/sds/checks/secret_files_check.py` is 245 lines, under 250, so the negation reading stays in it.

### What W-402 changed in W-399's draft

- **Rules outside the tree.** In the draft, a probe ignored only by `.git/info/exclude` or an
  excludes file went to the second finding, which named the excludes file's full path (a person's
  home directory). #39's three tests asserted only a prefix, so they passed either way. I tightened
  them to #39's exact wording, saw them fail, and routed those sources back to "isn't ignored"
  (`_in_the_tree`).
- **#41's test restored.** The draft deleted `test_only_a_negations_last_path_part_is_matched`. It
  now runs on `_negations` with the patterns patched to `.env`, beside the draft's end-to-end case
  `!x.env/a.md`.
- **`_trim` matches git on an escaped backslash.** `/code-review` found that `a\\ ` kept its
  space, where git drops it (the regex it replaced did the same). I checked git
  (`a\\ ` is read as `a\\`, `b\ ` as `b\ `), added the cases to a direct test of `_trim`, and fixed
  it. A direct test also guards the escaped space, which survived W-399's mutation.
- **`README.md`** keeps #41's paragraph and adds one sentence, as the handoff asks.

## How a rule is decided to cover a pattern at every depth

From `gitignore(5)`, `_covers(rule, pattern)` is true only when all of the following hold:

- **Source.** git names the root `.gitignore` as `.gitignore`. A nested `.gitignore` covers only its
  own folder, and `.git/info/exclude` and the excludes files don't travel with the repository, so a
  rule from any of them doesn't count.
- **Folder.** A leading `**/` (repeated, or after a leading `/`, as `/**/`) matches in every folder
  and is dropped. Any `/` left binds the rule to a folder (`/*.key`, `config/*.key`, `a/**/*.key`)
  or to folders only (`*.key/`). Names have no `/`, so such a rule matches no name the next step
  tries, and needs no condition of its own.
- **Every name** (`_every_name`). Each listed pattern is `*` then characters that stand for
  themselves (a test holds that shape). A rule covers `*S` when it matches every name made of any
  run of characters, then `S`. A character the rule doesn't name (`UNNAMED`) is the hardest to
  match, since only the rule's `*` and `?` take it, so it's enough to try runs of `UNNAMED`. Once a
  run is longer than the rule's tokens other than `*`, a `*` takes one of its characters and so can
  take one more. So runs of length 0 to that count plus 1 settle every longer run, and the answer is
  exact for rules of `*`, `?`, and characters.
- **Brackets** in a rule are read as matching no character (`BRACKET`), so `*.[k]ey` fails: an
  over-report, never a wrong passed. The negation reading still reads a bracket as any one
  character, which is wider, as #41 built it.
- **Case** is compared exactly. A macOS clone has `core.ignoreCase` set, and git there names
  `*.KEY` for `x.key`; on Linux that rule doesn't ignore `a.key`. So `*.KEY` fails everywhere.

Cases checked against git, in tests and in the comparison that follows: `*.key`, `**/*.key`,
`/**/*.key`, `**/**/*.key`, `*`, `**`, `**/**`, `*key`, `?*`, `*?`, `*.k*`, and `*.ke?` pass;
`/*.key`, `/*/*.key`, `config/*.key`, `x.key`, `x*`, `?.key`, `prod*.key`, `*.KEY`, `*.[k]ey`,
`*[x]*`, `\*.key`, and `*.key/` fail; `*.key` in a nested `.gitignore` only fails; `*.key` followed
by `/*.key` fails.

## Reproduction, before and after

I ran the final test file on the unchanged check (`git show 8efae8a:src/sds/checks/secret_files_check.py`
swapped in, then restored), leaving out the five long-line tests, which on the quadratic reading
run for minutes each: 20 failed, 80 passed. The case in "Why" (`/*.key` and `/*/*.key`), and
`x.key`, `x*`, `?.key`, `*.[k]ey`, and `*[x]*` in place of `*.key`, each answered **passed**, as did
`*.KEY` under `core.ignoreCase`, `*.key` followed by `/*.key`, and `*.key` repeated in `x/.gitignore`.
Three #41 tests failed only on the new wording, and eight failed because `_trim` and `_every_name`
don't exist there.

After: all 105 tests in `tests/checks/test_secret_files_check.py` pass. The case in "Why" answers:

```
*.key isn't ignored everywhere: x.key by .gitignore line 3, x/x.key by .gitignore line 4,
sds-probe/x.key by .gitignore line 4
```

## Comparison with git

W-399's `.superpowers/compare/compare.py` (not committed), which I re-ran on `4c0d1e2`, builds a
repository for each case. The `*.env` and `*.password` lines are fixed, and the case's rules are
added for `*.key`. For each case, it asks git (`core.ignoreCase=false`) whether every one of 90
paths is ignored: 10 names (`.key`, `x.key`, `production.key`, `a.key`, `Z.key`, `[.key`, `a b.key`,
`x.key.key`, `k.key`, `ab-c_d.key`) in 9 folders (the root, `a/`, `a/b/`, `a/b/c/d/`, `x/`,
`sds-probe/`, `config/`, `x.key/`, `key/`). It compares that with the check's answer for `*.key`,
run with `core.ignoreCase` false and true.

The cases are as follows:

- 560 single rules: 8 prefixes (none, `/`, `**/`, `/**/`, `a/`, `**/**/`, `*/`, `x/`) times 35 cores
  (brackets, `?`, case, escapes, trailing spaces, `\ `, `**`, `***`) times 2 endings (none, `/`).
- 110 ordered pairs of 11 rules, negations included.
- 9 nested cases in `x/`, a probe folder.
- 22 nested cases I added (`compare2.py`, also run on `4c0d1e2`) in folders the probes don't visit, `a/` and `a/b/`:
  `!*.key`, `!production.key`, `!x.key`, `*.key`, `/x.key`, `!*`, `!b/`, and `!**/*.key` beside a
  root `*.key`, and `*.key`, `**/*.key`, and `*` with no root rule.

| Set | `core.ignoreCase` | Cases | Agree | Wrong passed | Over-report |
|---|---|---|---|---|---|
| W-399's | false | 679 | 623 | 0 | 56 |
| W-399's | true | 679 | 623 | 0 | 56 |
| Nested in `a/`, `a/b/` | false | 22 | 22 | 0 | 0 |
| Nested in `a/`, `a/b/` | true | 22 | 22 | 0 | 0 |

The 56 over-reports fall into the following groups:

- 21 rules with a bracket (read as matching nothing, by design).
- 6 rules anchored at the root that match every first part (`/*`, `/**`, `/?*`, `/*?`, `/***`,
  `/?**`): they ignore every top-level entry and so everything.
- 15 pairs where git names a later rule (`/*.key`, `x.key`, or `x/` after a wide one), the accepted
  last-rule over-report.
- 12 pairs where a negation such as `!x.key` comes before a wide rule that overrides it: the
  negation reading's own over-report from #41, left out.
- 2 nested cases (`*.key` or `/x.key` in `x/.gitignore`, beside a root `*.key`): a deeper
  `.gitignore` outranks the root, so git names it.

W-399 reports that before `/**/` was accepted, the same run found 18 more over-reports, all `/**/`
rules; I didn't re-run that version.

## Mutations

Each mutation was applied to `secret_files_check.py` with `.superpowers/mutate.sh`, the test file
was run, and the file was restored; the tree was clean after each run. W-402 ran every row but one
on `4c0d1e2`, against its 105 tests.

| Mutation | Result |
|---|---|
| A nested `.gitignore` counts (`_covers` source test off) | 2 failed |
| Any source counts as in the tree (`_in_the_tree` true) | 3 failed |
| A `.gitignore` named by a full path counts | 1 failed |
| Try only the bare suffix (`range(1)`) | 1 failed |
| Try one run fewer (`range(fixed + 1)`) | survived: an equivalent mutant (see the following text) |
| Read a rule's bracket as any one character | 2 failed |
| Don't accept `/**/` | 1 failed |
| Don't drop a leading `**/` | 4 failed |
| Don't jump over a `[:class:]` | 2 failed |
| Don't skip an escaped character in a bracket | 2 failed |
| Drop the space a backslash escapes | 3 failed |
| Any run of backslashes escapes the space (parity off) | 1 failed |
| A probe named by a negation counted as narrower | 1 failed |
| Every rule git names covers | 12 failed |
| The quadratic trailing-space regex back | 1 failed (the 200,000-space test; the run took 109 s) |
| Scan once per bracket (quadratic) | W-399's run: 3 failed (the long-line tests; the run took 570 s). Not re-run. |

`range(fixed + 1)` is equivalent because every pattern's suffix is non-empty. When a run of length
`fixed` matches with no `*` taking a run character, every non-`*` token is a `?` on the run, so the
suffix is matched by a `*` after them, which can take one more run character as well. I kept
`fixed + 2`: its correctness follows from the docstring's argument alone, without the suffix
condition.

## Tests and checks run

- `tests/checks/test_secret_files_check.py`: 105 passed in 17 s on `4c0d1e2` (9 to 10 s before the fixture set `core.ignoreCase`, which adds one git call to each test).
- `make check`, with `SDS_TEST_DATABASE` naming `sds_test_hq_w_402` on the local server, on `c122a2d`
  (merged with `main`, which was already up to date):

  ```
  lint: passed (267 Python files)
  format: passed (267 Python files)
  types: passed (267 Python files)
  tests: passed (4113 tests collected, 4112 passed: ... tests/checks/test_secret_files_check.py 106, ...)
  recorded failures: 1 failed
    tests/orchestrator/test_rule_2.py::test_rule_2_work_nothing_covers_waits_and_raises_an_alert: fixed by step 4, at The orchestrator
  areas: passed (268 files of code)
  words: passed (276 files)
  secrets: passed (325 files, and 534 versions of files and 44 commits)
  secret files: passed (3 patterns of secret files)
  all checks: passed
  ```

  The recorded failure is #42's, listed in `recorded_failures.toml`; `make check` judges it as listed.
- Long lines: five shapes in the tests (`!` and 20,000 `[`, `[\]`, `[[:`; 200,000 spaces; a rule of
  `*` and 20,000 `[`), each answering within 5 seconds. W-399 timed `_negations` after the change:
  20,001 `[` 0.054 s, 200,001 0.565 s; `[[:` repeated to 600,001 characters 1.836 s; before the
  change, `[[:` at 6,001 characters took 5.28 s. I didn't re-time these; the tests hold the bound.
- CI, PR #43, on `c122a2d` ([run 47188796876](https://github.com/AlobarQuest/sds/actions/runs/47188796876)):
  failed. `test_a_rule_that_ignores_the_probes_but_not_every_name_is_failed[*.KEY]` assumed macOS:
  `git init` there sets `core.ignoreCase`, so git names `*.KEY` for `x.key`; CI's Linux doesn't, so
  no rule ignores the probe and the reason is "isn't ignored". `make check`'s proof in
  `test_make_check.py` failed with it. `4c0d1e2` drops `*.KEY` from that list (the
  `core.ignoreCase` test keeps it) and sets `core.ignoreCase` off in the test fixture, so a macOS
  run reads as CI's does.
- CI, PR #43, on `4c0d1e2` ([run 47190800123](https://github.com/AlobarQuest/sds/actions/runs/47190800123)):
  passed. 4,112 collected, 4,111 passed (the one recorded failure). The tests check took 10m56s
  (from `types` passing at 19:58:48 to `tests` passing at 20:09:44 UTC); the job took 11m34s, under
  the 15-minute line. #41's run took 9m03s for 3,881 collected; this change adds 40 tests to
  `test_secret_files_check.py`; the whole file takes about 17 seconds locally.
- `uv run --project ~/Developer/code-standards code-standards risk --repo .`: `high-risk` (`secrets:`
  matches both changed code files by path).
- `/code-review` (on `main...HEAD` before the `_trim` fix): five nits. Fixed: `_trim` kept the
  space after an escaped backslash pair. Kept as concerns: the pattern shape (concern 4), brackets
  and anchored rules read as narrow (concern 2), the wall-clock test bound (concern 5), and a rule
  repeated in a nested `.gitignore` (concern 1). It also asked that #41's last-path-part test run
  end to end; the end-to-end case is `!x.env/a.md`, and the restored test runs on `_negations`
  because the coverage reading doesn't accept a `.env` pattern.
- `vendor-review` (diff `0572adef`, before the squash; the same code as `c122a2d`): complete, 2 of 2
  seats succeeded, `agy: off by configuration`. Codex approved with no findings. My Claude seat
  approved with one low finding, kept by the proof gate: coverage assumes each pattern is `*` then
  characters (`secret_files_check.py:234`). Reproduced: with `.env` as the pattern,
  `_covers((".gitignore", "1", ".env"), ".env")` returns False (`repro/test_shape.py`, 1 failed).
  On the listed patterns the shape test holds; concern 4. Nothing dropped. Blast radius:
  `secret_files_check.py` is imported by `own_checks.py` and its test file only.
- What the reviews didn't see: `/code-review` ran before the `_trim` fix (`_trim`'s parity and its
  test cases). `vendor-review` ran before `4c0d1e2`, which changes only the test file (the fixture's
  `core.ignoreCase` line and the dropped `*.KEY` case). Neither was re-run for those changes.

## Files changed

- `src/sds/checks/secret_files_check.py`: coverage (`_rules`, `_uncovered`, `_in_the_tree`,
  `_covers`, `_every_name`), linear reading (`_trim`, `_scan_ends`, `_bracket_end`), and the
  docstring.
- `tests/checks/test_secret_files_check.py`: the new tests; the fixture sets `core.ignoreCase` off;
  #39's three excludes tests tightened to the exact reason; three #41 tests' reasons updated for the second finding; #41's last-path-part
  test now calls `_negations`; a direct test of `_trim`.
- `README.md`: one sentence in the secret files paragraph.

## Self-review

- The finding for a probe no rule in the tree ignores keeps #39's wording, so
  `tests/checks/test_make_check.py` still passes unchanged; no new proof was added there.
- A finding names a pattern, a probe, a file, and a line, never a line's text (Code Brain 5).
- No exception is caught; no logging is added.

## Concerns

1. **Last-rule over-report.** git names the last rule that matches, so `*.key` followed by `/*.key`,
   `x.key`, or a folder rule such as `x/` fails, and a rule repeated in a nested `.gitignore` in a
   probe folder fails. A folder rule for `x/` or `sds-probe/` makes every pattern fail on that probe.
   W-399 noted a sound narrowing: if any probe's named rule covers the pattern, only a negation can
   un-ignore a secret file, and the negation reading already reads every `.gitignore`. That would
   pass `*.key` then `/*.key`, which the handoff asks to fail, so it isn't built.
2. **Over-reports by design.** A bracket in a rule covers nothing (`*.[kK][eE][yY]` fails), a rule in
   another case fails, and a root-anchored rule that matches every first part (`/*`, `/**`) fails.
   The finding says "isn't ignored everywhere", not "can't be shown", for these.
3. **Sources outside the tree.** The handoff's "Every folder" item allows a rule in "git's other
   sources outside the tree that the check already reads". The check reads them only to refuse
   them: #39's three tests fail a pattern only those ignore, and item 3 keeps every answer. So a rule
   there fails, as before.
4. **The shape the coverage reading relies on.** It's exact only for patterns that are `*` then
   characters. `test_every_pattern_is_a_star_then_characters_that_stand_for_themselves` fails if
   the list gains another shape; the check itself doesn't refuse one (`/code-review` and my own
   vendor-review seat raised this, as a nit).
5. **A wall-clock bound in a test.** The long-line tests assert under 5 seconds, as the handoff
   asks. The quadratic reading took over 70 s on the smallest shape, so the margin is wide, but a
   very slow runner could fail it with no regression.
6. **The vendor review's directory.** The handoff asks for it under `.superpowers/`;
   `review-prepare` refuses a directory inside the repository. I used
   `~/Projects/sds/.worktrees/hq-W-402-vendor-review`, beside my worktree, not `/tmp`. The main
   checkout's `.gitignore` ignores `/.worktrees/`, so its `repro/test_shape.py` reaches no check
   there.

## Left out, on purpose

- #39's follow-up 4: the other names in sds's `.gitignore` (`.env`, `.env.*`, `.envrc`, `.pypirc`).
  The list is security-standards' rule, and waits on the restated security standards.
- #39's follow-up 5: a relative `core.excludesFile`.
- #41's concerns 2 to 5 (over-reports), including the negation reading's over-report counted in the
  comparison.

## Rules followed

| Rule | How |
|---|---|
| 5 | Doesn't apply: the check has no flow; it answers at Verify and never sends work back. |
| 6 | Doesn't apply: the checks foundation writes no stage record. |
| 21 | Every git call keeps the helper's time limit, and a long line now reads in linear time, so the check can't stall; a second run changes nothing. |
| 30 | What git returns is checked before use: the field count is confirmed (couldn't check otherwise), and the rule git names is read as a glob and its source checked, not trusted as a pass. |
| 9 | The check blocks at Verify a tree that can commit a secret file; every earlier answer is kept. |
| 10 | Doesn't apply: no acceptance is recorded here. |
| 16 | The check asks git rather than taking the `.gitignore`'s word, and decides from the rule git names. |
| 27 | Doesn't apply: no release or fingerprint here. |
| 34 | Doesn't apply: no change to what Make runs; the check is Verify's own. |
| 11 | Doesn't apply: no record entry. |
| 28 | Doesn't apply: no record entry. |
| 12 | Doesn't apply: no client secret is held. |
| 23 | No secret is read or logged; a finding names a file and line, never its text, and no longer names a path in a person's home. |
| 35 | Doesn't apply: no lane. |

| Build quality | How |
|---|---|
| 1 | The patterns stay in `secret_files.py`; `.gitignore` is `IGNORE_FILE`, `**/` is `ANY_DEPTH`. |
| 2 | A probe passes only when the named rule is shown to cover the whole pattern; anything not shown fails. git failing stays couldn't check. |
| 3 | Each new function does one job and fits on a screen. |
| 4 | The shape coverage relies on is checked by a test. |
| 5 | 105 tests in the file, run in CI; each new part is guarded by a mutation, and the one survivor is shown equivalent. |
| 6 | Two dead conditions W-399 found by mutation were removed; no dead code is left. |
| 7 | The module docstring and `README.md` say what the check does. |
| 8 | The check is the machine check of D-104. |

## Standards followed

| Standard | How |
|---|---|
| Code Brain 4 | No exception is caught or swallowed. |
| Code Brain 5 | A finding names a pattern, probe, file, and line, never a file's contents or a rule's text. |
| Code Brain 3 | No logging added; nothing runs in production. |
| Infra Brain 591 | No token-shaped literal in any tracked file; `make check`'s secrets check passes. |
| Infra Brain 592 | No token-shaped literal in any commit on the branch; the secrets check reads the history. |
| Infra Brain 593 | No bootstrap token inline. |
| Infra Brain 211 | The PR targets `main`. |
| Infra Brain 2 | No secret or `.env` file is tracked; the check itself enforces it. |
| Infra Brain 212, 1032 | Not applicable. |
