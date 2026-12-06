# Question: two docstrings outside the owned files become untrue

Worker W-475, handoff `p2-s4-release-gives-stuck`. The build is done and committed on
`hq/p2-s4-release-gives-stuck` (local only, not pushed). `make check` gives `all checks: passed`
with 8,977 tests collected, and all three named mutations are caught. The report isn't written yet.

## The stop point

The handoff's stop points include "a file outside the ones listed here must change". After this
change, two docstrings in files the handoff doesn't list say something the code no longer does
(build quality 7):

1. `src/sds/release/__init__.py`, lines 12-13: "Every other answer raises an error by name too,
   since what Release gives out after the merge isn't built." GitHub's own refusal now gives the
   work out as stuck, and doesn't raise.
2. `tests/orchestrator/stuck/conftest.py`, lines 3-4: "The merge module's call and its reply are
   added here by hand, since Release doesn't write the stuck entry yet." Release now writes it.

## What I propose

Edit only these two docstrings, with no change to code or assertions:

1. `release/__init__.py`: "GitHub's own refusal gives the work out as stuck (D-127), naming the
   call whose reply holds it. Every other answer raises an error by name, since what Release gives
   out after the merge isn't built."
2. `tests/orchestrator/stuck/conftest.py`: "The merge module's call and its reply are added here by
   hand, so these tests don't need Release's stage; Release on the conveyor is in
   `tests/release/stuck/`."

## The question

May I edit these two docstrings as proposed? If not, I'll leave them and list them under concerns
in the report.
