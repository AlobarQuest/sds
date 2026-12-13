Outcome: done

# Report: the footprint's Make part, the landlord's name for the member's repository (piece L5b2c1)

Branch `hq/p2-s4-footprint-make-part`, based on `origin/main` at `d7d860b` (sds #206). `origin/main` hadn't
moved when I merged it before the push.

## What I built

1. **`MakePart(member, repository)`** in `src/sds/members_and_directives/footprint.py`: a frozen dataclass.
   `__post_init__` refuses a non-`Member` with "a footprint's Make part is for a member" and a repository
   that `landlord_replies.is_a_name` rejects with "a footprint's repository isn't a name the landlord
   gives". Neither refusal repeats a value. It has one shape and no "doesn't" variant, since every member
   starts as a repository. **`ReadsMakeParts.make_part(member: MemberName) -> tuple[Member, MakePart]`** is
   documented as `ReadsReleaseParts` is: it raises when the part can't be read, including when none is
   kept. The module docstring now covers both parts.
2. **`Given.make_part: MakePart | None = None`** in `src/sds/orchestrator/stage_contract.py`. Its docstring
   says the conveyor passes it in only at Make, on every step, for work whose first entry names its member.
   The module docstring now names both reads a given can hold.
3. **In `src/sds/orchestrator/conveyor.py`:**
   - `Orchestrator.make_parts: ReadsMakeParts | None = None` sits beside `release_parts`, with its docstring
     line.
   - `_needs_the_make_part` returns true at Make for work whose first entry names its member. `_make_part`
     reads the part, or gives back the refused step.
   - **Constants:** I added two new fixed-word constants, `NO_MAKE_PARTS` ("Make needs the member's
     footprint Make part") and `ANOTHER_MEMBERS_MAKE_PART` ("the footprint Make part read is for another
     member, or isn't one"). `ANOTHER_MEMBERS_PART` names the Release part in its words, so it can't serve
     both parts.
   - **Shared code:** `_release_part` and `_make_part` share one module-level function,
     `_footprint_part[Part]`. It holds what the two would otherwise copy: the expected `MemberName` from the
     first entry, the `try`/`except Exception` with its "not swallowed" comment, the refusal that names
     only the error's type, and the check of member, kind, and both members' names. Each reader method
     keeps only its own reader, its "not joined" refusal, and its kinds and words. The function is about
     25 lines. I chose sharing because a second copy of the same check would give one fact two homes (build
     quality 1), while the shared function still does one job (build quality 3).
   - **Release's behavior is unchanged:** the same fixed words, and the same text for a read that couldn't
     be read.
4. **Nothing reads the part yet.** There is no Make stage, setting, store, migration, or entry kind in this
   piece.

**A small choice:** `MakePart` takes its fields by position or by name. It isn't `kw_only` the way
`Deploys` is: it has only two fields, and the member check catches them swapped.

## Tests (written and committed before the code: `a60a735` before `3d32677`)

- `tests/members_and_directives/test_make_part.py` checks the good shape, building by name and by position,
  that both fields are needed, that the part is frozen, and that a 63-character name is accepted.
- `tests/members_and_directives/make_part/test_rule_30.py` checks each refusal (a non-member, and 11 shapes
  that aren't a landlord's name), and that no refusal repeats the value.
- `tests/orchestrator/make_part/`, modelled on `release_part/`:
  - `test_at_make.py`:
    - At Make, the scripted stage gets the member's Make part.
    - Across a whole run, the reader is asked once per Make run and never at another stage, and every other
      stage's `given.make_part` is None.
    - With no reader joined, the step is refused with `NO_MAKE_PARTS` and nothing is added.
    - Work with no first entry reads no part.
  - `test_rule_21.py`: a reader that raises refuses the step, naming only the error's type, and adds
    nothing. The next step asks again and runs.
  - `test_rule_30.py` covers these cases:
    - A part for another member, another client's member, or a mismatched member and part is refused with
      `ANOTHER_MEMBERS_MAKE_PART`.
    - A Release part, a name in place of a member, or a bare string in place of a part is refused the same
      way.
    - A reader that raises with the marker in its text is refused naming only `LookupError`.
    - A reader that gives no pair is refused naming `TypeError`.
    - No refusal holds the marked repository name.

**Fixture change (no assertion changed):** the shared `Flow` in `tests/orchestrator/conftest.py` now joins a
default `MakeParts` reader. It gives each asked member a Make part. Without it, about 600 existing tests whose
flows add a first entry and pass Make were refused at Make, and none of their assertions needed to change.
The new tests join their own reader, or None, in its place. The pre-authorized change, to a test that lists
`Given`'s or `Orchestrator`'s fields, wasn't needed: no test lists them.

## Checks run

- **Before the code:** the new tests failed. The conftest's `MakePart` import gave an `ImportError`.
- **After the code:**
  - The new tests, `tests/members_and_directives`, and `tests/orchestrator/release_part` passed: 224 tests.
  - Before the fixture change, the orchestrator, release, watch_and_report, make, verify, instance, and
    record folders gave about 600 failures, all Make refusals. After it, 5,820 passed. The 14 failures and
    1,114 errors left were all this host's PostgreSQL refusing the test roles over TCP (`fe_sendauth: no
    password supplied`). The roles that `tests/record/conftest.py` creates have no password, which is the
    same local limit earlier sds workers reported. CI's database has no such limit.
- **Linting and types:** `ruff check`, `ruff format --check`, and `pyright` on the changed files gave no
  findings.
- **Collected tests:** 15,811, from `pytest --collect-only` on this branch.
- **`make check`:** I ran it after committing this report. Its result and CI's are under "Final check" below.
- **Types:** the first local `make check` found two pyright errors in my new test: the shared flow's
  `make_parts` was typed too narrowly. Commit `0516f2e` fixed them, and `pyright` is now clean on the whole
  repository.
- **`code-standards risk`:** `normal`, so no vendor review is needed.
- **`/code-review` (medium):** no correctness findings, and two nits:
  - **The `read` type.** The reader's return type wasn't tied to the part's type. I fixed it in `ea6bca8`:
    `read` is now `Callable[[MemberName], tuple[Member, Part]]`, and pyright is clean.
  - **No caller joins `make_parts`.** A caller that doesn't join `make_parts` refuses Make for work with a
    member. No code in `src/` builds an `Orchestrator` today, so nothing breaks now. That wiring is the
    caller's, as for `release_parts`: see Concerns.

## Files changed

- `src/sds/members_and_directives/footprint.py`
- `src/sds/orchestrator/stage_contract.py` (item 2 only)
- `src/sds/orchestrator/conveyor.py` (item 3 only)
- `tests/members_and_directives/test_make_part.py` (new)
- `tests/members_and_directives/make_part/test_rule_30.py` (new)
- `tests/orchestrator/conftest.py` (the default Make part reader, typed as `ReadsMakeParts | None`)
- `tests/orchestrator/make_part/conftest.py`, `test_at_make.py`, `test_rule_21.py`, and `test_rule_30.py` (new)

## Self-review

- **Release's refusal words:** the shared function keeps them exactly. The Release tests in
  `tests/release` and `tests/orchestrator/watch_and_report` pass unchanged.
- **The constrained type parameter** `Part: (ReleasePart, MakePart)` passes pyright for both callers.
- **The `isinstance` checks stay:** the reader's output comes from outside, so the code still checks it at
  runtime (rule 30).
- **Ended work:** `_run` reads the Make part only when the conveyor runs Make's stage. Work cancelled or
  closed after Make never runs Make again, so it never reads the part.

## Concerns

- **The default reader in the shared test flow.** It means most conveyor tests pass Make with a Make part,
  so only `tests/orchestrator/make_part/` proves the refusals. The default sits in a test fixture under
  `tests/orchestrator/`, which this piece owns, so it isn't a stop point. HQ may still want to know about it.
- **Wiring is still to come.** Whatever builds the instance's `Orchestrator` (not in `src/` yet) must join
  `make_parts` when it joins `release_parts`. Otherwise every Make step for work with a member is refused,
  and Make's time limit raises the work.
- **The local database.** I created `sds_test_hq_w_565` with `createdb` and left it in place. The
  database-backed tests can't log in to it here (see "Checks run"), so CI is the proof for those.

## Rules followed

- **5 (the flow runs one way):** nothing here moves work. A refused step leaves the work where it stands.
  `test_at_make.py`'s whole run moves forward and finishes.
- **6 (every stage is accounted for):** Make isn't skipped when the part can't be read. The step is refused
  and adds nothing, so Make still runs later and writes its own line. `test_rule_21.py` shows the step
  after the refusal runs the stage.
- **21 (work never waits silently; a retry is safe):** a failed read gives a refused step, the next step asks
  again, and Make's time limit raises work that stays refused. `tests/orchestrator/make_part/test_rule_21.py`
  holds this.
- **30 (what arrives from outside is checked before use):** two places check it.
  - The part is checked when it's built, by `tests/members_and_directives/make_part/test_rule_30.py`.
  - The reader's answer is checked at Make, by `tests/orchestrator/make_part/test_rule_30.py`.
- **34 (Make can't change what Verify checks):** doesn't apply. No model is called, and nothing here
  produces anything Verify checks.
- **11 (the record names who acted):** doesn't apply. This piece adds no entry: a refusal adds nothing, as
  `test_at_make.py` and `test_rule_30.py` check.
- **28 (SDS only adds to the record):** nothing here writes, edits, or removes a row. A refused step leaves
  the record as it was, which the same tests check.
- **37 (a model's work has a budget):** doesn't apply. No model is called.
- **23 (a secret never appears in a log or the record):** the repository name isn't a secret. In the same
  style, no refusal repeats the name or an error's text, which `tests/orchestrator/make_part/test_rule_30.py`
  checks.
- **35 (the Warden's stop outranks everything):** unchanged. The Make part is read inside `_run`, which the
  conveyor reaches only after its existing stop check.

## Build qualities

1. **One home for each fact.** The member-and-kind check and the read's refusal live once, in
   `_footprint_part`. The repository name lives only in the footprint, not in a setting.
2. **"Couldn't check" is never "fine".** A read that can't be done, or a wrong part, is a refusal, never a
   part.
3. **One part, one job.** `_footprint_part` reads and checks one footprint part. Each reader method only
   picks its reader, its words, and its kinds.
4. **A stated contract.** `ReadsMakeParts` is the contract, and the conveyor checks what the reader gives
   back.
5. **Tests prove behavior and run.** The new tests failed before the code and pass after it.
6. **Nothing dead stays.** The old body of `_release_part` was replaced, not left beside the new one.
7. **Documents say what the code does.** The footprint, `Given`, and `Orchestrator` docstrings were updated.
8. **Machine-checked standards.** No new standard is added here.

## Standards followed

- **Code Brain 4 (never swallow an exception):** the one `except Exception` in `_footprint_part` carries a
  "Not swallowed" comment and becomes a named refused step.
- **Code Brain 5 (never echo secrets or a full body):** no refusal repeats a footprint value or an error's
  text. The tests check this with a marked name.
- **Code Brain 3 (structured logs):** no log line is added.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:**
  - Ruff and pyright are clean.
  - `make check` and the repository's workflow are unchanged.
  - The tests were written first and test behavior.
  - The code matches on exception types only.

## Final check

- **CI on PR #207**, run 49061112152, on head `0516f2e`: `make check` passed.
  - `tests: passed (15811 tests collected, 15811 passed)`
  - `recorded failures: 0 failed`
  - `areas: passed (1215 files of code)`
  - `words: passed (1224 files)`
  - `secrets: passed (1451 files, and 2996 versions of files and 241 commits)`
  - `all checks: passed`
- **Locally, `make check`** on `1e8261a` gave `all checks: failed: types, tests`.
  - **Types:** commit `0516f2e` fixed them, as above.
  - **Tests:** I listed every failure and error from a JUnit XML run.
    - 1,149 are this host's `fe_sendauth: no password supplied`.
    - The other 3 follow from it: two `/health/ready` tests get "couldn't check" because the database can't
      be reached, and `test_the_clean_tree_is_passed` runs `make check` inside the test and sees those
      failures.
    - None comes from this change.
  - **The other checks passed:** recorded failures 0 failed, and areas, words, secrets, secret files, pins,
    and exception text all passed.
- **Collected tests:** 15,811. The handoff gives 15,674 on #206's head. I didn't recount `main`, so this
  report doesn't state how much of that difference comes from this branch's tests.
