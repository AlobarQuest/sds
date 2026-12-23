Outcome: done

# A rotation that's interrupted can always be finished

## Built
- **Both values from the start** (`rotation_listing.py`): while the record holds a rotation that hasn't ended, the instance lists the values that the secret, the temporary secret, and the kept copy hold, and only those the record names. Otherwise it lists one. The credential's lane keeps a running instance's listing to that, so an ended rotation's old value is refused at the latest at the next check.
- **Unreadable is couldn't check:** a start that can't read the record, the store, or a temporary secret says which, exits with code 3, and is started again. A secret that isn't there is still code 2.
- **A pause between the switch's tries** (`rotation_switch_pause`, optional, 10 to 600 s, 300 by default), by the pause Make's and the deploy's tries use. It gives no reply yet and never blocks the loop.
- **A retry goes on from the copy the record names.** No second copy is asked for in the round.
- **A lost temporary secret is a failed round.** The switch puts the old value back in both places first, and Make makes another value, up to the limit on rounds. The record says the old value is back only when Change Manager's own check passed. Otherwise the work is stuck, comes to the Warden, and both values stay listed.
- **The put-back** places nothing from a switch's ask until that rotation ends, and works again after it. Its code needed no change; tests now cover these cases.
- The two operations pages say all this.

## Checks
- Tests written for items 1, 3 and 4 failed on `main` first. For the pause (item 2) I only read the code there; I didn't run a failing test. The put-back's new tests cover behavior `main` partly had.
- Restart tests over the real wiring pass: the store refuses either write; a stop before either of the swap's writes; the temporary secret gone before and after the place; and the Warden's retry sent through the real path. Only the login checker is a stand-in.
- `make check`: **not green here.** It ended `all checks: failed: tests`: 23,217 of 23,218 tests passed, and every other check passed. The one that didn't, `test_the_clean_tree_is_passed`, ran past its own 600 s limit on a machine shared with other workers; alone, it passed in 508 s. An earlier run had five failures from load; each passed alone.
- That run came before the last merge of `main`. After it, the test above and 15,095 tests of the areas this touches passed, but not the whole suite; CI runs it all.
- `code-standards risk`: `high-risk` (secrets), so `vendor-review` ran twice, with Claude and Codex; agy is off by configuration. First run: 2 findings, both fixed. Second run: 2 findings, both fixed. It wasn't run a third time.
- `/code-review` (medium): 6 findings. Four fixed; two are kept as decided, under My calls (stuck when unsure; both values until the end). It wasn't run again after the fixes.

## Concerns
- The example settings file under `deploy/` doesn't name the new optional setting; that folder isn't mine.
- A rotation's record that can't be read keeps the instance from starting until it can be.
- After a restart, a rotation that switched but hasn't ended has both values listed until it ends, as the handoff asks.
- The Standards section has nothing on secrets beyond logging and tokens in files.

- A switch's reply recorded before this release is read as it was written then; the next round checks again.

## My calls
- A value the store lost is still listed, by the record's fingerprint, while the last switch is unsure: Change Manager may hold it.
- An old value that was placed but couldn't be checked is stuck, not another round: the record can't say it's back.
- A temporary secret lost after the secret took the new value still goes back to the old one: it's one path, and it's checked.
- The keep needs only the old value, so a lost temporary is dealt with at the switch, which has the turn to place.
- A secret changed by something else since the old value was kept is stuck and left as it is.
- The pause is shortened to fit Release's time limit instead of refusing the file, so existing files work.
- The record is checked before the credential is listed, since the listing reads it. At the start only works named as rotations are read.
- `wiring.py`, `credential_lane.py`, and `the_instances_settings.py` changed because the setting and the listing need them.

## Rules followed
- 5, 6: a lost temporary goes round again from Make by the existing failed line; each stage still writes its own.
- 9, 36: a failed switch puts the old value back; nothing rolled back is tried without a new round. No hold changed.
- 10, 27: the switch still needs this round's acceptance and Verify's fingerprint.
- 11, 28: entries name the module, the instance, or the Warden, and are only added.
- 12, 18, 19, 26: only this client's secrets are read, places go through the landlord, and only the lane gained the temporaries' part.
- 14, 15, 33: one setting with a default; nothing new is installed or pinned.
- 16: the old value is refused once a rotation ended, over a restart too (rule test).
- 21: tries wait, every step can be asked again, and a wait is raised past its limit (rule test).
- 23: no value or fingerprint in a log line or an error (rule test). The record holds fingerprints, as before.
- 25: deletes still name what they delete.
- 30: replies and stored values are checked before use. 34: Verify's checks are unchanged.
- 35: the stop is read before each step and place, as before.

## Standards followed
- Code Brain 3, 5: structured log lines with names and error types only. Code Brain 4: each caught error is logged or raised by type, with a comment.
- Infra Brain 591-593: no token in any file. `STANDARDS.md`: no suppression comment was added.

Outcome: done
