Outcome: done

# Report: p2-s4-area-docstrings

## What I built

I changed only two docstrings. After sds #79, they say what Verify's and Release's stages do when a module's call is
asked again. No code changed.

- `src/sds/verify/__init__.py`, "Gives out:", states the following, read from `verify/stage.py` (`run`, `_files`,
  `_dependency_checks`, `_judged`) and `orchestrator/this_round.py`:
  - **The order of the calls, as the code makes them:** the locked version read's first call follows the files read's
    reply, whatever that reply says. So the locked version read's first call can come before the files read's next try.
    Of the reads that are asked again, the files read's next try comes first (`_judged` gives back `asked_again[0]`).
  - A failed check fails the round, whatever else couldn't check (D-110).
  - Only a read whose latest reply is the module's own couldn't check is asked again. Each try has a name of its own,
    up to `this_round.TRIES` tries of each read in a round. A reply that a person stood in for, and a reply that can't
    be read, are never asked again.
  - When a check couldn't check and no read is asked again, the stage raises an error by name, with no line.
- `src/sds/release/__init__.py` no longer says "and stops there". It says that the stage asks the write again for the
  module's own couldn't check, up to `this_round.TRIES` tries in a round. A reply that a person stood in for, a reply
  that can't be read, and the last try's couldn't check each raise an error by name. Every other answer raises an error
  by name too, since what Release gives out after the merge isn't built. "Gives out: The candidate, live in
  production." is unchanged.

Both files are still a lone docstring with its `Takes in:` and `Gives out:` parts.

### Wording choices

- **When Verify raises:** the handoff says "only after the last try's couldn't check". The code raises in more cases.
  `_judged` raises whenever a check couldn't check and no read is asked again. That includes a reply a person gave, a
  reply that can't be read, a dependency name not in npm's form (no call is made), and a statement or kind check that
  couldn't check. I stated the condition as the code has it, as HQ's choice 2 asks ("say what the code does").
- **Tries are counted for each read:** `this_round.tries` counts by call name, so I wrote "`this_round.TRIES` tries of
  each read".
- **Names of tries:** "a name of its own" for each try, and not "a new name", because `try_name` keeps the call's own
  name for the first try.
- **Release's "since" clause** applies only to the other answers. The last try's couldn't check raises because the
  tries are used up (`TRIES_USED`), not because the merge isn't built.
- I rewrapped the end of Verify's edited paragraph to 100 columns. The words of the lines after my edit are unchanged.

## Tests and checks run

`SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_442 make check`, the final run, after the report commit and
the merge of `origin/main` (`4e7b8b2`, already in the branch):

```
lint: passed (472 Python files)
format: passed (472 Python files)
types: passed (472 Python files)
tests: passed (6566 tests collected, 6566 passed …)
recorded failures: 0 failed
areas: passed (473 files of code)
words: passed (481 files)
secrets: passed (573 files, and 1069 versions of files and 112 commits)
secret files: passed (3 patterns of secret files)
all checks: passed
```

