Outcome: done

# C2: whole-branch review of sds at f6e06ee, and the blocking fixes

## Areas reviewed
Six Opus reviewers covered all of `src/sds/`: (1) the landlord; (2) identity and secrets, with Make's rotation; (3) orchestrator and record; (4) the seven stages; (5) modules and members_and_directives; (6) checks, instance, and Change Manager. I checked each finding that blocks against the code. I kept findings that were confirmed, plus plausible ones as follow-ups.

## Blocking findings, fixed (each test failed before its fix)
- **Propose's "client is told" line lost on retry** (rules 21, 24). `conveyor.py` wrote `Proposed`, then the told line, as two separate writes. If the second write failed, a retry never wrote the line. Now `_what_the_client_is_told` works the line out from the record on the step after `Proposed`. That covers an exposed rotation and house rule 7's patch past a version limit. Test: `tests/members_and_directives/rotation/test_a_lost_line.py`.
- **Launches removed without being named first** (rule 25). `launches.remove_launch` is reached from the ended/expired paths of `owned` and of start, and from the remove ask. It logged nothing before deleting. It now logs `removing: <why>` with the name first, and the reaper no longer logs a second line. Test: `tests/landlord/test_rule_25.py::test_rule_25_an_expired_launch_an_ask_finds_is_named_in_the_log_before_its_removed`.
- **A changed file dropped from a read-out** (couldn't check reported as fine; rule 30). In `launch_read._scan`, a hard link whose target the read left out (one under `.git`) was skipped. The read-out then reported the file as removed, or left out a new file. It now answers couldn't check (503). Test: `tests/landlord/test_rule_30.py::test_rule_30_a_hard_link_to_a_file_the_read_leaves_out_couldnt_check`.

## Blocking class, not fixed (HQ's choice)
- `src/sds/checks/secret_names_check.py:56-79`: the check answers passed on 4 followed asks and leaves 11 unfollowed in a note. The 11 are rotation's 10 and `rotation_lane`'s 1, which take the name from a parameter. That is couldn't check reported as passed (build quality 2). At runtime every one of those names is held to `ROTATED`, whose key comes from the inventory (`rotation._check_rotated`). If those asks were `unchecked`, `make check` would answer couldn't check on every branch. To be truthful, the check needs a way to follow a guarded parameter, which is a design change to the check. B6c's report raised this as a concern, and HQ hasn't ruled on it. My suggestion is that HQ choose between following a guard such as `if name not in ROTATED: raise` in the same function, and declaring each module's names.

## Earlier follow-ups at f6e06ee
- reaper malformed expiry, with no name check: **gone**. `_is_its_own` and `_is_past` are at `reaper.py:64-84`. A network with an unreadable expiry is still never reaped. That is deliberate: it's logged every pass and pinned by `tests/landlord/test_rule_25.py`.
- `launch_network`, a refused or timed-out probe: **gone**. A control probe on bridge must connect (`launch_network.py:187-197`); otherwise the answer is couldn't check and the network is removed.
- `launch_read`'s second pass, and `launch_steps`' dropped exec: **gone** (`launch_read.py` `_contents` compares the two passes; `launch_steps.py:161,175` with `unsettled`).
- Rule 37, a spent budget starts a launch: **open, follow-up**. `make/change.py:20-27` documents it: the model call is still refused, and the landlord's time limit removes the launch. One send can overspend: **open, follow-up, needs HQ** (`make/model_loop.py:152-155` and `anthropic_api.py:131` don't cap `max_tokens` to the cost left). Whether "a fixed cost" allows one send's overshoot is about what the client is promised.
- Rotation, a crash between the swap's two writes: **open, narrower, follow-up**. `identity_and_secrets/rotation.py:244-261`. A retry does no harm: the switch sees both slots new and goes to the Warden. The old value is already refused at that point. Rotation isn't wired yet (`instance/wiring.py:201-207`).
- `Migrations.holds` with `..` or `./`: **gone**. `check_path` refuses both on each side (`footprint.py:120`, `propose/what_it_may_touch.py:70-81`, `branch_writer._a_path`). `migrate_body` sends a secret-shaped key: **gone**. It sends five fixed keys, each checked, and `test_migrate_caller.py:25` pins the body.
- Propose's two writes: **open, fixed** (above).
- Landlord answers `no id` with 503: **open, follow-up, needs HQ**. `place_secret.py:92-93` answers 503 when an image has no `id` program, which is permanent. A refusal would add a value to the place contract. A request missing its ask id is already a 400.

