Outcome: done

# R5: Verify reads the member's own checks on the candidate's commit

## What I built
I finished W-585's draft (`0073eec`, merged into this branch) and kept its design.
- `modules/github/member_checks_call.py`: reads the default branch's name, then the checks its protection requires (never the candidate's). Then it reads each check's latest run at the exact commit. The answer is passed, failed (naming which checks failed), or couldn't check (a check pending or with no run, a read that failed or broke its contract, or no required check). Also its ask, reply, and strict `read_reply`.
- `modules/github/scripts_call.py`: says whether `package.json`'s `scripts` differ between the base and the commit, read through `manifest_text`.
- `verify/member_checks.py` and `verify/checks_untouched.py` (rule 34): the latter fails `.github/` changes and changed scripts, each with a fixed reason.
- `verify/stage.py`: both reads run on every candidate with a commit. The module's own couldn't check is asked again under rule 21's tries, and then the stage raises, so the work waits at Verify. The done line ends `; the commit checked: <sha>`.
- `reader.py`: `default_branch()` split out of `default_branch_head()`, because the call needs the name alone. The station sends the two new calls to their handlers.
- My additions: `tests/orchestrator/verify/test_the_members_checks.py`, which covers Verify passing, failing, waiting, and passing on a later try, plus the rule 34 cases at stage level. Also a pyright fix and ruff formatting in the draft's tests.

## Checks
- Collected: 17579 tests at `98c7b6e`.
- `ruff check`, `ruff format --check`, `pyright`, areas, words, secrets, secret files, pins, exception text: passed.
- `tests/verify`, `tests/orchestrator/verify`, `tests/modules/github`: 2603 passed.
- Full suite locally: 16397 passed, 15 failed, 1160 errors. Every failure and error is in a test that needs the database. The local Postgres refuses the fixtures' roles (`fe_sendauth: no password supplied`), as earlier reports found, so CI has to prove those tests.
- CI `make check` on PR #229 (at `0bc3353`, run 49668534789): pass, database tests included.
- `code-standards risk`: normal. `/code-review` (medium): two nits, listed under concerns.

## Concerns
- Tests before code: the draft committed tests and code together in one WIP commit, so for its part that order can't be shown in the history. My stage tests came after that code.
- A required check that ends `skipped` or `neutral` counts as failed, because the handoff says only `success` passes. GitHub's branch protection accepts both. A required job skipped by a path filter would fail every round.
- Rule 34 covers only `.github/` and the root `package.json` scripts, as the handoff scopes it. A candidate that edits a script those call, or a test or lint config, still changes what CI runs.
- Status checks posted through the commit statuses API, not check runs, have no check run, so they are couldn't check, never passed.
- The handoff names `p2-r5-verify-member-ci-report.md`, but my prompt names `-2-report.md`. I used the prompt's path.

## Calls
- The call reads the default branch itself, with the station's repository as the member's. Passing the branch in would let a caller choose it.
- A branch with no protection (GitHub's 404) is couldn't check, the same as an empty list of required checks.
- Failed outranks pending: a failed check fails the round even while another is still running (D-110).
- The scripts read is asked only when `package.json` changed and nothing under `.github/` did. A workflow change already fails, so the read isn't needed then.
- Scripts are compared as JSON values, and a manifest with no `scripts` counts as none.

## Rules followed
- 5: the reads only check. A failed result fails the round forward. Nothing goes back to Decide.
- 6: Verify always gives a line or raises. Couldn't check is never skipped.
- 21: the module's own couldn't check is asked again up to `TRIES`, then the stage raises and the work is raised past its limit. A retry repeats the same ask.
- 25: both calls only read, and carry no `may_act_on` or `may_delete`.
- 30: `read_reply` is strict. A reply of another shape, about another commit, or not by the module is couldn't check.
- 9 and 10: Verify now checks that the member's own required checks still pass, and a failed check fails.
- 16: a reply not given by the module itself is couldn't check.
- 27: the checks are read on the candidate's exact commit, and the done line names that commit.
- 34: the required checks come from the default branch, never the candidate. Changes to `.github/` and to scripts fail.
- 11: calls and replies carry the module actor.
- 28: the stage only returns lines and calls, which the conveyor adds to the record.
- 23: no reply's reason, path, or script reaches a line. The couldn't-check reply carries no GitHub text.
- 35: not touched, because the conveyor's stop still governs.

## Build qualities
- 2: every new check answers passed, failed, or couldn't check, and no required check is couldn't check.
- 1, 3, 4, 5, 6, 7: one file per call or check. Each call has a stated contract with a strict reader, the behaviour tests run, nothing is left dead, and the docstrings match the code.
- 8: not applicable.

## Standards followed
- Code Brain 5: no token, header, or body is logged or echoed. Replies carry fixed reasons.
- Code Brain 4: each caught `CouldntCheck` becomes a couldn't-check answer, with a comment saying why.
- Code Brain 3: no new logging.
- Infra Brain 1, 5, 6, 3, 211, 212: not applicable, because there is no build, deploy, migration, image, branch, or domain change.
- Infra Brain 2 and 591–593: no secrets, and the secrets check passed.
- Roads (linting, CI gate, testing): ruff and pyright are clean. `make check` is left to CI for the database tests.
