# Question: choice 2's shape needs a non-import change in `caller.py`

Worker W-501, handoff `p2-s4-strict-json-object-home`, branch `hq/p2-s4-strict-json-object-home`.
Commits `f7e4f7f` and `103b0c3` are local and not pushed. The fix that option (a) describes is in
the working tree but isn't committed.

## What I found

HQ's option 1 is applied, and the three GitHub tests pass. `origin/main` hasn't moved since `6bfc798`.
The full `make check` (with `SDS_TEST_DATABASE` set to `sds_test_hq_w_501`) then gave
`types: failed` with one Pyright error, and no others:

```
src/sds/change_manager/caller.py:297:28 - error: Argument of type "object" cannot be assigned to
parameter "name" of type "str" in function "__getitem__"
```

Change Manager's old reader returned `dict[str, Any]`. Choice 2 fixes the shared reader's shape
as `dict[str, object] | None`. Pyright doesn't narrow `given[REFUSAL]` through
`type(given[REFUSAL]) is str`, so `Refusal[given[REFUSAL]]` no longer type-checks. Choice 3 says
`caller.py` changes its import line only. The two choices can't both be built as written.

The seven failing tests are all in `tests/checks/test_make_check.py`. They run the checks over
the whole tree, and each fails only because `types` is `failed`. All the other checks passed:
lint, format, areas, words, secrets, secret files, pins, exception text, and
`recorded failures: 0 failed`. The run collected 10,256 tests and 10,249 passed.

## Options

1. **(a) Keep choice 2's shape, and let `caller.py` bind the refusal to a local (I recommend
   this).** The exact change, in `_not_stored`:

   ```diff
   -        if (
   -            given is not None
   -            and given.keys() == {TAKEN, REFUSAL}
   -            and given[TAKEN] == Taken.REFUSED.value
   -            and type(given[REFUSAL]) is str
   -            and given[REFUSAL] in Refusal.__members__
   -        ):
   -            return refused(Refusal[given[REFUSAL]])
   +        if given is not None and given.keys() == {TAKEN, REFUSAL}:
   +            refusal = given[REFUSAL]
   +            if (
   +                given[TAKEN] == Taken.REFUSED.value
   +                and type(refusal) is str
   +                and refusal in Refusal.__members__
   +            ):
   +                return refused(Refusal[refusal])
   ```

   It tests the same conditions in the same order, and every path that doesn't return falls
   through to the same next line, so no answer changes. With it, Pyright reports 0 errors and
   `tests/change_manager` passes (777 tests).
2. **(b) The shared reader returns `dict[str, Any]`,** as Change Manager's file did. `caller.py`
   stays import-only, but that departs from choice 2 and loosens the type at every site.
3. **(c) Add a `cast` in `caller.py`.** That's also a change beyond the import, and it hides the
   check rather than proving it, so I list it only to rule it out.

Which do you want?
