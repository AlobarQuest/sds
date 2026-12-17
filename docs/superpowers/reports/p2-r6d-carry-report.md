Outcome: done

# R6d, carried to main

This replaces #246. W-610's R6d work is carried onto `main` unchanged.

## What I merged

I merged `origin/hq/p2-r6d-instance-paths-migrate` (head `daba347`, W-610's PR #246) into
`origin/main` (`86032bf`) with a merge commit, not a rebase or squash. The branch holds W-610's
commits and main's. R6d's content is W-610's, as reviewed by HQ: the instance serves its paths with
`revision`, it reads Change Manager's credential at its start, and the new `sds-migrate-record`
command migrates the record. See `docs/superpowers/reports/p2-r6d-instance-paths-migrate-report.md`.

## How I resolved the conflict

Only `docs/operations/dev-coolify-run.md` conflicted, in one place: S11's migrate command. Main
had changed the old inline Python to use the machine name `local-dev-ops-vm` (#247). W-610 had
replaced that Python with `sds-migrate-record` and kept the old machine name `ubuntu`. I kept
W-610's command and used main's machine name. W-610's new S11 line that puts the settings file on
the server merged cleanly, but it also said `orb -m ubuntu`. I changed it to `local-dev-ops-vm` too,
so the runbook names one machine.

Both sides' facts are kept, and the rest merged on its own:
- From main: the dev domain `dev.alobar.net`, gap 8, and the note to run S3 again after a proxy restart.
- From W-610: the updates to gaps 2, 3 and 4, and the steps in S11 and S12.

No other file conflicted, and I changed nothing else.

## Checks

- `make check` on the merged tree ended with `all checks: passed`. **18,839 tests collected, 18,839
  passed.** Lint, format, types, words, areas, secrets, pins, image pins and exception text all
  passed, with 0 recorded failures.
- The tests that need `SDS_TEST_DATABASE` ran against `sds_test_hq_w_611`. That database was on a
  throwaway PostgreSQL 18 with trust auth, on port 55611, stopped afterwards, as W-610 did.
- CI on PR #250 is green: `make check` passed, and so did the image builds for sds-instance, sds-landlord and sds-change-manager.

## Concerns

- My first run used the shared local PostgreSQL. 1,208 tests failed there with `no password
  supplied`, because the test roles are made without passwords. This is an environment problem, not
  a code problem. The throwaway server above fixed it.

## Calls

- Changed W-610's `orb -m ubuntu` lines in S11 to `local-dev-ops-vm`. Main had renamed the machine
  in #247, and keeping both names would have left two facts for one thing (build quality 1).
- Named the test database `sds_test_hq_w_611`. The conftest requires the `sds_test` prefix, which
  rules out the `orchestrator_test_hq_…` form; earlier workers used this same pattern.

## Rules followed

This change adds no code: it merges code HQ already reviewed and edits one runbook. These rules
were followed in W-610's code, as its report shows: 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15,
17, 18, 19, 20, 21, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 35, 36. Notes on the ones this
merge touches:
- 21: the runbook keeps S11's rerun note ("a second run changes nothing").
- 23: S11 still pipes the owner's password from `bws` on standard input, never on a command line.
- 28: the runbook keeps S11's reason (the instance's role may only read and add).
- 15: the runbook names one machine, so S11's steps can be run as written.
- Build quality 7: the runbook says what the merged code does (`sds-migrate-record`, gaps 2 and 4 closed).

## Standards followed

- Code Brain 3, 4, 5: no code changed. W-610's code met them, per its report.
- Infra Brain 2, 591, 592, 593: no secret, `.env` file or BWS token was added. The secrets scan passed.
- Infra Brain 3, 9: no image changed in this merge. Image pins passed.
- Infra Brain 211: the PR targets `main`.
- Roads `linting-formatting`, `ci-gate`, `testing-strategy`: `make check` passed in full.
- Secrets page and road `secrets-handling`: the runbook still moves secrets from the store to the
  thing that uses them.
