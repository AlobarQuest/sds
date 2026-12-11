Outcome: done

# Report: stuck and retry say what they now hold (p2-s4-stuck-retry-wording)

PR: https://github.com/AlobarQuest/sds/pull/155 (not merged). Branch `hq/p2-s4-stuck-retry-wording`,
based on `origin/main` `a315a89`. I merged `origin/main` before the push, and nothing was new.

## What I built

These are text-only changes. Docstrings, refusal texts, and the tests that pin those texts now name
all three reasons work is stuck at Release and both things a retry can name. No code path changed.

1. `Returned.stuck_on` (`src/sds/orchestrator/stage_contract.py`): names the call whose reply holds
   why the work is stuck. That is GitHub's refusal of the merge (D-127), the landlord's refusal of
   the deploy (D-143), or the head read that found the default branch moved past the merge (D-147).
2. `Stuck` (`src/sds/orchestrator/entries.py`): states the same three cases. The named reply is the
   one home of what was said (GitHub's or the landlord's words, or the moved head), and the entry
   holds none of it. The rest of the docstring is unchanged: the name is `call_name`, and a matching
   `Retried` answers it.
3. `Retried.__post_init__`'s refusal now says: "a retry names the call of the stuck entry or the
   Release reply it retries". `tests/orchestrator/stuck/test_the_retry.py` pins the new text.
4. `retried_check.NAMES_NO_STUCK` is renamed `NAMES_NOTHING_TO_RETRY`, and its text is now "it names
   neither a kept stuck entry nor a kept reply at Release at its work, stage, round, and call name".
   The old prefix is gone. The text holds no commit id and no reply text (rule 23).
   `tests/record/test_retried.py`'s `REFUSED` substring is updated. The refusal's code path is
   unchanged, and the module was the only user of the constant.
5. Other `src/` docstrings that said stuck means only GitHub's refusal, fixed the same way:
   - `src/sds/orchestrator/closing.py` module docstring: Release raises work as stuck for the three
     reasons. The paragraph is re-wrapped to 100 columns.
   - `src/sds/orchestrator/retrying.py` module docstring: same change, and also re-wrapped.
   - `src/sds/record/errors.py`, `RefusedRetriedError` docstring: "names neither a kept stuck entry
     nor a kept reply at Release at its work, stage, round, and call name".
   - `src/sds/release/__init__.py` package docstring: it said only GitHub's refusal gives stuck
     work. It also said "for an app that deploys, the deploy and its check of the running commit
     aren't built", which has been false since #149, #153, and #154. That sentence sat next to the
     stuck sentence, and leaving it would have made the paragraph contradict itself (build
     quality 7). It now says `deploy.after_the_merge` reads the head, deploys, and reads the running
     commit, and gives the work out as stuck when the head moved (D-147) or the landlord refused
     (D-143). "A candidate refused as off its base raises an error by name" is kept.

I checked these and left them alone because they are already accurate:
- `release/stage.py` describes the stage's own merge and points to `sds.release.deploy` for the
  deploy.
- `release/deploy.py` already lists the D-143 and D-147 cases.
- `record/samples.py:211` describes one sample, which really is a GitHub refusal.

## Tests and checks run

- `uv run ruff check .`: All checks passed. `uv run ruff format --check .`: 839 files already
  formatted.
- `make check` on the local host: areas, words, secrets, secret files, pins, exception text, and
  recorded failures (0 failed) all passed. Lint and format passed after re-wrapping.
- Full local pytest: 15 failed, 10,079 passed, 1,011 errors, which is **11,105 collected, equal to
  the handoff's count**. Every error and failure except one is a PostgreSQL connection refusal. This
  host's `pg_hba` trusts only `devon` over TCP and asks scram for every other role, and the record
  tests log in as roles they create without a password. The one other failure is
  `test_the_clean_tree_is_passed`, which ran before the commit. None of these come from this change.
  CI, which has its own server, is the authority.
- `code-standards risk --repo .`: `normal`, so vendor-review was not required and was not run.
- `/code-review low main...HEAD`: no findings.

## Proof