## Follow-ups
- `release/deploy.py:116-127`, `watch_and_report/read_again.py:55-62`, `revert_deploy.py:282-293`: running-commit reads repeat with no pause. One pass can make about 50 reads and about 100 entries. A brief outage spends the 3 tries in milliseconds, so the work goes to the Warden. Worth fixing before the first real deploy. `conveyor._read_waits` holds back only a restart's reads.
- `make/model_loop.py:132-142`: an attempt that raises, or a restart, loses its spend, which `place.cost` never counts (rule 37). Plausible.
- `verify/checks_untouched.py:257-293`: rule 34 covers only `.github/` and the root `package.json` scripts. A test or lint config the client approved can be changed. Needs HQ to say how far rule 34 reaches.
- `modules/github/member_checks_call.py:93`: `skipped` and `neutral` count as failed, though GitHub counts them as passed. Needs HQ, since it changes what a client sees as failed.
- `modules/github/reader.py:440-447`: a required check's `app_id` is dropped, so a check of the same name from another app counts.
- `modules/github/reader.py:183`: a malformed required-check name raises rather than answering couldn't check. It's never read as passed.
- `identity_and_secrets/rotation.py:136`: Verify's write-back resets Bitwarden's revision date, so a failed rotation's age reads as fresh (house rule 2). Plausible.
- `instance/wiring.py` doesn't wire `RotationLane` yet. That's already tracked in the B2 report.

## Checks run
- Touched areas locally: `tests/landlord` (715 passed); `tests/members_and_directives tests/orchestrator tests/propose` (4308 passed, 23 errors, all `SDS_TEST_DATABASE isn't set`); `tests/release make verify decide intake watch_and_report identity_and_secrets checks` (7097 passed, 23 database-setup errors, 2 failures in `test_make_check`, which runs `make check` and so meets the same missing database). The machine has no usable test database, as earlier reports found, so CI judges the database tests and the end-to-end tests.
- CI on PR #267: `make check` passed (14m14s, full suite with PostgreSQL and end-to-end), and all three image builds passed.
- Own checks, without tests: lint, format, types, areas, words, secrets, secret files, pins, image pins, exception text, and secret names all passed.
- `code-standards risk`: normal. `/code-review` (medium): 4 findings. The round-2 claim is false, because new rounds start at Make (`next_move.py:280,310`). I fixed the constants' placement. Two nits remain, kept by design: a 503 on a hard link into `.git`, and the version-limit read happening again on the told step.

## Calls
- The told line is a step of its own after `Proposed`, not stored on `Proposed`. That changes no record shape, and one path serves both the first step and a retry.
- `remove_launch` takes a `why`, so each removal's log line says why it happened, and the reaper's line isn't duplicated.
- A hard link to a target the read left out answers couldn't check rather than being followed. It's rare, and it's never wrong.
- No question file. The items that need HQ change no fixed code, so they're listed above.

## Rules followed
- 21: the told line is written again on a retry. 24: the client is told of an exposed secret even after a failed write.
- 25: every launch removal is named in the log before it happens. 30: a read-out the landlord can't account for is couldn't check.
- 28: no entry is edited; the told line is a new entry. 6, 11: Propose's line still names what it did, by the instance.
- 1, 2, 4, 5, 7, 9, 10, 12-20, 22, 23, 26, 27, 29, 31-37: reviewed, with no change; the open items are listed above.
- Build quality 2: one couldn't-check-as-passed path fixed and one left for HQ, as stated. 5: each fix has a test that failed first.

## Standards followed
- Code Brain 3: the landlord's new line uses its JSON stdout `log`. 4: nothing new is swallowed; the read raises `VendorFailed`. 5: the log names the launch only, no secret or body. BWS: no secret was touched. Memory: only touched areas ran locally.
