# Question: p2-s4-work-names-its-member (worker W-439)

I haven't changed any code. Two of the handoff's premises don't hold at `a23300a`. Each question
has a recommended default, so "yes to both defaults" is enough of an answer.

## Question 1: the pre-authorized edits rest on a member those works don't name

The handoff pre-authorizes changing `tests/orchestrator/verify/test_rule_25.py` lines 23 and 52
from `given.named() == frozenset()` to "the member that test's work names". Neither test's work
names a member: it has no first entry.

- The `verifying` and `updating` fixtures (`tests/orchestrator/verify/conftest.py`) run the base
  `Flow` (`tests/orchestrator/conftest.py`), and that flow never adds a `Requested` or `Happened`.
- I printed the entry kinds at line 23's point. The work holds `Moved, StageLine, Moved, Proposed,
  StageLine, Moved, StageLine, Moved, Made, StageLine, Moved`, and no first entry.
- The only `member-1` in that work is inside the `Proposed` version. Choice 2 says that adds
  nothing.

A correct `named()` still gives `frozenset()` at both lines. The assertions pass unchanged.

To make them name a member, I'd have to give these works a first entry, which means changing a
fixture (`tests/orchestrator/verify/conftest.py`, or the base `Flow`) or the test bodies beyond the
two lines. That's outside what I own. A `Happened` first entry also changes the flow itself: for
that door, the conveyor writes the proposal version at Propose (`conveyor.py:445`,
`_fact_to_propose`), while `Verifying.to_verify` adds its own `Proposed` there.

**Recommended default:** leave lines 23 and 52 unchanged. Both still pass, and both stay true.
I'll prove the member reaches `named()` in new test files under `tests/orchestrator/`, including
through the conveyor, with each door's first entry added by a fixture in my own new file.
Alternative: authorize a change to `tests/orchestrator/verify/conftest.py` that adds a first entry,
and name which door.

## Question 2: choice 3's one home doesn't exist in `src/sds/orchestrator/`

No code in `src/sds/orchestrator/` finds a work's `Requested` or `Happened`. `place.py` has no such
helper. The two finders that exist are in `sds.propose`, and neither fits:

- `happened_of` (`src/sds/propose/from_a_fact.py:42`) reads only `entries[0]`, and only a
  `Happened`. The conveyor imports it from there.
- `request_of` (`src/sds/propose/stage.py:59`) takes the first `Requested` anywhere, and raises
  when there's none. `propose/stage.py` imports `stage_contract`, so using it from
  `stage_contract.py` makes an import cycle.
- Neither gives choice 2's "exactly one first entry, of this work, with a member that isn't
  empty".

**Recommended default:** `stage_contract.py` holds one small private read: the one `Requested` or
`Happened` of `Given.work` among `Given.entries`, or none when there are zero or more than one, or
when its member is empty. `named()` uses it and reads only `.member`. I won't touch `sds.propose`,
and I'll report its two finders as a concern under build quality 1, so a later piece can make them
use one home. Alternative: authorize moving the read into `place.py` as a public helper, and say
whether `sds.propose`'s finders move to it in this piece.
