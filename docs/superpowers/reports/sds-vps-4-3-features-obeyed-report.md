Outcome: done

# Each feature runs only while it's on

## Built
- **One reader** (`MembersOnTheRecord.feature`): on, off, or couldn't check, by the onboarding in force. Release's part and the databases carry what's off from that same read.
- **Update off:** the npm lane reads and reports nothing for the member. **Deploy off:** Release merges, asks no health read, set, run, or deploy, and its done line says SDS deployed nothing. **A statement that needs an off feature** is refused by name before the merge; Migrations needs Deploy. **Rollback** doesn't ask.
- **Backups per database:** each ready one is backed up; one that isn't raises nothing, and the client's page names it.
- **A created app** gets Deploy on when only its addresses couldn't be read. Its first deploy goes ahead though its health can't be read before it; later ones wait for that read as any app's does. The page and the record use one function (`features_on`).
- **Coolify's deploy on a push is off** for an app the landlord creates, and is read back before the create is finished (`is_auto_deploy_enabled`, confirmed in 4.7.13's source).
- **The timing test** uses the thread's own processor time, alternates short and long lines, and has a test showing a square-time reader fails.
- `docs/operations/onboarding.md` says what off means for each feature.

## Checks
- `make check`, before this report was added: `all checks: passed`; 23,391 tests collected, 23,391 passed. The lint, format, words, and secrets checks were run again with the report in place, and passed.
- An earlier full run failed one end-to-end test, whose made-up member had no feature on; its fixture now has them on.
- `/code-review`: two findings in this work fixed, two answered by wording.
- `code-standards risk`: high-risk (secrets, by a test file's name), so `vendor-review` ran: Claude and Codex finished, agy is off by configuration. Codex kept three findings, none reproduced by a test: one is HQ's call on backups per database (below), two are about rotation code already on `main`.

## Concerns
- No real Coolify was asked: the setting's name comes from its source.
- An app the landlord didn't create keeps its own push-deploy setting, so Coolify may deploy it on a merge with Deploy off.
- The restart lane, not in this work, reads a created app's health before its first deploy.
- A correction approved earlier for mixed databases now counts Backups as on, since its features are worked out when read.
- A change merged before its feature was turned off, with nothing done on the app yet, waits refused at Release until the feature is on.
- The reviews raised unproven questions about files not in this work, already on `main`: `rotation.py`, `rotation_listing.py`, and `credential_lane.py`. Worth HQ's look.

## My calls
- Off travels inside the part each stage already gets, so the conveyor needs no change.
- A created app is marked by a second missing item in the existing form, so there's no new field or kind of entry, and `last_release.toml` is unchanged.
- Onboardings approved without that item keep Deploy off, as approved; a rerun proposes it on.
- The first-deploy exception ends at the first recorded deploy of that app; a work that can't be read counts as one.
- Once a set, run, or deploy may have acted, Release finishes though a feature is turned off.
- A create whose push setting isn't off stays unfinished, couldn't check, and is checked again when asked again.
- With no database ready, the member's record gets one line a night saying so.
- An older approval with Backups off for mixed databases still has its ready ones backed up, as house rule 5 and HQ's call on item 6 say.

## Rules followed
- 4: Update's facts still enter at Intake's door; off sends none.
- 5: nothing returns to an earlier stage; a refusal stays at Release.
- 6: Release's done line says the change merged, SDS deployed nothing, and why (`test_rule_6`).
- 21: a step run again finishes a deploy that began, and an undeployed app doesn't wait on a read that can't pass (`test_rule_21`).
- 25: with a feature off, its module isn't called; no step here deletes.
- 30: Coolify's setting must be a true or false; anything else is couldn't check (`test_rule_30`).
- 9: rollback works with Deploy off (`test_house_rule_3`).
- 10, 27, 36: Verify's acceptance, the candidate's fingerprint match, and the hold are unchanged.
- 11, 28: who acts is recorded as before, and only new entries are added.
- 18: only the landlord asks Coolify.
- 19, 26: no part of an instance gets new access; whether an app was deployed is read from its own record.
- 23, 24: no secret is read or moved; reasons name an error's type only.
- 14, 15, 33: no per-client code, no new install step, no new dependency.
- 35: the lanes ask the stop as before.
- House rule 3: always on; it doesn't ask whether Deploy is.
- House rule 5: a database that isn't ready never stops the others (`test_house_rule_5`).

## Standards followed
- Code Brain 3: no new logging; what exists stays structured JSON.
- Code Brain 4: each exception caught is raised again or given as couldn't check, with the reason inline.
- Code Brain 5: no secret, header, or body is logged or put in a reason.
- Infra Brain 591, 592, 593: no BWS token in a file, in history, or inline.
- `STANDARDS.md` and this repository's `CLAUDE.md`: followed, with no new suppression.