- CI on PR #80 (run 47513155359, `make check`, pass): `all checks: passed`, `tests: passed (6566 tests collected, 6566
  passed …)`, `areas: passed (473 files of code)`, `words: passed (481 files)`.
- `/code-review` (medium, `origin/main..HEAD`): no findings.
- `uv run --project ~/Developer/code-standards code-standards risk --repo .`: `normal`. The verdict isn't high-risk, so
  I didn't run `vendor-review`.
- No rule test and no new test, as the handoff says. No test or assertion changed. No recorded failure appeared.

## Files changed

- `src/sds/verify/__init__.py` (docstring only)
- `src/sds/release/__init__.py` (docstring only)
- `docs/superpowers/reports/p2-s4-area-docstrings-report.md` (this report)

## Self-review

I checked each sentence against the code at `4e7b8b2`:

- **The order:** `VerifyStage.run` gives back the locked read's call while `tries(...).replied is None`, before
  `_judged` runs. `_judged` gives back the first of `asked_again`, and the files read's is added first.
- **D-110:** `_judged` checks `FAILED` before `COULDNT_CHECK`.
- **Only the module's own couldn't check is asked again:** `its_own` compares the read's reason with `COULDNT_READ`.
  `Tries.asked_again` also requires `by_the_module`.
- **Release:** `_read` raises `NotByTheModuleError` and `CouldntCheckError` before any try is asked again.
  `_after_the_write` raises `CouldntCheckError(TRIES_USED)` once no try is left, and a named error for each other
  answer.

No number of tries is written in either docstring (build quality 1).

## Concerns

- None blocking. The handoff's wording "Only after the last try's couldn't check does the stage raise" is narrower than
  the code. I followed the code, as explained under "Wording choices".

## Rules followed

- **5 (the flow runs one way):** no behavior changed. The docstrings describe asking a read again within Verify's and
  Release's own round. Nothing returns to an earlier stage.
- **6 (every stage is accounted for):** not affected. Verify's text still says that the stage gives a line or raises
  by name.
- **21 (work never waits silently; a retry is safe):** both docstrings say that the module's own couldn't check is asked
  again, up to `this_round.TRIES` tries, and that the stage then raises by name.
- **25 (a module acts only on what its work names):** not changed. Release's call still names the member, as the
  unchanged `release/stage.py` docstring says.
- **30 (what arrives from outside is checked):** the docstrings say that a reply that can't be read is never asked
  again and raises by name.
- **9 (a change that breaks the app never rolled out):** not applicable. No behavior changed.
- **10 (two acceptances):** not applicable. Release's acceptance text is unchanged.
- **16 (SDS checks a step done by hand):** both docstrings say that a reply a person stood in for is never asked again.
- **27 (Release puts live the exact candidate Verify checked):** not changed. Release's area text keeps "Takes in: The
  exact candidate that Verify checked".
- **34 (Make can't change what Verify checks):** not applicable. No checks changed.
- **36 (a rolled-back change is held):** not applicable. Rollback isn't built here.
- **11 (the record names who acted):** not applicable. The docstrings name the module and a person, as the code reads
  them.
- **28 (SDS only adds to the record):** not applicable to text. Each try's call keeps a name of its own, as the
  docstrings say, so no try overwrites another.
- **18 (no instance holds the full hosting credential):** not applicable.
- **23 (a secret goes from the store to its user):** not applicable. No secret, log, or error text changed.
- **35 (the Warden's stop outranks everything):** not applicable.

## Build qualities

1. **Every fact has one home:** the docstrings refer to `this_round.TRIES` and never write the number.
2. **"Couldn't check" is never reported as "fine":** the texts say that couldn't check ends in another try or a named
   error, never a done line.
3. **One part does one job:** not affected. Docstrings only.
4. **Parts talk through a stated contract:** both area statements keep `Takes in:` and `Gives out:`, and
   `areas: passed (473 files of code)` confirms it.
5. **Tests prove behavior, and they run:** no behavior changed. All 6,566 existing tests ran and passed unchanged.
6. **Nothing dead stays:** I removed the stale "and stops there" and the stale "When a check couldn't check, it gives
   out an error by name".
7. **A document says what the code does:** this piece's purpose. Each sentence was checked against the code (see
   "Self-review").
8. **A standard that matters is checked by a machine:** the area check and the words check both passed.

## Standards followed

- **Code Brain 4 (BLOCK), never silently swallow an exception:** not applicable. No code changes.
- **Code Brain 5 (BLOCK), never log secrets:** not applicable. No code changes.
- **Code Brain 3 (BLOCK), structured JSON logs:** not applicable. No logging.
- **Roads `linting-formatting` and `ci-gate` (`STANDARDS.md`: comments say why, not what; docs match code):** the
  docstrings now match the code, and lint, format, and `make check` passed.
