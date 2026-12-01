Outcome: done

# Report: the orchestrator's acceptance follows rule 10

Worker W-369. Handoff: `p2-s4-acceptance`. Branch: `hq/p2-s4-acceptance`. PR: https://github.com/AlobarQuest/sds/pull/13. HQ answered three
questions on the way; this report follows those answers.

## What I built

- **The facts' one home:** `src/sds/orchestrator/kind_of_work.py`. It holds two facts, each with its
  name, its stage, its allowed values (taken from the glossary), and the outcomes it may sit on:
  - `door`, on Intake's line, with any outcome that ends the stage: `someone asked` or
    `something happened`.
  - `approved by`, on Decide's line, only when Decide is done: `the client`, `a directive`, or
    `a house rule`.

  `KindFact.said()` builds a fact, and `KindFact.read()` reads one; it gives `None` when the fact is
  missing, said twice, or has an unknown value. `kind_fact_problems()` is the contract check.
- **The contract** (`stage_contract.py`): `_facts_problems` adds `kind_fact_problems`. A kind fact
  said at the wrong stage, with the wrong outcome, twice, or with an unknown value is a contract
  problem, so the step is refused where the fact is said.
- **Where the work stands** (`place.py`): `Place` gains `door` and `approved_by`, read from round 1's
  Intake and Decide lines. A fact that can't be read is `None`. `accepted` still counts only a
  person's `Accepted`.
- **The machine's acceptance** (`entries.py`): `AcceptedByCheck`, a direct subclass of `Entry` (a
  sibling of `Accepted`), by the instance only, with its stage always Release. `Accepted` is
  unchanged in what it accepts.
- **What happens next** (`next_move.py`): at Verify, done or nothing needed, `_is_covered` is a
  cascade over the two facts:
  - Missing or unreadable door: refused.
  - Decide needed nothing: refused (D-97).
  - Missing or unreadable approval: refused.
  - Someone asked, and the client approved: asked-for work. It waits for the client's `Accepted`.
  - Something happened, and a directive or a house rule approved: covered work. It gets
    `MoveTo(Release, accepted_by_check=True)`.
  - Someone asked, and a directive or a house rule approved: refused by name.
  - Something happened, and the client approved: refused by name.

  Each refusal is an `UnstatedCaseError`, which the conveyor turns into a refused step with an alert.
  The existing refusal of Make done with Verify nothing needed comes first and is unchanged.
- **The conveyor** (`conveyor.py`): for `accepted_by_check`, it adds the `AcceptedByCheck` entry by
  the instance, then the move to Release. A repeat of the step adds nothing, because `at` isn't part
  of what an entry is.
- **The record** (`bodies.py`, `samples.py`): `AcceptedByCheck` is registered in `KINDS` with no
  body, and `every_kind` holds one sample. No migration, and no change to `check_kind`, a trigger, or
  a grant: the `kind` column is free text, and the key `(work, stage, round, kind, name)` keeps the
  two kinds apart.

### Choices I made

- One module for the facts, with `KindFact` holding stage, values, and allowed outcomes together.
  Nothing restates a fact's name or value: `conftest.py`, the record's conveyor test, and the two
  `Place` helpers all build facts with `DOOR.said(...)`, `APPROVED_BY.said(...)`, or the enums.
- A missing or unreadable fact is a refusal through `UnstatedCaseError`, not a wait, so no loop waits
  without end (HQ agreed).
- Verify nothing needed is SDS's check for covered work when Make made nothing (HQ's answer 1,
  item 5). Make done with Verify nothing needed stays refused.
- Work whose Decide needed nothing is refused at Verify as an unstated case, with the message "the
  model doesn't say what accepts work that Decide needed nothing for" (HQ's third answer; D-97).
- The machine's acceptance is a sibling kind of entry, `AcceptedByCheck` (HQ's second and third
  answers). The name follows rule 10's words: SDS's own check is the acceptance.
- The person's wait reason reads "Release waits for the client's acceptance". The existing tests
  match on "acceptance", so they're unchanged.
- The default facts in `tests/orchestrator/conftest.py` apply only when a scripted Intake or Decide
  gives no facts, with an outcome its fact allows: done or nothing needed for the door, done only
  for the approval. `ScriptedStage.default_facts = False` switches them off, and
  `test_rule_10_the_default_facts_can_be_switched_off` proves that.

## Tests and checks run

