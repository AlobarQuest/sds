Outcome: done

# The client's approval of a takeover's list: read and shown now (second of the takeover's pull requests)

An onboarding proposed can hold an optional `take_over` part: the app, its source, domains, settings by name, storage, databases with each backup's proof, the other database hosts its settings point to, and the landlord's list's fingerprint. The record reads it strictly, the proposal's fingerprint covers all of it, and Change Manager shows it in plain words. Nothing writes it. An approved one is refused as onboarded, with no ask of the landlord. The types are in `members_and_directives/take_over_proposed.py`, and the reader in `record/take_over_body.py`.

## Checks

- `make check`, whole, on the last commit of code, with its tests in 4 parts side by side: `failed: tests`. 25,145 tests were collected and 25,144 passed; every other check passed. The one that didn't, `test_the_clean_tree_is_passed`, runs the whole of `make check` again on a clean copy, and ran past its own limit of 600 seconds while it shared the machine with the other parts and another worker's tests.
- That test run again alone on the same commit: passed, in 230 seconds. It needs that copy's `make check` to end with `all checks: passed`.
- `code-standards risk`: `normal`. `/code-review` gave three findings, all fixed: a reason's limit was too low for a restore with many tables that differ; a changed file got past the refusal; and "None" was shown where a setting couldn't be checked.

## The next pull request, which writes the part

- `members_and_directives/onboarding_file.py` and `instance/onboard_member.py`: take the landlord's kept list, as a file, and check its client. `as_proposed` in `tests/landlord/take_over/test_what_the_client_approves.py` is the mapping from it to the part; move it into code. A reason past 65,536 characters, or a name that's blank, is refused, so the writer has to say so plainly.
- `members_and_directives/onboard.py`: give the part to `OnboardingProposed.of`, compare it in `_for_the_file`, and count a new list as a change in `_nothing_to_propose`. The refusal `NOT_TAKEN_OVER` stays until the move.
- `record/onboarding_entries.py`: `of` takes the part. `record/samples.py`: put it in a sample. `record/last_release.py`: take it off `READ_AHEAD`, once `last_release.toml` is written from a release that has this change. `tests/record/last_release/test_rule_29.py`: drop `WRITTEN_PARTS` and the test that no code writes it.
- `members_and_directives/readiness_checks.py`: a database that's taken over still reads as missing, by `TAKING_IT_OVER`, so Backups would stay off for it once in force. That needs an answer of its own, with `TAKING_IT_OVER`'s words left as they are.

**At the move,** the instance sends `list_fingerprint` and the app's uuid from the approved proposal. The landlord finds the kept record by the asking client and that uuid, works the fingerprint out again from the kept `list` with `compact_text`, and goes on only when that, the kept `fingerprint`, and the one sent are the same. It should also list the app again and compare, since the kept list says only what was there then. The list doesn't cover the proofs, so the landlord reads those from its own record.

## Concerns

- The footprint names the app and its databases by the landlord's names, and the list by their uuids. Nothing here can check that they're the same ones; the next change has to.
- The page doesn't say that storage, such as uploaded files, wasn't backed up. Whether the client is told is HQ's to say.
- The page's feature lines still say "It's on once you approve", as for any onboarding, though a takeover's come on only after the move.

## My calls

- The networks and each database's image aren't in the part: the handoff doesn't list them, and the list's fingerprint covers them. The app's uuid is, since the landlord keeps the list by it.
- Other hosts are a list of objects, not an object keyed by host: the last-release check reads an object's keys as fields.
- While the takeover approved last stands, every `sds-onboard` run is refused, whatever the file says: another file could create a second app beside the running one.
- An app is created or taken over in one proposal, never both, and only one that deploys is taken over.
- Limits: 1,000 items in a list, 255 characters in a name, 2,048 in a domain, 4,096 in a path, 65,536 in a reason.

## Rules followed

- 1, 2, 7, 31: only the client's answer approves, tied to a fingerprint of all of the part; an approved takeover acts on nothing.
- 5, 6, 8, 24, 35: not touched: no house rule, stage, exposed secret, or stop changes.
- 21: a run again gives the same refusal and adds nothing; the reason is in its last line.
- 30: an unknown field, wrong type, or value past its limit is refused, and the page escapes every text.
- 11, 28: the proposal stays the Warden's and the answer the client's; nothing is edited.
- 29: read one release before it's written, with no migration; a test shows no code writes it.
- 18, 19, 26: no new ask, access, or credential, and no area imports the landlord's code.
- 23: settings by name only, and a test looks for a value in what a real run gives.
- 3, 14, 15, 17, 33: every instance gets the same code, and nothing pinned changes.

## Standards followed

- Code Brain 3, 4, 5: no new log line but the refusal's fixed reason; no exception is swallowed; nothing secret is logged.
- Infra Brain 2, 3, 591, 593: no secret, image tag, or token is added.
