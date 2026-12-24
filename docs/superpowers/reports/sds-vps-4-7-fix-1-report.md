Outcome: done

## What was built

This replaces #346 and holds all its commits. This round adds:

- **An exposure is always recorded and told.** Reported while another rotation of the secret is open, it's a rotation of its own at once. It waits at Make until the open one has ended, touches neither the secret nor its kept copy until then, and goes on by itself, also after a restart. An open exposure rotation that hasn't asked for its switch still answers a repeat. The command says what it `waits` for, and exits 0.
- **The Warden and the client see it.** A new alert, `A secret SDS rotates is exposed`, is open until the rotation ends, and says what holds it: another rotation, the stop, or that it's stopped or stuck. Make's time limit alert gives the reason too. The record read now gives the instance's own works, so Change Manager shows them.
- **The landlord watches its credentials' ages.** It keeps when it made each one, in a file beside the hashes. Its heartbeat reports a failure for one at 90 days, and sends nothing, which alerts too, for one whose time it doesn't know. `/health/ready` gives `credential_ages`, which changes no status. `SDS_LANDLORD_CREDENTIAL_AGE_DAYS` can only shorten the limit.
- **The command repeats nothing it was given,** and an unreadable password is couldn't check, exit 3, with its JSON line.
- **The pages:** `exposed-secret.md`, `release-of-sds.md`'s way back (the list's `role`, and two open rotations of one secret), and the settings, health, and backup pages. `NO_AGE_HERE` says who watches what.

No new kind of entry, field, or value is written to the record.

## Checks

- `make check`: `all checks: passed`, 23,739 tests collected and 23,739 passed. After it, only this report was added.
- `/code-review` on this round: 5 findings, all fixed.
- The risk check says high-risk, so the vendor review ran, on this round's commits alone: the whole branch is over its size limit. Claude and Codex finished; agy is off by configuration. Of 3 findings, one is fixed with a test (a new credential written to one of the landlord's own files). The other two are one matter, the first concern below. The fix wasn't sent through it again.

## Concerns

- **The ages share the landlord's one heartbeat,** as the handoff's "existing alert path" asks. While that alert is open, it can't tell of another fault. Every credential made before this release has no known time, so the alert opens when this landlord starts, and stays until each client has a new credential. The page says to make them at once. A heartbeat of its own would need another address.
- **No page or command sends the Warden's retry or close of a stuck rotation.** An exposure behind a stuck one waits until then. The page says so, and to change the secret by hand if the exposed value still works.
- The Bitwarden token's age is watched by nothing, as decided.
- Don't go back a release while one secret has two open rotations: the last release would run both. The page says so.
- The handoff's standards don't cover where the landlord keeps times; I followed how it keeps its other files.

## My calls

- The wait is at Make, before the first ask, so the client is told and the house rule's approval is recorded first.
- Of two rotations that haven't begun, the one reported first goes first.
- A rotation that can't be read holds back others of its secret, and doesn't keep an exposure from being recorded.
- Times are kept by each credential's hash, so one is never taken for another client's or a later credential.
- Times that can't be read hold back no new credential; the others' ages then couldn't check.
- With no hashes file there's no credential, so nothing is old.
- The new lane runs under the stop, since it only alerts, and has a slot of its own (`REPORTS` is 7).
- Tests changed: the two that asserted a report is refused beside an open rotation, and the ones that count the lanes, the settings, and the health answer's fields.

## Rules followed

- 1, 2, 8, 31: each rotation is approved under a house rule before it waits. 7: nobody approves for the client.
- 4, 5, 6: an exposure enters at Intake and passes every stage, one way.
- 21: the wait has Make's limit and an alert with its reason; a repeat, two reports at once, and a restart start nothing twice.
- 25: the waiting rotation asks for nothing. 30: the command line, the times file, and the hashes are checked before use.
- 9, 16, 27: the switch and its checks are as they were. 10, 34, 36, 37: no change.
- 11: the entry names the Warden. 28: entries are only added.
- 12, 18: a credential's age names its own client; one client's is made alone. 19: no way in from an app.
- 23: no value or hash is in an output, a log, or a reason.
- 24: an exposure is recorded and told at once, whatever else is open.
- 26: no new access. 14, 15, 33: one setting for every landlord; nothing new to pin.
- 35: nothing rotates under the stop; telling goes on.
- House rules 1 and 2: tested for both secrets SDS rotates.
- Build qualities 1 to 8: the 90 days has one home; an unknown age is never young; each new part does one job, with tests; the pages say what the code does.

## Standards followed

- Code Brain 3: JSON log lines on stdout. 4: each caught error is logged or answered, with why. 5: no secret is logged; errors go by type.
- Infra Brain 591-593: no token is in a file. 1032: an exposure is due at once whatever its age, and ends only when the old value is refused.
- `STANDARDS.md` and `CLAUDE.md`: followed, with no suppression comment. No disagreement with a rule was found.
