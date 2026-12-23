Outcome: done

## What I built
- **A close or a cancel no longer ends the wait.** Once the app is back and the work is held, the member's other work waits at Release until the default branch holds the revert or the Warden lifts the hold. Before, the Warden's close ended the wait, so the next release could put the held change live.
- **The lift ends it**, on closed or cancelled work too, wherever the branch is.
- **Work closed before the app is back** makes nothing wait, as before.
- **The reason says what ends the wait.** Beside closed work, that's the lift alone, since SDS asks nothing more of the rollback after a close. Beside other work, it's the revert or the lift, and for work not yet ended it says the lift needs a close or a cancel first.
- **The alert past Release's time limit** gives that reason after the time and the limit.
- **The client's page** and the read route give the version that runs for as long as the wait lasts. The page's text now says the lift ends the wait too.
- `catching_up.py` stays the one home of the reading; `beside_a_rollback.py`, the page's reply, and the lift all read it. Docstrings and the tests that expected the close to end the wait are corrected.

## Checks
- The fault was confirmed on `main`'s code first: 7 of the new or changed tests failed, among them other work's wait after a close.
- A lift is proved possible, through the Warden's real path, in each ended state where the wait lasts: closed; cancelled; stuck then closed; stuck then cancelled; stopped then closed; cancelled then stopped; and cancelled, stopped, then closed a second time. In each, the page agrees with the wait.
- `make check` on the committed code: `all checks: passed` (21584 tests). Only this report changed since. An earlier run failed on a type error in a new test, now fixed.
- `code-standards risk`: normal. `/code-review` (low): no findings. One test was reworked after that review.

## Concerns
- **Work closed under the earlier behavior.** If its hold was never lifted and the record doesn't say the branch holds the revert, the member's other work waits again after this change, until the Warden lifts the hold. The alert says so.
- **A fix of the branch made outside SDS isn't seen.** SDS reads the wait from the record, so after a close only the lift ends it, even if someone reverted the merge by hand.
- **The lift is still refused on work that hasn't ended** while the branch is behind, since a new round would start on the failed release. The way out there is a close, then the lift. The Warden can close held, stuck, and stopped work.

## My calls
- The alert takes the reason from the step the alarm is given, not from a second read of the record, so the reading keeps one home and a failed read can't lose the alert.
- The alarm gives the reason of any wait at Release, not only this one: a rollback, a restart, or a reply not in yet. The alert's key doesn't change, so it's still one alert.
- `src/sds/instance/alarm.py` isn't on the handoff's list of files, nor on its list to leave alone. The alert's text is made there.
- While the rollback was asked and the app isn't back, there's no hold to lift, so the reason doesn't name the lift.
- `Place.rolling_back` is unchanged: it says whether the stage still acts, which a close does end.

## Rules followed
- 5: nothing returns to Decide.
- 6: no line changed; waiting work has none until Release runs.
- 21: the wait is under Release's limit, the alert says what ends it, and a waiting step adds nothing.
- 25: no call changed; waiting work asks nothing.
- 30: nothing new arrives from outside.
- 9: the lift on ended work is how the Warden chooses a fix that moves forward.
- 10: acceptance is unchanged.
- 27: what Release puts live is unchanged; a branch counts as holding the revert only by its files.
- 36: only the lift ends a hold; `test_rule_36.py` proves it for the member's next release.
- 11: the lift, the close, and the cancel still name who acted.
- 28: no entry's shape changed, and nothing is edited or removed.
- 18: no credential or landlord call is touched.
- 23: the reason holds only a work's name and fixed words.
- 35: the Warden's stop is still read before the wait.
- Build qualities: one home for the reading; a move whose answer is couldn't check doesn't count as holding the revert; no dead code left.

## Standards followed
- Code Brain 3: no new logging.
- Code Brain 4: no exception is caught.
- Code Brain 5: nothing new is logged.
- Infra Brain 2, 591-593: no token or secret added; the tests' tokens are made as they run.
- Infra Brain 211: no branch name is assumed.
- `STANDARDS.md` and `CLAUDE.md`: followed; no suppression comments; no disagreement with a rule found.
