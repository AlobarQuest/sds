Outcome: done

# An app's onboarding can be corrected: part 1 of 2

## What I built

- **A correction is proposed.** `sds-onboard`, run for an onboarded member, runs the readiness checks again and proposes a changed footprint, or changed readiness alone. With nothing changed it proposes nothing and says so.
- **The last approved one stays in force.** `record/onboarding_in_force.py` is the one place that says which is in force, and `on_the_record.py`, the one reader of footprints, uses it. A proposal, a refusal, or an approval whose creates aren't done changes nothing.
- **Creates.** A correction asks only for what onboarding didn't create before. It removes nothing, and the log line names what left the footprint in `left_the_footprint`.
- **The page (items 4 and 5).** The record, the fingerprint, and Change Manager's page read three new parts of a proposal: `creates`, `unread`, and `replaces`. They're in `READ_AHEAD`, and nothing writes them.
- `docs/operations/onboarding.md` says how a correction is made.

**Gaps at main:** items 1 to 3 were there: 13 of the first 15 correction tests failed on main's code. For items 4 and 5, main's proposal has no field for either.

**The callers of "the latest proposal":** the client's answer path and Change Manager's list are right to use it, since the latest is the one to answer. `onboarding_approval()` had no caller, so I removed it.

## What part 2 has to switch on

Once a release with this is out and `last_release.toml` is written again:

1. `OnboardingProposed.of` fills `creates` (from the file's `AppAsk` and `DatabaseAsk`), `unread` (from each feature's `unread`), and `replaces` (the fingerprint of the one in force, none at first).
2. The three come off `READ_AHEAD` and go into `with_every_part`'s sample. `test_rule_29_an_onboarding_proposed_reads_its_next_parts_and_leaves_them_unwritten` changes with them.
3. `onboard._for_the_file` compares `creates` too, so changed limits are proposed again.

**Until then the client doesn't see the branch, port, limits, or reasons.**

## Checks

- `make check`, its tests run in six parts as CI splits them: **two tests failed, both on time limits**; 23,216 of 23,218 passed, and so did every other check (lint, format, types, rule tests, words, secrets, and the rest). The machine was running other full suites.
- The two are in `tests/checks/test_make_check.py`, and each runs a `make check` of its own in a copy: `test_a_check_that_raises_an_error_is_couldnt_check` (pyright's 120 seconds) and `test_the_clean_tree_is_passed` (600 seconds). Run again alone, with the split CI uses, both passed. The second runs `make check` on a copy of this tree, and holds that it ends `all checks: passed`.
- An earlier run, in three parts, was couldn't check: every part reached its time limit.
- The code-standards risk check says `normal`, so no vendor review.

The code review found two faults in how a failed read was judged, and one in the page. All are mended, with tests for the first two.

## Concerns

- **An onboarding can't yet be put back to exactly an earlier proposal,** such as a health address moved and moved back, or a feature turned off by a correction that's ready again. It has the old fingerprint, so it's refused in plain words. Until part 2 writes `replaces`, the Warden can list `commands` or `databases` in another order, which needs at least two of either.
- After a step back to the last release, that release reads a corrected member as it was first onboarded.
- An approval takes effect at the Warden's next run, not at the client's click.
- The hosts of an app that onboarding created aren't changed by a correction. The page says a person does that first.
- If a file changes after its approved creates were made but before they came in force, what was created isn't named as left.

## My calls

- **A correction comes in force by a `Reported` fact that names the approved fingerprint, not by a second `Onboarded`.** The last release refuses a second `Onboarded` by another name, and one member it can't read makes the client's whole list unread. The record refuses the fact unless it's the Warden's and names the latest approved proposal.
- In force starts after the creates, so backups never ask for a database that isn't there yet.
- When a failed read leaves unknown whether a feature changed, or whether one that's on still passes, the run is couldn't check and proposes nothing. So the Warden's stop, which holds back the pushed branch, also holds back a correction while Update is on.
- Refused readiness is proposed again only when it changes. A refused footprint needs a changed file, as before.
- What onboarding created before counts as SDS's: such a database passes Backups, and such an app is read for Deploy.
- Change Manager's own limits aren't in `creates`: it's made before the client can approve anything.
- I edited six files the handoff doesn't list, each a little: `instance/onboard_member.py` (the log line), `page_text.py`, `record/fields.py`, `record/last_release.py`, and docstrings in `errors.py` and `member_record.py`.

## Rules followed

- 1, 2, 7: nothing is created or in force without the client's approval, and only the Warden's run puts it in force. Tested.
- 31: the approval is tied to the fingerprint; an old one approves no new proposal. Tested.
- 21: each step can be run again, also between a create and its entry. Tested.
- 28: a correction only adds entries. Tested. 11: each entry names who acted.
- 25: only new names from the file are asked for, and nothing is deleted.
- 30: the file, the record's rows, and Change Manager's reply are checked before use. Tested.
- 23: no secret is read, logged, or recorded by this change.
- 4, 5, 6, 8, 20, 24, 32, 35: don't apply; no lane, stage, house rule, setting, or stop changed.

## Standards followed

- Code Brain 3: the run's line is still one JSON line on stdout.
- Code Brain 4: each caught error is reported by type, with its reason in a comment.
- Code Brain 5, Infra Brain 591-593: no secret or token in a log, a file, or a commit.
- `STANDARDS.md`: no new suppression comment.
