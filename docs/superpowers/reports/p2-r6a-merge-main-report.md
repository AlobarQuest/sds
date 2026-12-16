Outcome: done

# R6a merged with main (W-605): replaces #240

This PR replaces #240. It merges `origin/hq/p2-r6a-end-to-end-test` (head `47b5db3`) into `origin/main` (`a5e88f3`) with a merge commit, not a rebase or a squash, so W-600's commits stay as they are.

## #240's summary (W-600)

`tests/end_to_end/test_end_to_end_update.py` starts the instance, the landlord (with the reaper) and Change Manager. Each serves HTTP on localhost, and one router stands in for their HTTPS sender. One npm Update (left-pad 1.3.0 to 1.3.1) runs through all seven stages: approval at Change Manager through the fake login, Make through the landlord's launch asks, Release by pull request and a Coolify deploy, and Watch reading the merged commit. The test asserts every done line, the approval's login and fingerprint, the merged commit, the deploy, the app's reads in order, and that no fake got a request it didn't know. On the failure path, the landlord refuses an app that isn't on its list (403): the work is stuck at Release with the refusal in the record, and nothing is deployed. The new stateful GitHub, Coolify and app fakes are in `tests/fakes/`, and the shared fakes moved there too. W-600 also fixed two things: a launch's run that raised is now logged by its type, and the areas check now lets `tests/end_to_end/` and `tests/fakes/` sit outside the areas. #240 reported these gaps:
- Nothing serves the instance's paths (B2, W-602's). HQ should schedule this before R6's run.
- Parts that `not_yet` doesn't store stop production work (B7).
#240's full report is `docs/superpowers/reports/p2-r6a-end-to-end-test-report.md`, carried here by the merge.

## The merge

The only conflict was the module docstring of `src/sds/checks/area_check.py`. I kept both paragraphs: main's paragraph (images and deploy kits) and #240's paragraph (end-to-end tests and fakes). Every other change merged on its own, including both sides' code in `_in_an_area` and both sides' tests in `tests/checks/test_area_check.py`. No other file changed: the PR touches the same 22 files as #240's diff.

## Checks

- `make check` against a throwaway trust-auth PostgreSQL 18: `all checks: passed`. 18,409 tests collected, 18,408 passed; the one left is the listed rule-33 test, as on `main`.
- `tests/end_to_end/test_end_to_end_update.py`: 2 tests collected, 2 passed.
- `code-standards risk`: high-risk, for the same reason as #240 (`tests/modules/bitwarden/test_placed_token.py`, an import move from #240).

## Concerns

- I didn't run `/code-review` or `vendor-review` again: #240 already had both, and this PR adds only the merged docstring.
- My first run used this host's own PostgreSQL, which wants a password, so about 1,180 record tests failed there. A run during heavy load also had pyright exit 247 and answer couldn't check. The clean run above, on a private server, passed everything.

## My calls

- I didn't rerun the reviews: the merge adds only docstring text, and #240's reviews cover the rest.
- I ran the tests on a throwaway PostgreSQL cluster on port 55605, as W-600 did, and removed it after the run.

## Rules followed

- 1, 2, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15, 16, 18, 19, 20, 21, 23, 24, 25, 26, 27, 28, 30, 31, 32, 33, 34, 35, 36, 37: as in #240's report. The merge changes no behaviour, so each rule is met as #240 met it. The end-to-end test, which covers rules 4, 5, 6 and 21 (the work runs one way through every stage) and rule 31 (the approval's login and fingerprint), passes on the merged tree.
- Build quality 7 (a document says what the code does): the merged docstring describes both exemptions, which `_in_an_area` now has.

## Standards followed

- Code Brain 3, 4, 5: no new code; #240's logging is unchanged.
- Infra Brain 2, 591–593: no secret, env file or token; the test database needed no password.
- Infra Brain 3, 9: no image changed.
- Infra Brain 211: the PR targets `main`.
- Roads `linting-formatting`, `ci-gate`, `testing-strategy`: `make check` passes in full.
- Secrets doc: nothing touched.
