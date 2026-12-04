Outcome: done

# Report: the reporting module writes the proposal version (D-118 and D-120, piece 2b)

Worker W-425. Branch `hq/p2-s4-module-writes-version`, PR [AlobarQuest/sds#64](https://github.com/AlobarQuest/sds/pull/64)
(open, not merged). Built from `4496a24`, with `origin/main` `c08c4c5` (W-424's piece 3a) merged before the last push.

## What I built

1. **Item 1: the declarations** (`src/sds/propose/proposal_texts.py`). `ProposalText` holds a pair's two names
   (`fact` for the kind of fact and `change` for the kind of change), the three texts, and `may_touch`, a
   function from the fact's values to `(ItemKind, item)` entries. Each text is checked when declared: it must
   be non-blank text, and `string.Template(text).is_valid()` must be true. `filled(values)` fills the three texts
   with `Template.substitute` only. A place with no value raises `KeyError`. `ProposalTexts` takes a sequence,
   not a dict, so a pair declared twice is refused on construction. `for_pair(fact, change)` gives that pair's
   text or `None`. `KindOfFact` and Intake don't change.
2. **The builder** (`src/sds/propose/from_a_fact.py`). `version_from_a_fact(happened, about_the_member, facts,
   texts)` gives a `ProposalVersion` or `NotBuilt`, an enum of reasons in fixed words. It finds the one `Reported`
   whose type, member (`MemberName(client, member)` from `Happened`), and name (`Happened.fact`) match. It takes
   that report's kind of fact from the declared kinds, then the text for `(kind of fact, Happened.kind)`, then
   fills it. The version has `kind=Happened.kind`, the `Happened`'s client and member, no breaks asked for, and no
   follow-ups. The file also holds `happened_of(entries)`, the one test that says a fact started the work (its
   first entry is a `Happened`); the conveyor and the stage both use it. It also holds `member_of(happened)`.
3. **The conveyor** (`src/sds/orchestrator/conveyor.py`). `Orchestrator` takes `members: MemberRecord | None`,
   `facts: Declared[KindOfFact] | None`, and `texts: ProposalTexts | None`, each defaulting to `None`, so the
   three test constructions don't change. The new `_write_or_run` runs before Propose's stage. When the work is
   at Propose, its round holds no `Proposed`, and its first entry is a `Happened`, `_propose_from_a_fact` does
   the following:
   - If anything isn't joined, the step is `REFUSED` and names what's missing. Nothing is stored.
   - It reads the member's record with `entries` only. If the read raises, the step is `REFUSED` and names the
     error's type only. Nothing is stored.
   - It calls the builder. A `NotBuilt` stops the work: `the proposal version from the fact isn't written:
     <reason>`.
   - Otherwise, it keeps `Proposed` through `_keep` (rule 23's stop), with `by` the `Happened`'s actor and
     `number=1`.

   No model call is made and no size check runs. The step that follows runs the stage, which gives done.
4. **The stage** (`src/sds/propose/stage.py`). On work a fact started, with no `Proposed` in the round,
   `ProposeStage.run` raises the new `NotWrittenByTheConveyorError`. Its message reads "the conveyor writes the
   proposal version of work a fact started, before Propose's stage runs; never a model". For work with neither
   a request nor a fact, `OtherWorkNotSettledError` stays.
5. **Docs.** I updated the docstrings for `src/sds/propose/__init__.py` (takes in, gives out, holds), the
   conveyor module, `Orchestrator`, and the stage.

### Which of the template cases is refused, and which isn't reachable

- **Refused when declared:** a place that names more than a value: `${library.__class__}`, `${library[0]}`,
  `$0`, `${}`, a lone `$`, and an unclosed `${library`. `ProposalText` raises "has a place that isn't a name".
- **Not reachable:** what `str.format` would read, such as `{library.__class__}`, `{0.__class__.__mro__}`,
  `{library[0]}`, `{}`, and `{library!r:>10}`. `str.format` never runs on declared text, so these stay literal
  text after filling. `tests/propose/test_proposal_texts.py` proves both cases.

## Tests and checks run

| What | Result |
|---|---|
| `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_425 make check` at `4496a24` (control) | `all checks: passed`; 5,270 tests collected, 5,270 passed |
| The same, on `07401c9` (the piece) | `all checks: passed`; 5,349 collected, 5,349 passed |
| The same, on `e95f3a7` (with the extra test and `origin/main` `c08c4c5` merged) | `all checks: passed`; 5,387 collected, 5,387 passed. CI also passed ([run 47363873297](https://github.com/AlobarQuest/sds/actions/runs/47363873297)) |
| The same, on `e5affdf` (the plain-value fix, and rules 11, 25, and 35 under their own names) | `all checks: passed`; lint, format, and types passed (381 Python files); areas passed (382 files); words passed (390); secrets passed (461 files, 858 versions, and 97 commits); secret files passed; recorded failures: 0 failed; `tests: passed (5395 tests collected, 5395 passed)` |
| CI on PR #64, `e5affdf` ([run 47367629169](https://github.com/AlobarQuest/sds/actions/runs/47367629169)) | `make check` passed: `all checks: passed`, 5,395 collected, 5,395 passed. The tests check took 5 min 2 s (15:42:17 to 15:47:18 UTC) |
| `code-standards risk --repo .` | `normal` (so no vendor review) |
| `/code-review` (medium) on `origin/main...HEAD` | Three findings; see the self-review |

This piece adds 94 tests (79 in `07401c9`, 7 in `3e29bed`, and 8 in `e5affdf`). The other 31 in the 5,395 came from
`c08c4c5`. The
recorded-failures list is still empty.

The tests that prove each point in the handoff's "Prove it":

- **One step writes the version:** `tests/orchestrator/propose/fact/test_the_version.py`. One step adds one
  `Proposed`, by the `Happened`'s module, number 1. It holds `Happened.kind`, the filled restatement, what would
  change, what the client will see, and the may-touch list from the values. No `Called` is stored, and the
  made-up model is asked nothing. The next step gives `proposal version 1 is in the record`.
- **A changed rule doesn't change the kind:** `test_the_kind_is_the_happened_s_even_when_the_declared_rule_now_gives_another`.
  The made-up kind of fact's rule raises if it's ever run, so `test_rule_22.py` also proves the rule never runs
  at Propose.
- **Each stop:** `test_rule_30.py::test_rule_30_each_disagreement_stops_the_work_by_name` covers each of the ten
  `NotBuilt` reasons. Each asserts the exact reason, one `Stopped`, and no `Proposed`.
  `test_rule_30_no_reason_repeats_a_value_or_filled_text` runs the four value-bearing cases with a plain
  distinctive value and with a GitHub-token-shaped value built at run time. (Until `e5affdf`, a wrong comparison
  ran the secret-shaped value in both cases; the final review caught it.) It asserts the exact reason, so a
  reason swapped for holding a shape would fail it. `test_rule_30_a_list_of_any_wrong_shape_stops_the_work_by_name`
  covers seven malformed may-touch results.
- **A filled secret's shape:** `test_rule_23.py`. `_keep` stops the work, the reason names only the shape's
  kind, and no `Proposed` is stored.
- **Nothing joined, and a reader that raises:** `test_rule_21.py`. Each missing part is named. The conveyor's
  own defaults are refused. A `ConnectionError` is named by its type and not its text. Nothing is stored, and a
  later step with everything joined writes the version.
- **A retry adds nothing:** `test_rule_21.py`. A step run again after the `Proposed` is stored adds nothing.
  The version written again from the same record is a repeat. A whole run, restarted from each point, ends the
  same.
- **Rules 11, 25, and 35:** `test_rule_11.py` (the version is by the reporting module, and a stop is by the
  instance), `test_rule_25.py` (only the work's member is read, and the version names only the work's member and
  kind), and `test_rule_35.py` (a stop that isn't clear holds the step, with nothing read or stored).
- **Read only:** `test_rule_28.py`. The member reader's `add` raises if it's called, and the work's record is
  only added to.
- **A request's path is unchanged:** every existing Propose, conveyor, and decide test passes, and none was
  edited.
- **The stage:** `tests/propose/stage/test_work_a_fact_started.py`. With a version stored, the stage gives done.
  With none, it raises `NotWrittenByTheConveyorError`, and `OtherWorkNotSettledError` stays for work with
  neither first entry.

## Files changed

- `src/sds/propose/proposal_texts.py` (new): `ProposalText`, `ProposalTexts`, and `MayTouch`.
- `src/sds/propose/from_a_fact.py` (new): `NotBuilt`, `happened_of`, `member_of`, and `version_from_a_fact`.
- `src/sds/orchestrator/conveyor.py`: three optional fields, `_write_or_run`, `_propose_from_a_fact`,
  `_fact_to_propose`, and the docstrings.
- `src/sds/propose/stage.py`: `NotWrittenByTheConveyorError` and the docstrings.
- `src/sds/propose/__init__.py`: the area's docstring.
- `tests/orchestrator/propose/fact/` (new): `conftest.py`, `test_the_version.py`, and `test_rule_11.py`, `_21`,
  `_22`, `_23`, `_25`, `_28`, `_30`, and `_35`.
- `tests/propose/test_proposal_texts.py` (new) and `tests/propose/stage/test_work_a_fact_started.py` (new).
- `docs/superpowers/reports/p2-s4-module-writes-version-report.md`: this report.

I didn't touch `tests/orchestrator/conftest.py` or `tests/orchestrator/test_rule_25.py`. The new fixture
subclasses `Flow` and joins Propose's stage through `dataclasses.replace` on the orchestrator.

## Self-review

The code review returned three findings:

1. **"A may-touch function that returns a non-iterable crashes the step"** (marked important). I disproved
   this with a test. `WhatItMayTouch` raises `ValueError` for every malformed shape: `None`, a list, an empty
   tuple, a text, a tuple of texts, an entry whose item isn't text, and a dict. The new
   `test_rule_30_a_list_of_any_wrong_shape_stops_the_work_by_name` (`3e29bed`) proves each one stops the work
   by name. `ProposalVersion` is given only filled `str` values and a built `WhatItMayTouch`, so it raises only
   `ValueError`.
2. **"A missing report stops the work, though it might be transient"** (a nit). I left it as it is. The handoff
   lists "no `Reported` for the fact" as a stop. Intake stores the `Reported` before the `Happened`
   (`something_happened._add_and_start`), so a `Happened` without its report is a record that disagrees with
   itself.
3. **"`number=1` in a later round"** (a nit). I left it as it is. A later round starts at Make
   (`next_move._next_round`), so this work never comes back to Propose. A later Propose round is left out on
   purpose, and the draft path also writes `number=1`.

My own choices, which the model leaves open:

- I added one stop the handoff doesn't list: `NOT_ITS_VALUES`, for a report whose value names aren't its kind
  of fact's. That's the record disagreeing with the declarations, so it's in the same group. Without it, a
  declared kind would only confirm that the name exists.
- The reader may give back entries about other members. The builder matches on type, member, and name, so a
  report about another member doesn't count (`test_rule_30_a_report_about_another_member_is_not_the_fact_s`).
- The reader's answer is passed through `tuple(...)` inside the `try`, so a reader that returns something it
  can't iterate is refused by type, like one that raises.
- The `MAY_TOUCH_RAISED` stop names no error type, so the reason stays in fixed words.
- `ProposalTexts` names the pair in its "declared twice" refusal. Code declares the names, and they aren't
  values.
- Order of work: I wrote `proposal_texts.py` and `from_a_fact.py` before their tests. I wrote the conveyor's and
  the stage's rule tests first, and confirmed they failed (the conveyor's: 40 errors and 2 failures; the
  stage's: a collection error on the missing name) before I changed `conveyor.py` and `stage.py`.

New code names, for the glossary's list: `ProposalText`, `ProposalTexts`, `MayTouch`, `NotBuilt`,
`version_from_a_fact`, `happened_of`, `member_of`, and `NotWrittenByTheConveyorError`. In the conveyor:
`_write_or_run`, `_propose_from_a_fact`, and `_fact_to_propose`. The words check passed. No word that isn't
in the glossary was needed in prose.

## Concerns

- **Value names that aren't identifiers.** `KindOfFact` allows any non-blank value name, including one with a
  space. `string.Template` can't name such a value in a place, so declared text can't use it. If the text names
  it anyway, the work stops with `A_PLACE_WITH_NO_VALUE`, failing closed. A future kind of fact with such a name
  needs identifier-shaped names, or a different place syntax.
- **`NotWrittenByTheConveyorError` goes through `StageRaisedError`.** A direct call is the only way to reach
  it. Through the conveyor, the version is always written first, so it can't happen.
- **Code Brain 4 asks a deliberate swallow to log the error.** This repository's pattern is a "Not swallowed:"
  comment and a reason by name, with no logging (sds has no logger at this layer). I followed the repository's
  pattern, as the handoff says. Each catch here becomes a named refusal or stop, never a pass.
- **`NOT_ITS_VALUES` is a stop the handoff doesn't list.** If a release changes a kind of fact's value names,
  work in flight stops at Propose, even where the text could still be filled.
- **Two places read "a fact started this work".** Here, `from_a_fact.happened_of` reads the first entry.
  Decide (#63) reads the Intake door fact and whether a module wrote the version. Each is correct for its stage,
  but under build quality 1 one shared reader might serve both. I didn't touch `src/sds/decide/`.
- **Area imports.** `conveyor.py` imports `sds.intake.kinds_of_fact`, so orchestrator and intake each import the
  other at the area level. There's no module cycle, and the areas check passed.
- **Throwaway files.** I wrote `make check` output to `/tmp/w425-*.txt`, directly in `/tmp`, not in a new
  directory as the handoff asks.
- **The `Stopped` reason for a missing report is permanent.** If HQ wants a missing report to be retried and
  not stopped, it's a one-line change from `_stop` to a `REFUSED` step for `NO_REPORT`.

## Rules followed

- **5 (The flow runs one way):** The step adds an entry at Propose and moves nothing. The stage's done line
  moves the work forward as for a request. Nothing returns to an earlier stage.
- **6 (Every stage is accounted for):** Propose still ends with its own done line (`proposal version 1 is in
  the record`), proven in `test_the_next_step_gives_proposes_done_line`.
- **21 (Work never waits silently; a retry is safe):** A part that isn't joined, or a reader that raises, gives
  a `REFUSED` step (an alert) with nothing stored, so the time limit raises it and a later step tries again. A
  stored `Proposed` ends the step, and the stage gives done. `test_rule_21.py` proves each of these.
- **25 (A module acts only on what its piece of work names):** The reporting module's declarations act only on
  this work: the member and fact the `Happened` names, and the pair of that fact's kind and the `Happened`'s
  kind of change. The reader is asked only for that member, and only `entries` is called. Nothing is deleted
  (`test_rule_25.py`).
- **30 (Everything from outside is checked before it's used):** The report found in the member's record is
  checked against the `Happened` and the declarations. So are the filled text and the may-touch list. Each
  disagreement stops the work by name, and `test_rule_30.py` covers all of them.
- **11 (The record names who acted):** `Proposed.by` is the `Happened`'s actor, the module that reported the
  fact, and a stop is by the instance (`test_rule_11.py`).
- **28 (SDS only ever adds to the record):** The work's record is only added to, and the member's record only
  read (`test_rule_28.py`). A retry is a repeat, never a change.
- **29 (A release never loses an instance's record):** No stored field and no migration. `Proposed`'s body
  already holds `kind`.
- **13 (A model never holds a secret):** No model is called on this path.
- **22 (Nothing a model returns decides):** No model writes the version. The kind comes from `Happened`, never
  from re-running a rule. The kind of fact's rule raises if it's run, and the tests prove that it isn't.
- **23 (A secret never appears in a log or the record):** `Proposed` goes through `_keep`, so a filled secret's
  shape stops the work, and the reason names only the shape's kind (`test_rule_23.py`). No reason repeats a
  value, filled text, a kind's name, or an error's text.
- **3 and 17 (Releases):** These don't apply. No release or deploy is involved.
- **35 (The Warden's stop outranks everything):** The new step comes after `read_stop` in `step`, so a held
  stop holds this step too, with nothing read or stored (`test_rule_35.py`).

## Standards followed

- **Code Brain 4 (never silently swallow an exception):** Each `except` becomes a named `REFUSED` step, a
  `NotBuilt` reason, or a declaration refusal. Each carries a "Not swallowed:" comment that gives the reason,
  following the repository's pattern. There's no logging; see the concerns.
- **Code Brain 5 (never log secrets):** No reason, refusal, or error message repeats a fact's value, filled
  text, or an error's text. Tests prove this with a distinctive value and a secret-shaped value built at run
  time.
- **Code Brain 3 and 7 (structured logs, and exceptions logged with context):** These don't apply. This piece
  adds no logging.
- **Roads `linting-formatting`, `ci-gate`, and `testing-strategy`:** `make check` passes locally and in CI,
  with Ruff lint and format, pyright, areas, words, secrets, and every test. No suppression comments were
  added. Tests prove behavior through the conveyor and the stage, not through internals.
