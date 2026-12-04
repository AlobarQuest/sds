Outcome: done

# Report: one home for the arrival checks the instance's paths share (p2-s4-arrival-checks-one-home)

Worker W-415, branch `hq/p2-s4-arrival-checks-one-home`, from `a296237`. `origin/main` was still
`a296237` when I merged it before the final push, so the merge changed nothing. PR: AlobarQuest/sds#54
(not merged).

## What I built

A refactor of three checks every arrival makes, so each check's loop and refusal text has one home in
`src/sds/intake/keeping.py`:

- **`over_a_cap(*(what, value, cap))`** returns the first `CANT_BE_KEPT` refusal, "its {what} is over
  {cap} bytes", or None. It skips a value that isn't a `str`, as both copies did. It uses the existing
  `bytes_over`.
- **`wrong_or_blank(*(name, right))`** returns the first "{name} is wrong or blank", or the empty
  text. Each path keeps its own list of fields.
- **`a_character_it_cant_keep(*(what, value))`** returns the first `CANT_BE_KEPT` refusal, "its {what}
  holds a character the record can't keep", or None. It uses the existing `fits_a_text_column`.
- **`REQUEST_TEXT_BYTES`** moved from `add_a_request.py` to `keeping.py` with its comment, value
  unchanged (65,536). Every importer reads it from `keeping`; no re-export is left. Decide no longer
  imports the request path.

Callers:

- `src/sds/intake/add_a_request.py`: `_over_a_cap` and `_not_whole` are now one call each; the
  character loop is one call to `a_character_it_cant_keep`. The order stays: cap, fields, token,
  entry screen, then characters.
- `src/sds/decide/add_an_answer.py`: the same, and `_texts_refusal` calls `a_character_it_cant_keep`
  before the token check, as before. Its character refusal now says "can't keep" (item 4); before, it
  said "the record can't", cut short. No test asserted the earlier text.
