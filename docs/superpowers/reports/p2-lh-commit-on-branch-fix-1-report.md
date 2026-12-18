Outcome: done

# LH fix round 1: the end-to-end test passes with the commit-on-branch check

This PR replaces #286. It merges `origin/hq/p2-lh-commit-on-branch` (W-646's LH, head `faff136`)
into `origin/main` with a merge commit, with no conflicts, and adds the fix below. W-646's report,
`docs/superpowers/reports/p2-lh-commit-on-branch-report.md`, covers what LH builds.

**Fix round 1:** the cause was the end-to-end fakes, not LH's code. The landlord now reads the
app's repository and `git_branch` from Coolify (`GET /api/v1/applications/{uuid}`) before a deploy.
The fake Coolify didn't answer that read, so the router answered 404. The landlord gave Release 503
couldn't check on every try (`"reason": "Coolify answered 404, not 200"`, in CI run 50389260703 and
locally), and the work never reached Watch and report. The fix is in the fakes:
- The fake Coolify answers an application's read with the repository and branch it deploys from
  (`Coolify.sources`, by uuid).
- The fake GitHub's compare resolves a branch name to its head, as GitHub's does. Before, it found
  only commit SHAs, so `compare/main...<sha>` would have been a 404.
- The end-to-end setup says the app deploys from the member's repository on its default branch.

The landlord's check is unchanged, and a failed read is still couldn't check (build quality 2).

## Checks
- `tests/end_to_end`: 2 passed. Before the fix, the update test failed at the 40 s wait, as in CI.
- `make check` (local, throwaway trust-auth PostgreSQL): `all checks: passed`, with 20460 tests
  collected and 20460 passed. That includes `tests/checks/test_make_check.py`.
- W-646's targeted tests (`tests/landlord`, `tests/identity_and_secrets`, `tests/release`,
  `tests/modules/secret_store`) passed inside that run.

## Concerns
- The end-to-end tests still only cover a commit that is on the branch. The refusal for a commit off
  the branch is tested in `tests/landlord/on_branch/`, not end to end. W-646's concerns still stand.

## My calls
- **The app's branch lives on the fake Coolify** (`sources`), not on the fake app, because it is
  Coolify's setting, which the landlord reads from Coolify.
- **No new end-to-end test:** the existing update test now proves the check passes for the merged
  head (`coolify.deployed`, `router.unanswered == []`). The landlord's own tests already cover the
  refusal.

## Rules followed
- **5:** the flow is unchanged and runs one way.
- **6:** every stage is still recorded. The end-to-end test asserts all seven stage lines.
- **9:** a commit off the branch still never deploys. The check isn't weakened.
- **10:** acceptance is unchanged.
- **11:** the record still names who acted. The end-to-end test checks the client's answer.
- **18:** the branch still comes from the landlord's hosting read, never from the instance.
- **21:** a failed read stays couldn't check, which Release retries and then alerts on, as the
  failing run showed.
- **23:** no secret was added. The fakes' tokens are made when the test runs.
- **25:** no module behaviour changed.
- **27:** the end-to-end test asserts that the deployed commit is the merged one.
- **28:** the record is only added to.
- **30:** the Coolify and GitHub replies are still checked before use. The fakes now give what the
  real services give.
- **35:** the Warden's stop is unchanged.
- **36:** the hold on a rolled-back change is unchanged.
- **Build qualities:**
  - BQ2: no failed read passes.
  - BQ5: the end-to-end tests run and pass.
  - BQ7: the fakes' docstrings say what they now answer.

## Standards followed
- **Code Brain 3, 4, 5:** no log or exception handling was added. Nothing secret is logged.
- **Infra Brain 2, 591–593, and BWS:** no secret, env file, or token was added.
- **Memory:** the full suite ran once locally, in the background.
