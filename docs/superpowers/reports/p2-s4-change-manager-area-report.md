Outcome: done

# Report: Change Manager becomes an area of the sds repository

Branch `hq/p2-s4-change-manager-area`, from `origin/main` at `e689c13`, then merged with `origin/main`
at `c368479` ("Add the record") after the PR opened. PR: https://github.com/AlobarQuest/sds/pull/11.

## What I built

- `src/sds/checks/areas.py`: added `Area("Change Manager")` as the last entry of `AREAS`. Its
  directory is `change_manager`. The seven stages stay first and in the flow's order.
- `src/sds/change_manager/__init__.py`: the area's statement, a docstring only, with three
  paragraphs after the name:
  - `Takes in:` the record, read through the instance's path for reading it, and a client's answer,
    with the client's signed login token.
  - `Gives out:` one answer for one proposal version, approve or refuse, with a reason if the client
    gives one; and a client's acceptance of work they asked for. Each is written to the record
    through the instance's path for adding an answer. What it gives out when a client doesn't accept
    the result is not settled.
  - It runs outside the instance, as its own image, and holds nothing but sessions.
- `tests/checks/test_area_check.py`: five new ordinary test cases (no rule tests).
- `README.md`: the opening paragraph listed Change Manager as having its own repository. It now
  lists Change Manager among the areas. The landlord still has its own repository. `CLAUDE.md`
  doesn't list the areas, so I didn't change it.

There's no other code: no image, Dockerfile, route, or rule test.

## Tests and checks run

After merging `origin/main` at `c368479`, `make check` on the merge passed every check: lint,
format, and types on 163 Python files; tests with 2375 collected and 2375 passed; recorded failures
0 failed; areas passed on 164 files of code; words passed on 172 files; all checks: passed. The
record's tests need a PostgreSQL test database. I created `sds_test_hq_w_367` on the local server
and set `SDS_TEST_DATABASE` to it. The name follows the `sds_test` pattern in
`tests/record/conftest.py` and my worker id.

Before the merge:

The final `make check` ran on `dd103be` and exited 0:

```
lint: passed (131 Python files)
format: passed (131 Python files)
types: passed (131 Python files)
tests: passed (2027 tests collected, 2027 passed: ...)
recorded failures: 0 failed
areas: passed (132 files of code)
words: passed (140 files)
all checks: passed
```

- Collected-test count: 2027, all passed. `tests/checks/test_area_check.py` has 29.
- Written first (TDD): all five new test cases failed before the area and its statement existed.
- `code-standards risk --repo .`: `normal`, so I didn't run `vendor-review`.

### Mutations

I ran the areas check (`run_check("areas", check_areas(...))` on the worktree) with each mutation,
then reverted it. The check passed again after both reverts, and `git status` showed only the
intended changes.

1. Statement without its `Gives out:` paragraph:
   `Answer.FAILED src/sds/change_manager/__init__.py doesn't state what follows 'Gives out:'`
2. `Area("Change Manager")` removed from `AREAS` while `src/sds/change_manager/__init__.py` exists:
   `Answer.FAILED src/sds/change_manager/__init__.py is outside every area`

## Files changed

- `src/sds/checks/areas.py`
- `src/sds/change_manager/__init__.py` (new)
- `tests/checks/test_area_check.py`
- `README.md`
- `docs/superpowers/reports/p2-s4-change-manager-area-report.md` (this report)

## Self-review

- **Where the tests are:** I put them in `tests/checks/test_area_check.py`, next to the area check's
  other tests. `tests/change_manager/` would hold the area's own behavior, and the area has none
  yet. The new test cases are:
  - `src/sds/change_manager/part.py` and `tests/change_manager/test_part.py` are inside an area.
  - A statement without `Gives out:`, without `Takes in:`, or with the wrong name is failed, and
    the reason names `src/sds/change_manager/__init__.py`.
  - A missing statement file is failed, and the reason says Change Manager has no statement.
- **`/code-review` findings (medium):**
  - Fixed: the missing-file test now also asserts `Answer.FAILED`, compared with `is`.
  - Kept: the reviewer said the new tests repeat the generic per-area tests. The generic tests build
    their tree from `AREAS`, so they still pass when Change Manager is removed. The new tests name
    `change_manager` directly and fail if it's removed, which the handoff asks them to prove.
  - Kept: the reviewer questioned the third paragraph. The handoff asks for it, and the model says
    both facts: "built as its own image and run on its own" and "It holds nothing but sessions."

## Small choices

- **Place in `AREAS`:** last, after the orchestrator. That matches the model's order: stages,
  modules, foundations, Change Manager. It's still after the seven stages, as the handoff asks, and
  `tests/orchestrator/test_stages.py` passes unchanged.
- **"Not settled":** the model doesn't say what happens when a client doesn't accept the result of
  work they asked for. The `Gives out:` paragraph says that's not settled, in the same style as
  Decide's statement. Everything else in the two paragraphs comes from the model's "Change Manager"
  section.
- **Path names:** the model's "two paths: read the record, and add an answer" is written as "the
  instance's path for reading it" and "the instance's path for adding an answer".