- **`make check`**, run in full with `SDS_TEST_DATABASE` set to my test database, on commit `98e2bca`: `all checks: passed`. lint, format, types, areas, and words passed; `tests: passed (2412 tests collected, 2412 passed)`.
- **Collected tests:** 2,370 on `origin/main` (`c368479`), and 2,412 on this branch.
  The difference is 40 in `test_rule_10.py` and 2 in `tests/record/`, from the one added sample
  in `every_kind`.
- **`recorded failures:`** `recorded failures: 0 failed` on this branch. I didn't run a full
  `make check` on a clean `main`, because my first run had no database and overlapped my edits. The
  "before" line rests on `recorded_failures.toml`, which this change doesn't touch and which lists
  no failures on `main`.
- **Rule 10's test before the code.** I wrote `test_rule_10.py` before the code, so on `main` every
  case fails at import, because `kind_of_work` and `AcceptedByCheck` don't exist. For a stronger
  proof, I ran the final file in a scratch copy of the branch with `main`'s `next_move.py` and
  `conveyor.py` restored, with that copy first on the path. The results:
  - 19 cases failed for the right reason: covered work isn't accepted by the check (including
    `..._moves_on_the_check_whether_or_not_a_person_accepted`, which tests `next_move` directly);
    the missing, unreadable, Decide-needed-nothing, and unstated cases aren't refused; and the retry
    case.
  - 21 passed. Those cases hold behavior that `main` already has: asked-for work waits for the
    client, a failed or missing Verify never moves the work, a person's acceptance with Verify still
    open, `AcceptedByCheck`'s actors and stage, and the contract's fact checks.
- **Item 7: a record written before the change still reads (rule 29).** In scratch, `origin/main`'s
  code migrated a new database (`sds_test_hq_w_369_cross`) and wrote its `every_kind` (14 entries).
  This branch's code then read them back equal to what `main` wrote. `check_migrations` on that copy
  answers "couldn't check: there's no migration to apply to this copy", which is correct, because
  this change adds no migration. With a no-op test migration, as `test_rule_29.py` uses, it answers
  passed, with 14 entries examined. I dropped the database afterwards.
- **W-368's `test_rule_2.py`** (from `015dc89`) gives the same answer on `origin/main` and on this
  branch: it fails at `step.alert`, on a `WAITING` step at Decide, as listed in its recorded failure.
- **`tests/orchestrator/` and `tests/record/`:** all pass, in `make check` and on their own.
- **`code-standards risk`:** `normal`, so no vendor review.
- **`/code-review` (medium):** five findings, none changed the code. See the self-review.

## Files changed

