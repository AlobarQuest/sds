# Question: choice 5 breaks three existing test assertions

Worker W-501, handoff `p2-s4-strict-json-object-home`, branch `hq/p2-s4-strict-json-object-home`.
Work so far is in local commit `f7e4f7f` (not pushed).

## What I found

Everything in choices 1 through 4 is built and green, along with the new tests. Choice 5 merges
GitHub's two reasons ("isn't JSON of the shape it's written in" and "isn't a JSON object") into
one. No test pins either sentence. However, three tests assert that the "not JSON" and "a list"
bodies give *different* reasons, so they fail once there's one sentence:

- `tests/modules/github/test_files_changed_call.py:165`:
  `assert len({reason(name) for name in kinds}) == len(kinds)` (9 == 10).
- `tests/modules/github/test_locked_version_call.py:191`: the same assertion (9 == 10).
- `tests/modules/github/test_same_change_call.py:175`:
  `assert len(reasons) == len(kinds) + 1` (5 == 6).

Each test is `test_each_kind_of_refusal_says_why_in_its_own_words`, and each `kinds` list holds
both `"not JSON"` and `"a list"`. Your stop points say to stop if an existing test assertion must
change, so I've stopped.

## Options

1. **Change the three tests to match choice 5 (I recommend this).** In each test, take `"a list"`
   out of `kinds` and add `assert reason("a list") == reason("not JSON")`, so the merge is pinned
   rather than only tolerated. Nothing else in those files changes. The three files would be
   added to my list of owned files.
2. **Keep two reasons.** The shared reader would need to say *why* there's no object (for
   example, a typed reason), which changes choice 2's one shape, `dict | None`. Every other site
   would ignore it.
3. **Drop choice 5.** `json_object` keeps its two sentences by checking the top value's type
   itself, which needs a second, unguarded parse or a looser shared reader. Both work against
   build quality 1.

Which do you want?
