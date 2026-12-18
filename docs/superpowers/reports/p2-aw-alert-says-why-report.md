Outcome: done

# p2-aw-alert-says-why: an alert says why

## What changed
- **GitHub's status reaches Verify's alert.** `answers.with_status(reason, status)` writes the fixed words "…: GitHub answered 403". `_call_json.status_said` / `status_in` write a reply's `status` and read it strictly: it must be an HTTP status, and only couldn't check may hold one. The member's checks read (`MemberChecks.status`, set from the default branch, required checks and check-run reads) and the files read carry it through their replies. Verify's member-checks and files couldn't-check reasons say it, so `SaysWhyError.why` holds e.g. "the member's required checks pass on the candidate's commit: the GitHub module couldn't check the member's checks: GitHub answered 403". The runner's step alert already shows `why`.
- **Each stage's own error says why.** New `says_why.WorkSaysWhyError(work, said, detail="")`: the text is `work: said+detail`, and `why` is `said` alone (fixed words and numbers). Decide, Make, Release (stage, calls, backup, restart, rotation), Watch and report (calls, restart, health after, revert), Propose, `this_round.MakesLineError`, and `RotationStepError` errors are built on it. A model's kind of change (Decide), Decide's outside reasons, and an app's name (`StillDownError`) are `detail`, so they stay in the text only. Make/Release/Watch couldn't-check errors say their case, which each call site states is the read's fixed reason or the tries-used constant. Error texts are unchanged except Decide's coverage and undeclared-kind errors, and `StillDownError`, whose outside part moved to the end.
- **Every alert or refused line written from an error names its reasons**, through one helper, `says_why.named(error)`: the runner's pass, reporter, read and step alerts and logs, the alarm's couldn't check, and the conveyor's four refused lines. `HoldUnreadError` now says why (its enum field is renamed `why` → `case`), so Propose's refused line reads "…: HoldUnreadError; a held work's update can't be read: <reason>", not the class alone.

## Checks
- CI on PR #283: `make check` passed (17m39s, with PostgreSQL); the three image builds passed.
- Touched areas (orchestrator, verify, modules/github, instance, decide, make, release, watch_and_report, propose, identity_and_secrets): **13378 passed**. The other areas: 5538 passed. The 490 + 748 errors and 2 end-to-end failures are all `SDS_TEST_DATABASE isn't set` (no local PostgreSQL). CI runs them.
- lint, format, types, areas, words, secrets, secret files, pins, image pins, exception text, secret names: all passed. I didn't run `make check`'s full test step locally (low-RAM host).
- `code-standards risk`: high-risk (secrets path: `identity_and_secrets/rotation_steps.py`, whose only change is its error's base class). `/code-review` (medium) found no bugs and 3 nits. I fixed one: Make/Release/Watch couldn't check now says its case. The other two need no change: nothing outside the diff reads `HoldUnreadError.why`, and a refused line's text is no alert key. `vendor-review` (Claude and Codex; agy off by configuration) gave 1 finding, which I reproduced and fixed: when two required checks couldn't be read, a check run with no status could hide a later 403. The read now prefers the one with GitHub's status (`test_githubs_status_isnt_hidden_by_another_check_read_without_one`, both orders).

## Concerns
- Only the member's checks and files reads carry the status. The scripts read and the locked-version read still drop it. Each is a few lines with the shared helpers.
- I didn't reword errors outside the stages (record errors, `UnstatedCaseError`, landlord-side errors). The runner and alarm would show their reasons once they are `SaysWhyError`.

## Calls
- The status appears as "<reason>: GitHub answered <n>": one helper, fixed words plus a number (HQ's call of 2026-12-18).
- The files read carries the status too, beside the member's checks read. It's the first read Verify asks, so a token GitHub refuses hits it first.
- `WorkSaysWhyError.why` leaves out the work, since every alert already names it.
- `HoldUnreadError.why` (enum) is renamed `case` so the class can say why like the others.

## For HQ
- Nothing needed in other workers' files.

## Rules followed
- 5, 6, 10, 16, 27, 34: no flow, line, acceptance or check changes. Only the text of errors and alerts changes.
- 9: rollback paths are unchanged. `HealthFailedError` keeps its fields.
- 11, 28: nothing new is written to the record. Refused steps add nothing, as before.
- 21: every raise still alerts, and now names why (`test_rule_21` in `tests/instance/run`: a stage error's reason and a pass's reason reach the alert).
- 23: a reason holds only fixed words and numbers. A body that echoes the token never reaches a reply or a reason (`tests/modules/github/test_rule_23.py`), and `tests/orchestrator/says_why/test_stage_errors.py` checks no work or outside text reaches `why`.
- 25: no new call or action.
- 30: a reply's status is checked as an HTTP status, and only on couldn't check. Anything else is couldn't check with a fixed reason (`tests/modules/github/test_rule_30.py`).
- 35: the stop is untouched.
- Build qualities: one home for the status words (`with_status`) and for an error's alert name (`named`) (1). Couldn't check stays couldn't check (2). A typed `status` field is checked on both sides of the contract (4).

## Standards followed
- Code Brain 3: log lines stay structured; the runner adds `why` to each.
- Code Brain 4: no new swallow. Existing ones still log and alert.
- Code Brain 5: no secret, header, token or body is logged. Errors' texts stay out, and only `why` is shown.
- Infra Brain 2, 591-593, BWS handling: no secret, env file or token touched.
- Low-RAM host: I ran the touched areas locally and left the full suite to CI.
