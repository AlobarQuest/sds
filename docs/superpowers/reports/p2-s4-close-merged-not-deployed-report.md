Outcome: done

# Report: a closed work's record says it was merged but not deployed (W-513)

## What I built

- `src/sds/release/not_deployed.py`: `merged_but_not_deployed(place, entries) -> bool | None`, derived
  on read, never stored (HQ choice 1). True when the Warden's `Closed` is at Release, a reply to
  Release's write in the round put the candidate on the default branch, and Release has no done line
  in the close's round. None is couldn't check (choice 4, build quality 2).
  - The write is read only through Release's own reads: `stage.merged_in_this_round`, and, when that
    says no while a try has a reply, `ReleaseStage().run` on the same given, so the module's own
    couldn't check (Release would ask again) is told apart from a refusal. Nothing here restates how a
    merge reply is read (choice 2).
  - "Under any of its retry-suffixed names": the reads run on the record as it stood before each of
    the Warden's retries at Release, and as it stands. The record only grows (rule 28), so each prefix
    is a record that was, and on it `after_retries` names the write as it was then. A merge any read
    finds wins; otherwise any couldn't check gives None; otherwise false.
  - What Release's read raises when SDS can't judge (`NotAcceptedError`, `NotReleasableError`,
    `MakesLineError`, `NotByTheModuleError`, `CouldntCheckError`, `ActedOnError`) gives None.
    `BrokenGuaranteeError` (GitHub refused the write as off its base) gives false: the write didn't
    land. Each catch has a comment saying why it isn't swallowed.
- `src/sds/instance/web/record_reply.py`: `_place` takes the work's entries and gains
  `MERGED_BUT_NOT_DEPLOYED` beside `CLOSED` (choice 3); every other field and the entry rows are
  unchanged; `refusal` stays `refusal_to_accept`'s.
- Scope amendment, allowed by HQ's answer to my question (Change Manager reads the place in a closed
  form, so a new key alone made every Change Manager read couldn't check):
  1. `src/sds/instance/web/wire.py`: `MERGED_BUT_NOT_DEPLOYED = "merged_but_not_deployed"` beside
     `CLOSED`, and the docstring names it.
  2. `src/sds/change_manager/reading.py`: the key in `PLACE_FORM` as `(bool, NoneType)`, and a
     `merged_but_not_deployed: bool | None` field on `Place`.
  3. Existing tests under `tests/change_manager/` that build a place by hand gain the key
     (`acceptance/conftest.py`, `test_pages.py`, `test_reading.py`, `test_rule_30.py`).
  Plus the pre-authorized exact-key-set test `tests/instance/web/client_paths/reading/test_the_read_route.py`.
- HQ's answered question (`docs/superpowers/reports/p2-s4-close-merged-not-deployed-question-answered.md`,
  which HQ left in the worktree) is committed, since the clean-tree test fails on an untracked file.

## Tests (written before the code they guard)

The helper's tests were written and run first with the helper absent (they failed on
`ModuleNotFoundError`), then the helper was added.

