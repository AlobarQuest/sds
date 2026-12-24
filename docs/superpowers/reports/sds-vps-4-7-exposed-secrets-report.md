Outcome: done

## What was built

- **A command, `sds-report-exposure`.** The Warden names a secret by its inventory name, and a member for a client's own. It starts the rotation or the notice itself, or finds the open one, and says which. An unknown name is refused and not repeated.
- **An answer for every secret in the inventory.** SDS rotates Change Manager's credential and the record's password. For the others the Warden is told at once and each day until it's marked rotated, and the client sees it in Change Manager. A test fails for a later secret with no answer.
- **Ages.** Each secret SDS rotates, alert-hub's token, and the client's secret is read. One past its age is an alert, and so is one that can't be read.
- **A landlord ask that changes one database role's password.** The database and role come from the landlord's list; the ask holds a SCRAM verifier, which reaches `psql` on its standard input.
- **The record's password is rotated in place.** The new value is stored before the role changes. An instance that stopped between any two steps opens its record with whichever value the role has, and finishes.
- **`docs/operations/exposed-secret.md`:** how to report one, and what happens next for each.

At `main` first: nothing in `src` called the exposure door, there was no such command or ask, and `ROTATED` held one secret. No gap was gone.

## Checks

- `make check`: `all checks: passed`, 23,670 tests collected and 23,670 passed. Two full runs before it failed. The first had test names that changed between parts (mine, fixed), and two self-tests of `make check` ran out of time with five parts at once. In the second, one timing test of the secret files check failed; this change doesn't touch it, and it passed 12 of 12 times alone.
- On a real PostgreSQL that asks for passwords: the rotation, an interruption before and after each act of the switch, a lost reply, a refusal, and a server with no connection left.
- `/code-review`: 9 findings. 7 fixed, 1 fixed in part (a second report after the switch, below), 1 left (an old secret's first rotation being for an exposure: the store's date isn't reliable then).
- The risk check says high-risk, so the vendor review ran: Claude and Codex both finished, and agy is off by configuration. Of Codex's 3 findings, 2 are fixed with a test (two reports at once; a connection opened during the swap). The third, a failure after sign-in taken for a refusal, already needed the other value to sign in; the one place that didn't, the confirm step, is fixed. The fixes weren't sent through it again.
- The security scan has no blocking finding. It ran on a Python of uv's, since its own environment isn't on this machine.

## To do in the next release

The entries are written as the module `sds-report-exposure`, with the Warden's name and the time in the fact, since the last release refuses one by the Warden. This release reads one by the Warden: the next can write it.

## Concerns

- **The Bitwarden token's and the landlord credential's ages aren't watched.** The instance can't read when either was made, and raises nothing. The page and `NO_AGE_HERE` say so. The server's kit could watch them: that's HQ's to place.
- Only the client can mark a notice rotated, also for the Warden's secrets.
- A new password ends no session that's already open. The page says to restart the database if that matters.
- Release the landlord first, and let its list be written with `role`. Until then the rotation's check is couldn't check. Don't go back a release while a rotation of the record's password is open.
- The tests now need a superuser on the test server, and write two rules to its `pg_hba.conf`. `README.md` says so.
- No standard in the handoff covers a password's storage form. SCRAM-SHA-256 is PostgreSQL's own.

## My calls

- A report once the rotation's switch was asked for, or while a scheduled rotation is open, is couldn't check: the exposed value may be the new one. "Asked twice" holds until then.
- Telling and ages run under the stop. The earlier rule 35 test that held them is replaced.
- The Warden is always told of a secret only they can rotate, whatever the settings say.
- A due rotation the stop held starts at the next pass once it's clear, not at the lane's next hour.
- A value counts as refused only when another value signs in just then.
- Reporting a kept copy rotates the secret it's a copy of.

## Rules followed

- 1, 2, 8, 31: a rotation is approved under house rules 1 and 2, as before. 7: only the client marks a notice.
- 4: both responses start at Intake's doors. 5, 6: the rotation passes every stage, one way.
- 21: every step can be run again, one process at a time starts a rotation, and a stuck one is raised.
- 25: each step is asked for one secret by its work; the landlord's ask names one record.
- 30: the name, the member, the ask's body, and the reply are checked before use.
- 9, 16: the switch is done when the new value signs in and the old one doesn't, or the old one is put back. 27: the new value is matched by its fingerprint.
- 10, 34, 36, 37: no change; no model or member's work is touched.
- 11: the entry names the Warden. 28: entries are only added.
- 12, 18: the landlord refuses another client's record; the role is its list's. 19: nothing opens a way in from an app.
- 23: a password or its verifier is in no command line, log, reply, or entry.
- 24: an exposed secret is rotated at once, or told at once and daily.
- 26: the instance gains one ask, for its own role. 14, 15, 33: no client-specific code; the kit writes `role`; nothing new to pin.
- 35: no rotation starts under the stop.
- House rules 1 and 2: tested for the record's password, wired and on a real PostgreSQL.

## Standards followed

- Code Brain 3: JSON log lines on stdout. 4: each caught error is logged or answered as couldn't check, and says why. 5: no value is logged.
- Infra Brain 591-593: no token is in a file. 1032: an exposure is due at once whatever its age, and a rotation ends only when the old value is refused. For a notice, SDS has only the client's mark.
- `STANDARDS.md` and `CLAUDE.md`: followed, with no suppression comment. No disagreement with a rule was found.