- `src/sds/orchestrator/kind_of_work.py` (new)
- `src/sds/orchestrator/entries.py`
- `src/sds/orchestrator/place.py`
- `src/sds/orchestrator/next_move.py`
- `src/sds/orchestrator/stage_contract.py`
- `src/sds/orchestrator/conveyor.py`
- `src/sds/record/bodies.py`
- `src/sds/record/samples.py`
- `tests/orchestrator/test_rule_10.py` (new)
- `tests/orchestrator/conftest.py`: the default facts in `ScriptedStage` only (HQ's first answer).
- `tests/record/test_the_conveyor_on_the_record.py`: the two facts in `Works` only.
- `tests/orchestrator/test_next_move.py`: the `place()` helper's two facts only.
- `tests/orchestrator/test_rule_5.py`: the `place_at()` helper's two facts only. Its Verify cases
  now reach the move to Release, not the refusal branch.
- `tests/orchestrator/test_rule_6.py`: in `test_rule_6_work_that_needs_nothing_still_has_a_line_from_every_stage`,
  Decide returns done and the expected lines say so. It still finishes, with a line from all seven
  stages.
- `tests/orchestrator/test_rule_11.py`: the count of kinds, from 6 to 7.
- This report.

## Self-review

- **`/code-review` findings.** I considered all five and changed nothing in the code:
  - "Adding `AcceptedByCheck`, then failing before the move, conflicts on retry." Not so:
    `record.add` treats a repeat as nothing to add, because `at` has `compare=False`. I added
    `test_rule_10_a_retry_after_the_machines_acceptance_was_added_adds_nothing` to prove it.
  - "Work in flight without the facts is refused at Verify." That's item 4 and build quality 2, as
    intended. It's a concern for live records, which follows.
  - "Work Decide needed nothing for is refused." That's HQ's answer (D-97).
  - "A failed Intake line could hold a door." A failed Intake never reaches Verify, because
    `next_move` refuses it first. Not changed.
  - "`Place` doesn't read `AcceptedByCheck`." It needn't: the move is decided by the Verify line and
    the two facts, and the repeat is idempotent.
- Every path that moves covered work to Release adds the machine's acceptance first, through one
  `MoveTo` flag. No path moves it without one.
- `isinstance(entry, Accepted)` can't match the machine's kind, because the two are siblings.

## Concerns

- **Live records without the facts.** Work in flight in any record written before this change has no
  `door` or `approved by` fact, so it's refused at Verify once this is deployed. Nothing runs in
  production yet, as far as the handoff says. Any record with real work needs those facts first, and
  only through a new entry (rule 28).
- **Nothing in Intake or Decide says the facts yet.** Until those stages are built to say them, all
  real work is refused at Verify. The facts' one home is ready for them.
- **D-97** is open with the Warden: what accepts work that Decide needed nothing for.
- **The covered path on PostgreSQL.** `tests/record/test_the_conveyor_on_the_record.py` runs only
  asked-for work, as HQ limited it. The covered path runs end to end on the in-memory record, and
  only `AcceptedByCheck`'s round trip runs on PostgreSQL (through `every_kind`).
- **The test database's name.** The worker rules name `orchestrator_test_hq_w_369`, but
  `tests/record/conftest.py` refuses any name that doesn't start with `sds_test`. I used
  `sds_test_hq_w_369` on the local PostgreSQL 16.
- **Item 5's first case** (asked-for work that a directive or a house rule approved) is refused, as
  the handoff says, pending HQ's question to the Warden.

## Rules followed

- **1 (no change without a decision):** a covered work's acceptance needs Decide's line to be done
  and to say a directive or a house rule approved it. Without a readable approval, nothing moves.
- **2 (SDS acts alone only where something covers the act):** the machine's acceptance is given only
  when a directive or a house rule approved the work. It's never given for work the client approved.
- **7 (only the client approves the client's work):** asked-for work moves only on an `Accepted` by a
  person at the client. The machine's acceptance never opens it.
- **8 (house rules):** `a house rule` is one of the three values of `approved by`.
- **31 (the record says what kind of approval it is):** `approved by` records the kind at Decide.
  `AcceptedByCheck` is the instance's, can't be by anyone else, and is a separate kind, so it's never
  recorded or read as a person's.
- **5 (acceptance gates Release):** both paths cross into Release only on an acceptance:
  `AcceptedByCheck` is added before the `Moved` entry. Rule 5's tests keep their answers.
- **6 (every stage is accounted for):** unchanged. Rule 6's changed case still finishes with a line
  from all seven stages.
- **21 (work never waits silently; a retry is safe):** unreadable facts refuse with an alert, not a
  silent wait. Repeating the step that adds the machine's acceptance adds nothing.
- **30 (what arrives from outside is checked):** a stage's facts are checked by the contract before
  they're recorded, and read again, strictly, when the move is worked out.
- **9, 16, 27, 34, 36:** Verify's checks, the fingerprint match, and holds aren't changed. Rule 10's
  machine acceptance is given only on Verify's own line.
- **10 (two acceptances, or SDS's check for covered work):** what this change builds.
  `tests/orchestrator/test_rule_10.py` proves items 2 to 5, each case named for its behavior: 26
  test functions, 40 cases.
- **11 (the record names who acted):** `AcceptedByCheck` names the instance, and rule 11's count
  covers it as the seventh kind.
- **28 (SDS only adds to the record):** the change adds entries only.
- **18, 23, 24, 35:** not touched. No credential, secret, or stop path changes, and the Warden's stop
  is still asked before any act.

## Standards followed

- **Code Brain 4 (no silent swallow):** no `except` added.
- **Code Brain 5 (no secrets in logs) and 3 (structured logs):** no logging added.
- **Code Brain 6 (no bare `print()`):** none added.
- **Code Brain 68 (one question per predicate; refuse the unmatched case):** `_is_covered` is a
  cascade with one question per line, and its last line refuses the case that's left.
  `KindFact.problems` is the same.
- **Infra Brain 211:** the PR targets `main`.
- **Infra Brain 2, 591, 592, and 593:** no secret, `.env` file, or token in the change.
- **The build qualities:** each fact has one home (1). "Couldn't read" is never acceptance (2). The
  new module is one job, about 70 lines (3). The contract checks the facts (4). The tests run in
  `make check` (5). Nothing dead is left (6). The docstrings say what the code does (7).