- `tests/release/not_deployed/` (helper, no database):
  - true after done and after already there; after the Warden's retry with the merge answered under
    its suffixed name; after a merge before the retry, with or without a reply after it; after a
    merge in a later try that followed the module's couldn't check.
  - false with no reply to the write; after each refusal (`Why` each); after a refusal on both sides
    of a retry; with a Release done line in the round; closed at Propose; not closed.
  - None for the module's own couldn't check, and for couldn't check in every try.
  - `test_rule_30.py`: None for each unreadable reply (Release's own `UNREADABLE` cases), a person's
    reply, a reply that acted on another member, a reply about another candidate.
- `tests/instance/web/client_paths/reading/merged_not_deployed/` (the reply):
  - `test_the_place.py`: the whole place for a work closed at Release is the expected dict plus the
    new field: true for done and already there, false with no merge, null for each unreadable reply
    (never false), and true through the read route on PostgreSQL.
  - `test_rule_23.py`: for every answer, the field is true, false, or null, and the place holds no
    commit, base, tip, or reply text.
- `tests/change_manager/test_merged_but_not_deployed.py` (HQ asked for it): the reader takes true,
  false, and null as they are, and a place with `"true"`, `0`, `1`, `[]`, or `{}` couldn't check.

## Checks run

- Locally: `uv run pytest tests/release tests/change_manager`: 1204 passed. The helper's and the
  reply's tests that don't need PostgreSQL pass. Local `make check`: lint, format, types, recorded
  failures (0), areas, words, secrets, secret files, pins, and exception text all passed. Its tests
  step failed only on PostgreSQL connection errors (see Concerns), and on the clean-tree test while
  this report was uncommitted.
- `code-standards risk`: `normal`.

## Proof

- CI run **48715970214** on PR #154 (head `ea02132`, the restore commit, on `origin/main` at `35bbee6`):
  conclusion success. `tests: passed (11105 tests collected, 11105 passed: …)`, `recorded failures: 0
  failed`, `words: passed (848 files)`, `exception text: passed (839 files of Python)`, `all checks:
  passed`.
- The count rises by exactly the tests added. Main moved to `35bbee6` (#153) before my push, and I
  based on it. Its CI run 48715561228 collected 11,055 (#151's 11,048 at `8aa32c7` plus #153's). This
  change adds 50 (26 in `tests/release/not_deployed/`, 16 in
  `tests/instance/web/client_paths/reading/merged_not_deployed/`, 8 in
  `tests/change_manager/test_merged_but_not_deployed.py`): 11,055 + 50 = 11,105.

## Self-review

- The branch's first commit was a soft reset of my tree onto `origin/main` after #153 had landed,
  so it carried #153's eight files back to their earlier text. I caught it from the diff stat after
  the push, and since force pushing isn't allowed, a second commit restores them from `origin/main`.
  The PR's diff against `main` holds only this change's 17 files (checked with `git diff --stat`).
- `/code-review` (medium) on the diff gave four findings:
  - "`_merged` doesn't catch `NoReleasePartError` or `ValueError`": not changed. `run` reaches
    `_after_the_merge` (the only raiser of `NoReleasePartError`) only for done or already there, and
    `merged_in_this_round` reads the same latest try on the same path and returns True first, so it
    can't be raised here. `try_name`'s `ValueError` is for a try number outside 1..TRIES, which
    `tries` never passes. Catching either would hide a real defect (Code Brain 4).
  - "the given uses the place's round, not the close's": not changed. A close is added at the stage
    and round where the work stands, and a closed work never moves, so they're the same.
  - "the field is worked out on every read": accepted; it returns early for every work not closed at
    Release, and only those replay Release's read, once per retry plus one.
  - "WIP commit message and a question file": the branch's commit message was rewritten before the
    push; the answered question file stays committed (see above).
- `code-standards risk`: `normal`, so `vendor-review` wasn't needed.

## Concerns

- PostgreSQL-backed tests can't run on this host as the harness runs them: `pg_hba.conf` trusts only
  `devon` over TCP, and the roles `tests/record/conftest.py` makes have no password, so each such
  test errors with `fe_sendauth: no password supplied`. The same errors happen on unmodified `main`
  (checked `tests/instance/web/test_health.py` with my change set aside). CI ran them; see the proof.
- Choice: an unanswered write call gives false, as the handoff lists ("no merge reply yet: false"),
  though a write placed but not answered may have landed. The module's own couldn't check, by
  contrast, gives None (build quality 2); the handoff didn't list that case.
- Choice: when a merge is found in any read and another read couldn't check, the answer is true,
  since the merge landed either way.

## Rules followed

- 5 (flow runs one way): nothing moves work; the helper only reads.
- 6 (every stage accounted for): unchanged; HQ put stage lines after a close out of scope.
- 9 (a change that breaks the app never rolled out): not touched; no deploy or rollback.
- 10 (two acceptances): Release's own acceptance check runs inside the read; a record without one is
  couldn't check, not true.
- 11 (record names who acted): the reads rest on Release's, which take only the module's own reply.
- 18 (no full hosting credential): not touched.
- 21 (never waits silently; retries safe): the module's own couldn't check, which Release asks again,
  is couldn't check here, never false; the read is pure, so running it again is harmless.
- 23 (secrets never in a log or the record): the field is a boolean or null; `test_rule_23.py` shows
  the place holds no commit, base, tip, or reply text.
- 25 (a module acts only on what the work names): a reply that acted on another member is couldn't
  check (via `ActedOnError`).
- 27 (Release puts live the candidate Verify checked): a reply about another candidate is couldn't
  check, via Release's strict read.
- 28 (only adds to the record): nothing is stored; the field is derived on read, and the prefixes
  rest on the record only growing.
- 30 (outside input checked): the merge reply is read only through Release's strict read;
  `tests/release/not_deployed/test_rule_30.py`.
- 35 (the Warden's stop): not touched.
- 36 (a rolled-back change is held): not touched.

## Build qualities

1. One home: the key is in `wire.py`; the merge read is Release's; the fact is derived, not copied
   onto `Closed`.
2. Couldn't check is null, never false, on the wire and in Change Manager's reader.
3. The helper is one small module with one job.
4. The contract between the instance and Change Manager is the closed place form, and the reader
   checks it (`test_merged_but_not_deployed.py` in `tests/change_manager/`).
5. Tests prove each case listed in the handoff and run (CI, below).
6. Nothing dead: no unused code was added.
7. The docstrings of `wire.py`, `record_reply.py`, and the helper say what the code does.
8. The existing checks (words, exception text, areas) cover the change; no new standard.

## Standards followed

- Code Brain 5: no reply text, commit, or branch reaches the field, a reason, or an error.
- Code Brain 4: each catch becomes an answer by name (None or false), with a comment saying why it
  isn't swallowed; unexpected errors are not caught.
- Code Brain 3: no log line added.
- Code Brain 8: no error text is in any answer; errors are matched by type only (exception text check
  passes).
- `linting-formatting`, `ci-gate`, `testing-strategy`: Ruff format and lint pass in `make check`;
  CI's gate ran the full suite; tests are behavioral, parametrized over the reply cases.
