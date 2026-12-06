Outcome: done

# Report: Change Manager's acceptance, five follow-ups from sds #101 (step 5)

Worker W-467. Branch `hq/p2-s5-acceptance-tidy`, from `origin/main` at `5d5d9b2` (main hadn't moved at the
final merge). PR: AlobarQuest/sds#105, not merged.

## What I built

Each of the handoff's five choices, as written:

1. **Follow-up 1.** `pages._acceptance`'s docstring says "when the person may accept it".
2. **Follow-up 2.** `acceptance_form.REASON` is deleted with no alias. `acceptance_form` imports `REASON`
   from `answer_form`, its one home, to build `FIELDS`. `wire.REASON` is untouched.
3. **Follow-up 3.** `answer_form.fields_of(body, fields) -> dict[str, str] | None` holds the strict
   parse once: `parse_qsl` with the same arguments, `max_num_fields=len(fields)`, the duplicate-name
   check, and the closed field set. It has the one `except ValueError` with its `# Not swallowed:` reason.
   `posted_answer` and `posted_acceptance` call it and keep their own checks after it. Both modules'
   docstrings say so.
4. **Follow-up 4.** `page_text.CANT_ACCEPT_NOT_SHOWN` is a frozenset of the seven names the handoff
   lists. The module docstring's `CANT_ACCEPT_TEXT` bullet names it and gives the reason: work SDS's check
   accepts, or work not at Release's gate, has no section. `_acceptance` doesn't read the set; the test
   holds it alone.
5. **Follow-up 7.** `reading._may_agrees(fields, may, where)` raises `NotItsForm` when `fields[may]` isn't
   `fields[REFUSAL] is None`. A new `_place` calls it with `MAY_ACCEPT` and "work W's place"; `_version`
   calls it with `MAY_ANSWER` and "work W's version N". The message names the keys and never a value.
   The module docstring says so.

## Tests and checks

Tests were written first and seen failing: the `may_*` tests failed (4 of 4 for the disagreeing cases),
and the new `fields_of` and `CANT_ACCEPT_NOT_SHOWN` tests failed at import.

| Test file | Before | After |
|---|---|---|
| `tests/change_manager/test_answer_form.py` (new) | 0 | 13 |
| `tests/change_manager/test_pages.py` | 45 | 46 |
| `tests/change_manager/test_reading.py` | 5 | 11 |
| `tests/change_manager/acceptance/test_the_page.py` (import line) | 17 | 17 |
| `tests/change_manager/acceptance/test_rule_23.py` (import line) | 6 | 6 |
| `tests/change_manager/acceptance/test_the_route.py` (import line) | 59 | 59 |
| Whole suite | 8,645 | 8,665 |

The three files whose import line changed keep their counts and every assertion: the whole suite rose by
exactly the 20 new tests (13 + 1 + 6).

- `make check`, locally, with `SDS_TEST_DATABASE` on my own database `sds_test_hq_w_467`: `all checks:
  passed`. Lint, format, and types passed (636 files); tests 8,665 collected, 8,665 passed; `recorded
  failures: 0 failed`; `areas`, `words`, `secrets`, and `secret files` passed.
- CI on PR #105, run 47665147537, on the code commit `9ae8a30`: `make check` passed in 10 min 40 s,
  ending `all checks: passed`. Tests 8,665 collected, 8,665 passed; `recorded failures: 0 failed`;
  lint, format, types, `areas`, `words`, `secrets`, and `secret files` passed. The tests check took
  about 9 min 52 s (its line at 15:19:50 UTC, the `types` line before it at 15:09:58 UTC). The later
  commit adds only this report; its own run is on the PR.
- Mutations, each run against `tests/change_manager` and then restored with `git checkout`:
  - Dropping the duplicate-name check in `fields_of`: 4 failed (two `test_answer_form.py` cases, one
    `acceptance/test_the_form.py` case, one `test_answer_route.py` case).
  - Dropping `"NOT_THIS_ROUND"` from `CANT_ACCEPT_NOT_SHOWN`: 1 failed, the new disjoint-and-whole test.
  - Dropping both `_may_agrees` calls: 4 failed, the four disagreeing cases in `test_reading.py`.
- `code-standards risk --repo .`: `normal`, so no vendor review was run.
- `/code-review` (medium, `main...HEAD`): no blocking finding; two nits, covered in the self-review.

## Files changed

- `src/sds/change_manager/answer_form.py`: `fields_of`; `posted_answer` calls it; docstring.
- `src/sds/change_manager/acceptance_form.py`: `REASON` and the parse deleted; imports both from
  `answer_form`; docstring.
- `src/sds/change_manager/page_text.py`: `CANT_ACCEPT_NOT_SHOWN`; docstring bullet.
- `src/sds/change_manager/reading.py`: `_place`, `_may_agrees`; `_version` calls it; docstring.
- `src/sds/change_manager/pages.py`: the docstring (choice 1), and one name: `acceptance_form.REASON`
  becomes `REASON`, already imported there from `answer_form`. See the concerns.