- **Third paragraph:** it says "outside the instance", as the handoff gives it. The model also says
  it runs beside its client's instance, one for each client. I left that out because the handoff
  didn't ask for it.

## Concerns

- **Stop point hit: words and the model's own wording.** My first draft said a client's answer
  "carries the client's signed login token", from the model's "Each answer carries the client's
  signed login token" (the handoff's item 2 says "carrying"). The words check failed on `carry`,
  which the word list marks as one not to use (use: Intake). That's the stop point "`words` fails
  on a phrase the model itself uses". I reworded to "with the client's signed login token" before
  I saw it was a stop point, and then asked HQ in the question file whether the reword stands.
  HQ answered that the reword stands, and the model and word list stay as they are. **For HQ to
  raise:** the model's own "Change Manager" section uses "carries", which the words check refuses.
- **Wall-clock time:** a full `make check` takes several minutes. My first foreground run was
  stopped by the tool timeout during the tests step, not by a failure. Later runs went in the
  background.
- No concern from the Standards section is uncovered: the change has no logging, exceptions,
  secrets, requests, or deploys.

## Rules followed

No rule's test is written here; the handoff adds only the area and its statement. What the
statement says follows the rules:

- **1 (no change without a decision):** the statement gives out one answer for one proposal version,
  approve or refuse. It doesn't claim to approve anything by itself.
- **2 (acts alone only where something covers it):** doesn't apply. Change Manager takes a person's
  answer; it doesn't act on directives or house rules.
- **5 (the flow runs one way):** the acceptance it gives out feeds Release. Nothing in the statement
  returns work to Decide.
- **6 (every stage accounted for):** doesn't apply. Change Manager isn't a stage, and the statement
  adds no stage.
- **7 (only the client approves the client's work):** the answer and the acceptance are the
  client's, each with the client's signed login token.
- **8 (house rules):** doesn't apply. The statement takes and gives no house rule.
- **9 (a breaking change never rolled out):** doesn't apply. Change Manager doesn't release or roll
  back.
- **10 (two acceptances):** the statement gives out "a client's acceptance of work they asked for",
  the client's half of rule 10. SDS's check is Verify's half, not Change Manager's.
- **11 (the record names who acted):** each answer has the client's signed login token, so the entry
  can name the person.
- **16 (SDS checks a step done by hand):** doesn't apply. No step is done by hand here.
- **18 (no instance holds the full hosting credential):** doesn't apply. The statement holds no
  credential.
- **21 (work never waits silently):** the model says unanswered work is reminded and expires. The
  statement doesn't cover it because that's the instance's timing, not Change Manager's output. No
  code here.
- **23 (a secret goes from the store to the thing that uses it):** doesn't apply. No secret or code.
  The login token is described, not handled.
- **24 (an exposed secret is dealt with at once):** doesn't apply.
- **27 (Release puts live the exact candidate):** doesn't apply.
- **28 (only adds to the record):** the statement says each answer is written through the instance's
  path for adding an answer. It never says Change Manager edits or removes anything, and it holds
  nothing but sessions.
- **30 (outside input is checked before use):** the client's answer comes from outside SDS. The
  statement takes it with the signed login token, which the model says the instance checks before
  it writes the entry.
- **31 (an approval is proven, and the record says what kind):** the answer is tied to the client's
  signed login token and to one proposal version.
- **34 (Make can't change what Verify checks):** doesn't apply.
- **35 (the Warden's stop outranks everything):** doesn't apply. No acting code.
- **36 (a rolled-back change is held):** doesn't apply.

### Build qualities

- **1 (one home):** the area is named once, in `AREAS`. Its directory comes from `Area.directory`.
- **2 (couldn't check isn't fine):** unchanged. The area check's three answers are untouched.
- **3 (one part, one job):** the area holds only its statement.
- **4 (stated contract):** the statement is the area's contract, and the areas check checks it.
- **5 (tests prove behavior, and run):** the new tests ran and fail under the mutations they guard.
- **6 (nothing dead):** no code beyond the statement.
- **7 (a document says what the code does):** I corrected the README's claim that Change Manager has
  its own repository.
- **8 (checked by a machine):** the areas check covers the new area's statement and directory.

## Standards followed

- **Code Brain 4 (BLOCK, no silent swallow):** no `try`/`except` added.
- **Code Brain 5 (BLOCK, no secrets in logs):** no logging added.
- **Code Brain 3 (BLOCK, structured JSON logs):** nothing here runs in production; I added no
  logging.
- **Code Brain 68 (WARN, one question per predicate):** no predicates added. The area check's logic
  is unchanged.
- **Infra Brain 211 (BLOCK, default branch `main`):** the PR targets `main`. I pushed only
  `hq/p2-s4-change-manager-area`.
- **Infra Brain 2, 591, 592, 593 (BLOCK, no secrets in tracked files or history):** no secret, `.env`
  file, or BWS token added.
- **Not applicable, as the handoff says:** Code Brain 8, 9, 11, and 238; Infra Brain 1, 3 to 6, 212,
  and 1032.
- **Files I didn't touch:** none of the files the Setup section reserves for other workers.
