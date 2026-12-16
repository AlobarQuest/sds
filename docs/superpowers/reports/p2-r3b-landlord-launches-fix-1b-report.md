Outcome: done

# R3b fix round 1, finished (continues W-595)

W-598 continues W-595, who stopped on the usage limit before writing a report. I fast-forwarded to W-595's `b323cdb` and checked what was left of the fix-1 handoff against `51ac52d`. This PR replaces #234. The full account is in the "Fix round 1" section of `p2-r3b-landlord-launches-report.md`.

**Built**
- W-595 fixed the blocking finding. `place_secret.py` resolves the container process's uid and gid with `id -u` and `id -g`, run in the container by exec with no shell. Both tar entries carry them. `put_archive(..., keep_owners=True)` drops `copyUIDGID`. A user that can't be resolved answers 503, and nothing is placed. The tests were committed before the code.
- I added one change, from my review: 2³²−1, chown's "no change" id, is refused. I also rewrote the cut-output test case so that it fails only on the cut. Tests came first (`ba66304`), then the code (`bb2e688`).
- The report's "Fix round 1" section is written, and the PR body adds HQ's round-0 follow-ups as written.

**Checks**
- `tests/landlord`: 328 passed. Ruff check and format pass.
- `make check`, locally: lint, format, types, areas, words, secrets, secret files, pins, image pins, and exception text all pass. `tests` fails only on the 1178 PostgreSQL tests, which error because `SDS_TEST_DATABASE` isn't set (there's no local database), and on `test_the_clean_tree_is_passed`, which fails for the same reason. The 3 failures in `main`'s recorded-failures list (rules 33, 13, 37) are expected. CI on #237: `make check` **passed** (12m31s), and both image builds passed.
- `code-standards risk`: high-risk (secrets: `place_secret.py` and its test).
- `/code-review` (medium) on the round's diff found 4 issues:
  - The uid 2³²−1 nit is fixed.
  - The cut-branch test nit is fixed.
  - The `isdigit` nit doesn't apply, because the output is bytes, which are ASCII-only.
  - "An image without `id` gives 503" is kept, because HQ asked for 503 (see concerns).
- `vendor-review` ran on the whole PR diff, with seats Claude and Codex; agy is off by configuration. Nothing was dropped. Claude found nothing. Codex made 5 findings, all labelled `cited` and not reproduced, because none touches this round's change and all are on R3b's original code. I left them for HQ:
  1. `launch_network.py:34`: a refused or timed-out probe counts as "rule in place". This is HQ's follow-up (2).
  2. `launch_read.py:165`: the second archive pass isn't checked against the first, so a background process left running could change files between the two.
  3. `launch_start.py:75`: a launch whose container stopped early, but isn't expired or ended, is rebuilt fresh. Its journal steps are erased and its network is reopened, even one that was closed.
  4. `launch_steps.py:143`: if Docker drops the exec connection, the step ends as 503 and the next step is free to start, while the command may still be running.
  5. `reaper.py:25`: any container with the `sds.landlord` label key whose expiry is past, missing, or malformed, and that isn't a launch, is removed without checking its name. An app image with that label inherited from its base would be removed.

**Concerns**
- Codex findings 2 to 5 look real to me on a reading of the code. Each needs an unusual state: a container that dies early, a dropped Docker connection, a stray label, or a process left in the background. They are worth a later round or R6. I didn't widen this round to cover them.
- An image with no `id` program (distroless, scratch) can never take a placed secret. Docker's `copyUIDGID` could resolve a numeric user without `id`, but HQ asked for 503 on anything unresolved.
- That `put_archive` without `copyUIDGID` keeps the tar's owners is Docker's documented behaviour. It is unproven on the real daemon until R6.

**My calls**
- I kept the review findings on R3b's original code out of this round. The fix handoff scoped this round to HQ's one blocking finding.
- The bound is 2³²−2, not 2³²−1, because chown reads −1 as "no change".

## Rules followed
- 5: does not apply; no work moves between stages.
- 6: does not apply; this is the landlord, outside the flow, with no stage record.
- 11: the place-secret log line still names the asking client.
- 12: a placement is still keyed to one client's app; rotation is unchanged.
- 18: only a container of the asking client's app is touched; the id lookup runs in that container alone.
- 21: placing is repeatable. The same owner and the same file are written again, and a failure places nothing.
- 23: the value is only in the archive's file. `id` takes no secret, and no log or answer holds the value.
- 25: the round acts only on the named app's one running container. Nothing is deleted.
- 28: the record is not touched.
- 30: `id`'s reply from the container is checked (exit, cut, digits, range) before it is used.
- 34: the landlord runs only `id -u`, `id -g`, and the asked command, with no shell.
- 35: unchanged; `RESERVED_NAMES` still can't be placed.
- 37: does not apply; there is no model here.

## Standards followed
- Code Brain 5: no value, token, or `id` output is logged. The failure reason is a fixed text.
- Code Brain 4: nothing is swallowed. An unresolved user raises `VendorFailed`, which answers 503.
- Code Brain 3: logs are unchanged JSON lines on stdout.
- Infra Brain 2, and 591 to 593: no secret is committed, and the tests use made-up values.
- Infra Brain 3: no image is added; nothing uses `:latest`.
- Infra Brain 9: no Python base image is added.
- Infra Brain 211: the PR targets `main`.
- Roads (lint, ci-gate, testing): `make check` gates, the tests are behavioural, and each rule's test was committed before its code.
