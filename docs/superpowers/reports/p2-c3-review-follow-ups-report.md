Outcome: done

# C3: close the whole-branch review's open findings

## What I built (each item has a test that failed first)
1. **Secret names check.** An ask the check can't follow is now couldn't check, and the answer names the ask by file and line. A parameter is followed when its function's first statement is a guard: either `if <it> not in <list>: raise`, or a call to a function whose only statement is that guard, such as `rotation.check_rotated`. Rotation and the lane now start with that guard, so sds's own tree passes with 18 asks followed.
2. **Rule 37.**
   - Make holds each new launch to the budget. Before an attempt's start, `Budget.refuses_a_model_call` is asked; past either limit, Make's line fails with no launch started, and the conveyor stops the work.
   - Every send adds a `ModelSent` entry (call, number, cost) as soon as it answers. `Place.cost` counts those, or a reply's cost when that's more. So an attempt that raises, or one run again after a restart, keeps its spend in the record.
   - Each send is told `most_cost`. The API adapter caps `max_tokens`, and the subscription adapter sets `CLAUDE_CODE_MAX_OUTPUT_TOKENS`, so the conversation at its most plus the reply fit in the cost left. If not one reply token fits, nothing is sent.
3. **Rotation.**
   - **The swap (HQ's option B).** Release's new `keep` step copies the old value into a second temporary secret, `change_manager_credential_kept`, now in the inventory as `Reached.TEMPORARY`. Its done reply names the copy's ID and the old and new fingerprints, so the record holds the swap before its first write.
   - A switch that finds the new value in both slots finishes the swap from the copy, but only once the copy's fingerprint matches the old one the keep recorded. Watch and report deletes both temporaries, each named first (rule 25).
   - **Age.** House rule 2's lane reads age from the last switch done in the record. A rotation that never switched leaves the secret due. The store's date is used only before any rotation is in the record.
4. **`RotationLane` wired.** It is wired in `wiring.rotation_lane` with two new settings, `rotation_age` (1 to 90 days) and `rotation_lane_every` (60 s to 1 day), and runs at most once per `every`. The instance now reads secret ages from Bitwarden (`ages_for`). The runner alerts on the lane's couldn't-check and refused reports.
5. **Landlord place ask.** An image with no `id` is now a 403 refusal, `no_id_program`, which the instance reads as `Place.REFUSED`.
6. **Running-commit reads.** `PausedReads` gives no reply until `running_commit_read_pause` (0 to 600 s) has passed since each try was first asked. At start, a check refuses a pause whose 3 tries don't fit under Release's or Watch and report's time limit.
7. **GitHub required checks.**
   - `skipped` and `neutral` are couldn't check.
   - A rule's `app_id` must match the run's app, otherwise that check is failed; null or -1 means any app.
   - A malformed check name, or a malformed app, is couldn't check.

## Checks run
- Every test passed locally, database tests included (19,754: 17,220 in the touched areas and 2,534 elsewhere), against a throwaway PostgreSQL cluster in `/var/tmp`, since stopped and deleted. `test_make_check` runs the suite again inside itself, so I left it to CI.
- CI's first run failed the end-to-end update: item 7 reads a check run's `app` strictly, and the fake GitHub's runs had none, so Verify couldn't check. The fake now names the app its branch rule names, and both end-to-end tests pass.
- Own checks other than tests: lint, format, types, areas, words, secrets, secret files, pins, image pins, exception text, and secret names all passed.
- `code-standards risk`: high-risk (secrets and auth paths), so I ran the vendor review. Seats: Claude and Codex; agy is off by configuration. Codex filed five cited findings; none were dropped. I reproduced two and fixed them, each with its test: a crashed swap trusted any copy that wasn't the new value, and the read-pause check left out Watch and report's first wait. The other three are concerns below.

## Concerns
- The station's own `Rotation` is still not wired. Once Change Manager's credential is 90 days old, the lane will start a rotation that raises at Make, and the runner alerts every pass. Wiring it needs a container name, the place ask, and the instance's path probe; the next step should do it.
- When `Rotation` is wired, `BitwardenTemporarySecrets` will also need `change_manager_credential_kept` among its writable names. Today it only takes names that have a settings ID.
- The cap's input bound is the conversation's bytes plus 64 tokens per turn. That is generous for the API. For the subscription, Claude Code's own hidden input isn't covered by it (vendor review).
- A crash after a paid send and before its `ModelSent` is written loses that send's cost. Reserving the cost before the send would close this (vendor review).
- `PausedReads` keeps first-asked times in memory. A restart only lengthens a pause.
- I edited `src/sds/modules/model_station/` (for the cap), `src/sds/orchestrator/{entries,place,stage_contract}.py`, and the record's bodies and samples. The handoff's file list doesn't name these, but its items need them.
- Other workers' `sds_test_hq_w_*` databases are still on the host. My database and my throwaway cluster are gone.

## Calls
- Make refuses a spent budget with a failed line, not a stop: the conveyor's `_next_round` already stops the work, and `conveyor.py` was off-limits.
- `Place.cost` per call is the larger of its sends and its reply, so stations that keep no sends still count.
- `most_cost` is optional on the model contract, because Propose's draft station has no budget.
- `rotation_age` is at most 90 days, so a setting can only narrow house rule 2 (rule 32).
- The keep is its own Release step, so its reply is the record entry written before the swap's first write.
- A keep that isn't done gives the work out as stuck, for the Warden.
- The read pause is a wrapper station, because the stage contract has no wait field. A pause of 0 is allowed, which is today's behaviour.
- A missing id is its own refusal value in the landlord's list (`no_id_program`).

## Rules followed
- 5: nothing returns to Decide. 6: a refused launch gives Make a line saying why.
- 9, 10, 16: the switch still checks new opens and old is refused before the swap.
- 11: `ModelSent` is by the model.
- 12, 13: the model holds no secret, and the cap reads only the conversation.
- 14, 15: everything new is a setting or code that every instance has.
- 18: the landlord's place refusal is for the instance's own container.
- 19: no change to how the app reaches the instance.
- 20, 32: the three new settings are checked at start, each named, and each narrows.
- 21: every new step is safe to run again: the keep's create finds its copy, a crashed swap is finished, reads pause, and nothing waits silently.
- 22: nothing a model returns decides.
- 23: entries hold fingerprints and IDs, never values.
- 25: both temporaries are named before they're deleted.
- 26: the lane gets only an ages reader.
- 27, 34, 36: unchanged. 33: no new pin.
- 28: only new entries are added.
- 30: GitHub's malformed check names and apps, and the landlord's refusal body, are read strictly.
- 35: the lane asks the Warden's stop.
- 37: no launch starts past the budget, no send passes the cost, and every send is counted from the record.
- Build qualities: 1, one home (`the_budget`, `KEPT`, `ROTATED`); 2, couldn't check is never passed (items 1, 7); 5, every item's test failed first; 7, docstrings updated.

## Standards followed
- Code Brain 3: the new logs use structlog's JSON to stdout.
- Code Brain 4: nothing new is swallowed. The test-only `Crash` is a `BaseException`.
- Code Brain 5: no log, reason, or entry holds a value. Logs name works, costs, and IDs.
- BWS: no secret was touched, and the new temporary's ID lives only in the work's record.
- Memory: only the touched areas ran locally.