- `tests/change_manager/test_answer_form.py` (new), `test_pages.py`, `test_reading.py`: the new tests.
- `tests/change_manager/acceptance/test_the_page.py`, `test_rule_23.py`, `test_the_route.py`: the import
  line only, `REASON` now from `answer_form`.

## Self-review

- Both readers' behavior is unchanged: every existing form and route test passes, and the code review
  checked `max_num_fields` stays 3 for the answer form and 2 for the acceptance form.
- `_may_agrees` compares with `is not` on two `bool`s; `_fields` has already checked `may_*` is a `bool`.
  An empty-string refusal with `may_*` false is read as agreeing, since only `None` is no refusal; that
  matches `record_reply.py`.
- Code review nit 1 (an outside importer of `acceptance_form.REASON` breaks): no module in the repository
  imports it now. Code review nit 2 (`CANT_ACCEPT_NOT_SHOWN` isn't read by the page, so they could
  drift): the existing `acceptance/test_the_page.py::test_every_other_refusal_shows_no_section`
  renders every `CantAccept` name outside the text map and asserts no section, so a name added to the set
  is proven to show nothing. The handoff says not to make `_acceptance` read the set unless the test
  can't hold it alone, and it can.

## Small choices I made

- The shared reader's name is `fields_of`; the set's name is `CANT_ACCEPT_NOT_SHOWN`; the check's helper
  is `_may_agrees`, with a small `_place` beside `_version`.
- The `# Not swallowed:` comment now reads "isn't one of the forms", since one reader serves both.
- The `fields_of` tests use a made-up field set, `{"one", "two"}`, so they test the reader and not either
  form.
- The `may_*` tests call `works_of` directly on the conftest's `read_body`, as `acceptance/test_the_page.py`
  already does, and include the agreeing cases in both directions.

## Concerns

- **`pages.py` changed in one line beyond choice 1.** Choice 1 says no other change in `pages.py` unless
  choice 4 needs one. Choice 2 deletes `acceptance_form.REASON` with no alias, and `pages.py` read that
  name for the acceptance form's reason box. I tested leaving the line as it was: it still runs, and the
  area's 784 tests pass, because `acceptance_form` now imports `REASON` and so still has the attribute.
  But that reads the deleted name through `acceptance_form`'s import, which is the alias choice 2 rules
  out. I changed the one reference to `REASON`, the name `pages.py` already imports from `answer_form`;
  the rendered page is the same. Where choices 1 and 2 pulled apart, I followed choice 2. If HQ prefers
  the other way, it's a one-line revert.
- No standard in the handoff is missing for what this touches.
- No disagreement between the repository's `CLAUDE.md` or code and a rule in the handoff.

## Rules followed

- **1, 2, 7, 8, 31 (Decide):** not changed. The forms still carry only the person's own answer under their
  login; nothing here approves or sets a directive.
- **5:** not affected; the acceptance still gates Release through the instance.
- **6:** not affected; no stage's record changes.
- **9, 10, 16, 27, 34, 36:** not affected. The acceptance form reads the same answers, so the client's
  acceptance at Release (rule 10) is unchanged.
- **11, 28:** not affected; nothing here writes to the record.
- **12, 14, 15, 18, 19, 26, 33:** not affected; no instance, secret, setting, or pin changes.
- **21:** not affected; the read is still one call that's safe to retry.
- **23:** the reason stays out of every message: `PostedAcceptance` and `Posted` keep `repr=False` on it,
  and `fields_of` raises nothing and logs nothing. `NotItsForm`'s new text names keys, never values.
- **24:** not affected.
- **25:** not affected; no module call changes.
- **30:** strengthened. The read now checks that each place's `may_accept` and each version's
  `may_answer` agree with the refusal, and a reply where they don't is couldn't check. The forms' strict
  reading is unchanged.
- **35:** not affected.

## Build qualities

1. Every fact has one home: `REASON` lives in `answer_form` only, and the strict parse lives in
   `fields_of` only.
2. A reply whose `may_*` and refusal disagree is now couldn't check (`NotItsForm`), never read as fine.
3. `fields_of`, `_place`, and `_may_agrees` each do one job and are a few lines long.
4. The read's contract with `record_reply.py` (`may_*` is `refusal is None`) is now checked by the reader.
5. The new tests prove behavior, run in `make check`, and each guarded line has a mutation they catch.
6. Nothing dead stays: the second parse and `acceptance_form.REASON` are deleted.
7. The docstrings of `pages._acceptance`, both form modules, `page_text`, and `reading` say what the
   code does.
8. Not affected; this piece adds no standard.

## Standards followed

- **Code Brain 4 (BLOCK):** the one `except ValueError` in `fields_of` carries its inline
  `# Not swallowed:` reason; it turns a body that isn't a form into `None`, which each route answers with
  its 400. The `except ValueError` in `reading._version` is unchanged and re-raises.
- **Code Brain 5 (BLOCK):** no log line, page, or error message holds the body or the reason.
- **Code Brain 3 (BLOCK):** no log line added.
- **Roads `auth` and `error-logging`:** nothing changed in sign-in; no logging added.
- **Roads `linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format and mypy pass;
  `make check` passes with every test collected and run; tests were written before the code.
