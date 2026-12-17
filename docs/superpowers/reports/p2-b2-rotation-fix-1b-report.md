Outcome: done

# B2 fix round 1 (continued from W-606): Release swaps the rotation's two values, retry-safe

This replaces #239. B2 rotates Change Manager's credential through all seven stages (house rules 1 and 2, rule 16). Intake has an exposed-secret door and an age lane. Make creates a temporary secret; Verify checks both values; Release places the new value and checks it at once; Watch confirms and then deletes the temporary. #239's report is `docs/superpowers/reports/p2-b2-rotation-report.md`.

## Built
- **Merge:** `origin/main` (`d0bca79`, after #243) merged with `origin/hq/p2-b2-rotation-fix-1` (W-606's branch, which already merges #239). The conflicts were in the docstrings of `members_and_directives/__init__.py` and `record/__init__.py`, and in `FIXED` in `tests/record/test_rule_23.py`. I kept both sides in each: B7's onboarding text and `HowOnboarded`, and B2's rotation text and `WhyRotate`.
- **The fix (W-606's commits, checked against the handoff):** `Rotation.switch` is now asked with the new value's fingerprint, which comes from Make's reply. Once the rule-16 checks pass, `_swapped` writes the new value into the main secret and then the old value into the temporary, reading each back.
  - If a write fails, the store is put back to how it stood: the temporary first (it keeps the new value), then the secret (it gets the old one back). Release is then told couldn't check and asks again.
  - A retry finds the new value by its fingerprint. If the main secret holds it, the swap is done and nothing switches back. If the store holds the new value in both or in neither, the answer is `NOT_PUT_BACK`, nothing is placed, and the work goes to the Warden.
  - Release's done line now says that the secret holds the new value and the temporary the old one, which is now true.
- **Tests** (committed before the code, in `183cd3e`):
  - a switch swaps the two values;
  - a retry after a failed secret write, and after a failed temporary write;
  - a write that landed but whose reply was lost, for each of the two writes;
  - a switch asked again after the swap, which never switches back;
  - a store holding the new value in both or in neither;
  - Release's done line.

  The earlier failure paths are unchanged and still pass.

## Checks
- **Local `make check`:** lint, format and types passed, as did areas, words, secrets, secret files, pins, image pins, exception text, and recorded failures (0 failed). Tests: 18774 collected, 17585 passed. Every test that didn't pass needs `SDS_TEST_DATABASE`, which this machine can't serve, and so does `test_make_check`, which runs `make check` itself.
- **Rotation, release and secret-store tests:** 4386 passed.
- **CI on PR #244:** `make check` ended `all checks: passed`, with 18783 tests collected and 18783 passed, database tests included. The image builds passed.
- **`/code-review` (medium):** 1 important finding and 3 minor ones. I kept none:
  - **The swap's put-back write isn't checked (important).** If it fails, the very next ask reads the new value in both and gives `NOT_PUT_BACK`, so nothing is lost by waiting one ask.
  - **"A failed read-back makes the next ask report done."** That state needs the temporary to hold the old value, which only happens after the swap's second write has landed, so done is true then.
  - **Make replies without the fingerprint.** B2 was never deployed, so the record holds none of these old replies.
  - **The stuck line's wording.** There are two `NOT_PUT_BACK` reasons, and each is branched on explicitly.
- **`code-standards risk`:** high-risk (secrets), so I ran `vendor-review`. Claude and Codex ran and both finished; agy is off by configuration. It kept 4 findings and dropped 0.
  - **A stop between the swap's two writes loses the old value (Claude and Codex).** Reproduced outside the repo by stopping the step after the first write; the retry gives `NOT_PUT_BACK`. It's the first concern below.
  - **Verify's write-back resets the age, and concurrent reports can start two rotations (Codex).** Both are #239's follow-ups, listed below.
  - **Rotation isn't wired into a running instance (Codex).** That's W-600's work, as #239 said.

## Concerns
- **A stop between the swap's two writes loses the old value (vendor-review, high).** The two writes go to different secrets, so nothing makes them land together. Closing it needs a third durable place for the old value: a second temporary secret, written before the swap. That changes the store's contract, so it's for HQ to schedule. If the process stops after the secret takes the new value and before the temporary takes the old one, both hold the new value and the old one is kept nowhere. The next ask sends it to the Warden. A retry never causes this. Failed writes, retries, and lost replies are all safe; only a process stopping in that window does it.
- **Follow-ups from #239's review (not this round):**
  - add a per-secret claim, so two exposure reports can't start two rotations;
  - Verify's write-back resets Bitwarden's last-change date;
  - a past-age work that ended blocks its own fact.
- **The merge rewrote the docstrings of `members_and_directives/__init__.py` and `record/__init__.py`.** Other workers own these files. I only joined both sides' text there.

## Calls
- **Order: the secret first, then the temporary.** It isn't the handoff's suggested order. Writing the temporary first would hold the old value in both during the window, and the new value, which is already live and checked, would be in memory only. A stop there loses the live credential. Losing the old value, which is already refused, is the lesser harm.
- **No "swap done" entry in the record.** The fingerprint and the two values read back already tell a retry where the swap stands. A separate entry would be a second home for the same fact (build quality 1).
- **A store refusal during the swap is couldn't check, not failed.** Putting the old value back in Change Manager would undo a switch that passed its checks.

## Rules followed
- **1, 2, 7, 8, 31:** unchanged. Decide covers the kind under house rules 1 and 2, and the approval is recorded as a machine's.
- **4:** the work still enters only at Intake.
- **5:** Release goes forward or round again; it never returns to Decide.
- **6:** every stage still writes its line. Release's done line now states the true end state.
- **21:** each swap write is read back, and a retry goes on from where the store stands (tested after each write). It never switches back.
- **25:** the switch acts only on the work's own secret and temporary. Watch names the delete before it runs (unchanged).
- **30:** Make's reply, now with the fingerprint, is checked when it's read (`rotation_call`).
- **9, 10, 16, 27:** rule 16's checks run before the swap, and a failed check puts the old value back. Release still needs SDS's acceptance, Verify's line, and Make's candidate.
- **34, 37:** Make and Verify are unchanged. A failed Release goes round again under the budget.
- **36:** doesn't apply. A rotation isn't rolled back after Release.
- **11, 28:** the module is named as the actor, and the record is only added to.
- **12:** one client's store and secrets only.
- **18:** placing goes through the landlord's ask.
- **23:** the swap compares fingerprints and values in memory only. No answer, line, or `repr` holds a value, and a test checks this.
- **24:** unchanged; an exposure is rotated under house rule 1 and the client is told.
- **35:** unchanged; the conveyor's stop gates every stage.

## Standards followed
- **Code Brain 5:** no value is logged or echoed. Answers carry only fingerprints and reasons.
- **Code Brain 4:** no exception is swallowed. Each failed write is answered with a named reason.
- **Code Brain 3:** nothing new logs.
- **Infra Brain 2, 591, 592, 593:** no secret, `.env` file or BWS token was added. Tests use generated sample values, and the secrets check passed over files and history.
- **Infra Brain 3 and 9:** no image changed. The image pins check passed.
- **Infra Brain 211:** the PR targets `main`.
- **`linting-formatting`:** Ruff lint and format pass, with no new suppressions.
- **`ci-gate`:** `make check` is the single gate, unchanged, and must end `all checks: passed` in CI.
- **`testing-strategy`:** tests were committed before the code. There is one test per behaviour plus the failure paths, all on in-memory fakes of the store and the landlord.
- **`build-agent-secrets.md`:** nothing here reads a credential. Values move only from the store to what uses them.
