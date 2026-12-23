Outcome: done

# The running release's check: its page and its wiring

This holds every commit of #337, and replaces it. That change is described in `sds-vps-3-5-running-release-report.md`; this report is for what was added since.

## What I built

- `docs/operations/releases.md` gives the note's whole path, `/var/lib/sds-landlord/launches/running-release.json`. `tests/landlord/server_kit/test_releases_page.py` holds the page's command to the state folder the kit gives the landlord and to `RELEASE_NOTE`.
- `tests/landlord/running_release/test_wiring.py` builds the landlord with `landlord_from`, from settings, and runs one pass of the check. A part two hours behind fails under a limit of one hour and passes under three. The list is read from the address in the settings, and the ping goes to this check's own heartbeat address with the other one placed too.
- The page says that when an older service is given one of the new values, each run of the kit restarts the landlord, which comes back on the defaults, and then stops at the service.

No code changed, only the page and tests. `src/sds/landlord/asks.py` is `main`'s with #337's change.

## Checks

- Each test fails when what it guards is broken. I made each change below, ran both tests, and put it back:
  - Wiring: the first heartbeat's file given to this check; the limit fixed at its default; another list address. The wiring test failed each time.
  - Page: the folder left out of the page's path; another folder in the kit; another `RELEASE_NOTE`. The page test failed each time.
- The restart: confirmed in `kit_landlord.py`, and by a throwaway test on the kit's made-up server. With a compose file that lacks the three settings and a limit of 7200, a run set the variables, stopped and started the service, then stopped with couldn't check, the landlord running. A second run did the same.
- `make check`: `all checks: passed`, 23,326 of 23,326 tests, in two parts side by side, on `main` as of #339. #340 was merged after it; on that, the tests of the landlord and the README, and the format, lint, and words checks, were run. CI runs the whole check on the final commit.
- Two earlier full runs didn't pass, while the machine was short of memory. In one, pytest was killed. In the other, one test ran past its limit of 600 seconds and the type check past its 120. Both passed in the last run, with none of this change's files altered between.
- `/code-review` (low) on what was added: no findings.
- `code-standards risk`: high-risk, for files #337 changes. The vendor review was run on those in #337. I didn't run it again, since only a page and tests were added.
- Nothing ran against a real server, Docker, Healthchecks, or GitHub.

## Concerns

- #337's concerns stand. The handoff and the worker's prompt gave different names for this report; it's at the prompt's.

## My calls

- The page test reads the folder from the settings the kit gives the landlord, not from `LAUNCHES_FOLDER` directly, so it also holds if the kit points the landlord elsewhere.
- The wiring test has two limits, so a limit fixed at any one value fails it.
- Neither test is named for a rule: they hold a page and wiring, and #337 has the rules' tests.

## Rules followed

- 5, 6, 11, 28, 29: don't apply. No stage, record, or stored data is touched.
- 21 (never waits silently): the wiring test holds the time limit and the alert's address to the settings.
- 30 (what arrives is checked): unchanged from #337.
- 12, 18: unchanged. No secret or credential goes anywhere new.
- 23 (a secret goes from the store to its user): each address in the tests is made up.
- 3, 17: unchanged. The check deploys nothing.
- 20, 32: unchanged. The wiring test builds the landlord through the settings' own reader.
- 35 (the Warden's stop): untouched.

## Standards followed

- Code Brain 3, 4, 5: no logging or exception handling is added.
- Road `notifications`: unchanged; the wiring test holds the check to its own Healthchecks address.
- Infra Brain 3: no image is named.
- Infra Brain 2, 591-593: no secret or token in a file.
- code-standards STANDARDS.md and this repository's CLAUDE.md: followed. No suppression comment.