- `src/sds/intake/something_happened.py` (HQ's scope amendment): `_not_whole` calls `wrong_or_blank`
  with the same five fields in the same order. Nothing else in the file changed.
- `src/sds/orchestrator/cancel_my_work.py`: unchanged (item 6). With the helpers, the diff was 13 lines
  added against 10 removed, so the result was longer. An `IntakeAnswer` can't be read as true or false,
  so the cap and character results can't be chained with `or` to shorten it. HQ confirmed this call.

Small choices: the helper names above; each path keeps its private `_over_a_cap` and `_not_whole` as a
one-call wrapper, because the wrapper's docstring says why the caps or fields are what they are.

## Tests and checks

| What | Result |
|---|---|
| New helper tests first, before the helpers existed | collection error (helpers missing), as expected |
| `tests/intake/test_keeping.py` after the helpers | 10 passed |
| `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_415 make check` on `cd911db` (after merging `origin/main`, a no-op) | `all checks: passed`; lint, format, types, areas, `words: passed (342 files)`, `secrets: passed (401 files, and 712 versions of files and 61 commits)`, `secret files: passed`; `tests: passed (4997 tests collected, 4996 passed …)`; recorded failures: rule 2's listed test only |
| Collected tests | 4,987 at `a296237`; 4,997 after. The 10 added are the helper tests. None removed. |
| `code-standards risk --repo .` | `normal`, so no vendor review was needed |
| `/code-review` (medium) on `origin/main...HEAD` | no correctness findings; one nit, that `cancel_my_work.py` still holds its own copy of the character text. That is the item 6 decision HQ confirmed, so I left it. |
| CI on PR #54 | passed; the tests check took 9m11s (see the following section) |

The proof grep, `git grep -n "is over {cap} bytes\|is wrong or blank\|holds a character" -- src`:

```
src/sds/intake/keeping.py:83:            return refused(Refusal.CANT_BE_KEPT, f"its {what} is over {cap} bytes")
src/sds/intake/keeping.py:89:    return next((f"{name} is wrong or blank" for name, right in fields if not right), "")
src/sds/intake/keeping.py:97:                Refusal.CANT_BE_KEPT, f"its {what} holds a character the record can't keep"
src/sds/intake/keeping.py:120:            return refused(Refusal.CANT_BE_KEPT, f"its {column} holds a character a column can't")
src/sds/orchestrator/cancel_my_work.py:93:        return refused(Refusal.NOT_A_REQUEST, "its name is wrong or blank")
src/sds/orchestrator/cancel_my_work.py:95:        return refused(Refusal.NOT_A_REQUEST, "its time is wrong or blank")
src/sds/orchestrator/cancel_my_work.py:99:        return refused(Refusal.CANT_BE_KEPT, "its name holds a character the record can't keep")
```

Each shared text appears once, in `keeping.py`. The other lines are the two exceptions HQ confirmed:
`keeping.py:120` is `refusal_of`'s different, existing text, and `cancel_my_work.py` keeps its three
literal texts under item 6.

### CI

Run 47277528318 on `cd911db` passed: `make check` ends `all checks: passed`, with
`tests: passed (4997 tests collected, 4996 passed …)` and rule 2's listed test as the only recorded
failure. The tests check took 9m11s (from `types` at 05:57:03 UTC to `tests` at 06:06:14 UTC), under
the 15-minute revisit line. #52's report gave 14m23s; this change adds only 10 fast tests, so I read
the gap as runner variance, not a change in the suite.

## Files changed

- `src/sds/intake/keeping.py`: the three helpers and `REQUEST_TEXT_BYTES`.
- `src/sds/intake/add_a_request.py`: uses the helpers; the cap moved out.
- `src/sds/decide/add_an_answer.py`: uses the helpers; imports the cap from `keeping`.
- `src/sds/intake/something_happened.py`: `_not_whole` uses `wrong_or_blank` (scope amendment).
- `tests/intake/test_keeping.py`: new, 10 tests.
- `tests/intake/test_rule_30.py`, `tests/decide/test_rule_30.py`: import `REQUEST_TEXT_BYTES` from
  `keeping`.
- `docs/superpowers/reports/p2-s4-arrival-checks-one-home-question-answered.md` and this report.

## Self-review

- **Order of checks.** Each path calls the helpers where its loops were, so the first refusal a caller
  gets is the same. The field tuples were already built eagerly before the change, so passing them to
  `wrong_or_blank` evaluates nothing new.
- **Non-`str` skip.** `over_a_cap` skips a non-`str` value, so a `None` reason or a wrongly typed name
  still falls through to the field check, as before. A test proves it.
- **No value repeated.** Each helper's text names the field only; a test checks that a refused value
  doesn't appear in the reason.
- **Existing tests unchanged** apart from the two import lines.

## Concerns

- **Departure (scope amendment):** `src/sds/intake/something_happened.py` wasn't in Setup's list. HQ
  added it on 2026-12-04 (~05:47 UTC) for build quality 1, after my question.
- **Departure (item 6):** `cancel_my_work.py` is unchanged, so three literal texts remain there. If its
  checks ever grow to more than one field, the helpers would pay for themselves there.
- No disagreement found between a rule, a standard, and this repository's `CLAUDE.md`.

## Rules followed

- **Rule 1, 2, 7, 8, 31 (Decide):** not touched. The answer path still adds an `Answered` only after
  the same checks in the same order; nothing here approves or decides.
- **Rule 4 (one front door):** not touched; no new way in.
- **Rule 5 (flow runs one way):** not touched.
- **Rule 6 (every stage accounted for):** not touched.
- **Rule 11 (the record names who acted):** not touched; `who_asked` is unchanged.
- **Rule 12 (an instance holds only its client's secrets):** not touched.
- **Rule 21 (no silent waits; safe retry):** not touched; the helpers are pure.
- **Rule 23 (a secret never appears):** kept. No helper's text repeats a value; the token checks are
  unchanged and still run where they did. The existing rule 23 tests pass.
- **Rule 24 (an exposed secret is dealt with at once):** not touched.
- **Rule 28 (SDS only adds):** not touched.
- **Rule 30 (everything from outside is checked first):** kept. The same checks run, in the same
  order, with the same refusals; only where their code lives changed. The existing rule 30 tests pass
  unchanged.
- **Rule 35 (the Warden's stop):** not touched.

No rule test was written: the handoff says the existing ones cover these paths.

## Build qualities

1. **One home:** the cap, the three loops, and their texts live once, in `keeping.py`, now used by
   three paths. The exceptions are listed in the proof grep's note.
2. **Three answers:** unchanged; each helper gives a refusal or none, and the path decides.
3. **One part, one job:** each helper is a few lines and does one check.
4. **Stated contract:** each helper's docstring says what it takes and returns; its tests check it.
5. **Tests prove behavior:** 10 direct tests, plus every existing path test passing unchanged.
6. **Nothing dead:** the old loops and the cap in `add_a_request.py` are gone; no re-export.
7. **Documents say what the code does:** the moved comment is unchanged; docstrings match.
8. **Checked by a machine:** `make check` passes, including `words` and `secrets`.

## Standards followed

- **Code Brain 4 (BLOCK), no silent swallow:** no `except` added; every existing one is unchanged.
- **Code Brain 5 (BLOCK), never log secrets:** no logging added; no refusal text repeats a value.
- **Code Brain 3 (BLOCK), structured JSON logs:** not applicable; no logging added.
- **`linting-formatting`, `ci-gate`, `testing-strategy`:** Ruff lint and format, types, and the full
  test suite pass in `make check`. No suppression comments were added.