CI run `48738804178` (PR #155, workflow `Check`, job `make check`) ended `success` on commit
`ac5ec9b`. Its lines:

```
tests: passed (11105 tests collected, 11105 passed: ...)
recorded failures: 0 failed
words: passed (848 files)
exception text: passed (839 files of Python)
all checks: passed
```

11,105 collected is the same as `a315a89`'s count, and recorded failures stay 0. This run was on the
code commit. The report commit that follows changes only this file, and its CI run is on the PR.

## Files changed

- `src/sds/orchestrator/stage_contract.py`
- `src/sds/orchestrator/entries.py`
- `src/sds/orchestrator/closing.py`
- `src/sds/orchestrator/retrying.py`
- `src/sds/record/retried_check.py`
- `src/sds/record/errors.py`
- `src/sds/release/__init__.py`
- `tests/orchestrator/stuck/test_the_retry.py` (pinned text only)
- `tests/record/test_retried.py` (pinned text only)
- this report

## Self-review

- No behavior changed. The only runtime string changes are the two refusal texts the handoff names.
  Both still match on type (`ValueError`, `RefusedRetriedError`), and no code reads their text.
- No new names were needed. The words check passed on all 848 files.
- The only tests touched are the two that pin the changed texts, so the collected count is
  unchanged.

## Concerns

- **`Stuck.said` still says only GitHub's case** (`entries.py`, the `said` property): "GitHub
  refused the merge at Release, and its reason is in the record, in the reply to the call …". A
  stuck entry from the landlord's refusal or from a moved head says the same thing, which is wrong
  for those cases. This is a runtime text, not a docstring, and the handoff rules out behavior
  changes, so I left it. A follow-up could make it name only the call, for example "the work is
  stuck at Release, and why is in the record, in the reply to the call …", and update the tests that
  pin it.
- **Conformance labels:** `record/conformance.py`'s case `_a_retry_naming_no_stuck_entry_is_refused`
  and its label "a retry that names no stuck entry" (plus the matching expectations in
  `tests/record/test_conformance.py`) name only the stuck case. The case still keeps a stuck entry
  and a reply in another round, so the label is incomplete rather than wrong. It is not the
  `NAMES_NO_STUCK` text, so I left it.
- **Local PostgreSQL:** the handoff says "no password is needed on this host". That holds for
  `devon`, but not for the roles the record tests create, so the PostgreSQL tests can't pass on this
  host. CI covers them.

## Rules followed

- 5 (the flow runs one way): no flow change. The texts describe Release only.
- 6 (every stage is accounted for): no change to stage lines. The `Returned` docstring still says
  the stuck entry is recorded instead of the line.
- 21 (work never waits silently; a retry is safe): the retry refusal now says plainly what a retry
  may name. Behavior is unchanged.
- 30 (outside input is checked before use): no change. The docs name the checked replies that hold
  why work is stuck.
- 9 (a breaking change never rolled out): does not apply, because nothing about rollout changed.
- 10 (two acceptances): does not apply, because acceptance is untouched.
- 27 (Release puts live the exact candidate): does not apply. The `release/__init__` text still says
  the done line names the candidate's commit.
- 36 (a rolled-back change is held): does not apply.
- 11 (the record names who acted): no change. `by_whom` is untouched.
- 28 (SDS only adds to the record): no change to the record's write path.
- 18 (no instance holds the full hosting credential): does not apply. The text says the landlord
  refused the deploy, as before.
- 23 (a secret never appears in the record or a log): the new refusal texts hold no commit id, reply
  text, or words from GitHub or the landlord. Docstrings repeat that the reply is the only home of
  what was said.
- 35 (the Warden's stop outranks everything): does not apply.

## Build qualities

1. Every fact has one home: the refusal text stays in one constant, now named for what it is
   (`NAMES_NOTHING_TO_RETRY`). The docstrings point to the reply as the one home of what was said.
2. "Couldn't check" is never "fine": no check answers changed.
3. One part does one job: no structural change.
4. Parts talk through a stated contract: the `Returned.stuck_on` contract docstring now states all
   three cases.
5. Tests prove behavior, and they run: the two pinned-text tests are updated, and the count is
   unchanged.
6. Nothing dead stays: the old prefix text is removed, and the stale "deploy isn't built" sentence
   in `release/__init__.py` is removed.
7. A document says what the code does: this is the purpose of the change (items 1 to 5).
8. A standard that matters is checked by a machine: the words, exception text, lint, and format
   checks all pass.

## Standards followed

- Code Brain 5 (BLOCK, never log or echo secrets): no reply text reaches either refusal, and no log
  line was added.
- Code Brain 4 (BLOCK, never swallow an exception): no handler changed.
- Code Brain 3 (BLOCK, structured JSON logs): does not apply, because no log line was added.
- `linting-formatting`: Ruff check and format pass at 100 columns.
- `ci-gate`: the PR runs the repository's `Check` workflow (run id above).
- `testing-strategy`: only the tests that pin the changed texts were updated, and no new test was
  needed for a text-only change.
