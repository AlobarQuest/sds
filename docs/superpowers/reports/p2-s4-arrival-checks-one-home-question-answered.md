# Question: a third copy of the "wrong or blank" loop sits in a file outside Setup

Worker W-415, handoff `p2-s4-arrival-checks-one-home`. Branch `hq/p2-s4-arrival-checks-one-home`, at
local commit `204fd67`. I haven't pushed it, opened the PR, or run the reviews yet, because your
answer can change the diff.

## Where the work stands

Items 1 to 5 and 7 are done and committed:

- `src/sds/intake/keeping.py` holds `over_a_cap`, `wrong_or_blank`, `a_character_it_cant_keep`, and
  `REQUEST_TEXT_BYTES`. Its comment and value are unchanged.
- `add_a_request.py` and `add_an_answer.py` use the helpers, and each check runs in the same order
  as before. The answer path says "can't keep". No test asserted the earlier text.
- `tests/intake/test_keeping.py` has 10 direct helper tests. Both `test_rule_30.py` files import
  the cap from `keeping`.
- `SDS_TEST_DATABASE=postgresql://localhost/sds_test_hq_w_415 make check` ends with `all checks: passed`.
  It collected 4,997 tests: the 4,987 at `a296237` plus the 10 new ones. Only rule 2's listed test
  fails, as recorded.

## Why I stopped

The proof grep doesn't show each text once in `keeping.py`. Here is its output after my change:

```
src/sds/intake/keeping.py:83:            return refused(Refusal.CANT_BE_KEPT, f"its {what} is over {cap} bytes")
src/sds/intake/keeping.py:89:    return next((f"{name} is wrong or blank" for name, right in fields if not right), "")
src/sds/intake/keeping.py:97:                Refusal.CANT_BE_KEPT, f"its {what} holds a character the record can't keep"
src/sds/intake/keeping.py:120:            return refused(Refusal.CANT_BE_KEPT, f"its {column} holds a character a column can't")
src/sds/intake/something_happened.py:92:    return next((f"{name} is wrong or blank" for name, right in fields if not right), "")
src/sds/orchestrator/cancel_my_work.py:93:        return refused(Refusal.NOT_A_REQUEST, "its name is wrong or blank")
src/sds/orchestrator/cancel_my_work.py:95:        return refused(Refusal.NOT_A_REQUEST, "its time is wrong or blank")
src/sds/orchestrator/cancel_my_work.py:99:        return refused(Refusal.CANT_BE_KEPT, "its name holds a character the record can't keep")
```

The following sections explain the three causes.

### `something_happened.py` (the question)

`src/sds/intake/something_happened.py:82-92` (`_not_whole`) is a third copy of item 2's loop. The
file isn't in Setup's list, so changing it is the "a file outside Setup is needed" stop point. The
change would be the same as in the two paths: its five fields stay, and the loop's last line becomes
`return wrong_or_blank(...)`. No refusal, order, or text changes.

**Question:** May I change `something_happened.py`'s `_not_whole` to call `wrong_or_blank`? If not, I
leave it, and the report names it as a follow-up.

### `cancel_my_work.py` (decided under item 6, for you to confirm)

Item 6 allows the helpers only if the result is shorter. I tried it: the diff was 13 lines added
against 10 removed, so it's longer. The four checks are separate `if`s today. With the helpers,
they become a `wrong_or_blank` walrus plus two chained `IntakeAnswer | None` results. An answer
can't be read as true or false, so `or` can't chain them. I reverted the file. Its three literal
texts stay, and they appear in the grep.

### `keeping.py:120` (existing, not changed)

`refusal_of`'s "holds a character a column can't" is a different text that was there before. The
grep's "holds a character" pattern matches it. I left it as it is.
