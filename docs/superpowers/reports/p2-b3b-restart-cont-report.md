Outcome: done

# B3b: house rule 4, restart an app that's down by accident (W-616, continuing W-612)

## What I built
- **Carried over W-612:** I merged its local branch `hq/p2-b3b-restart` (7 commits) and committed its uncommitted vendor-review fix (in 6 files). That fix asks a Warden's retry with a new ask id, counts a restart from Release's first reply to its ask, and makes zero attempts read nothing. The merge had three conflicts: the settings count (now 52) and two docstrings. I resolved all three.
- **Intake** (`intake/restart_lane.py`, `restart_settings.py`, `restart_texts.py`): a lane on a timer (`restart_lane_every`) reads each deployed app's health address. A failed answer on every one of rule 21's tries is reported as the fact "app down". Couldn't check never restarts, and is reported for an alert past Intake's time limit. The lane reports nothing when:
  - `restarts_off_for` names the member;
  - the member has work at Release or Watch and report;
  - a restart of the app is already open.

  Past `restart_attempts` within `restart_window`, the lane starts nothing and reports it for an alert.
- **Propose to Verify:** the kind "restart an app". Its proposal version is the module's and comes from declared text, and it may touch only the one app. Decide gives house rule 4's machine approval. Make and Verify each record that nothing was needed.
- **Release** (`release/restart.py`): sends the restart ask through the secret store station, using the work's ask id, then reads health (at most 10 reads, with the set wait between them).
  - Refused: stuck, and the refusal is in the record.
  - Couldn't check: the work waits, and is alerted past the limit.
- **Watch and report** (`watch_and_report/restart.py`): after the set time it reads health again. 200 ends the work; anything else is an alert.
- **Wiring:** the lane is wired in `instance/wiring.py` and `runner.py`, and its four settings are checked at start. Their alerts are in `runner_alerts.py` and `alert_keys.py`.
- **My fix from code review:** each restart a Warden's retry asks (with its new ask id) now counts toward the limit. Test first: `test_each_restart_the_wardens_retry_asks_counts_toward_the_limit`.

## Checks
- **CI `make check` on PR #252: passed** (15m39s), including the database and end-to-end tests. The three image builds passed.
- `make check`: lint, format, types, areas, words, secrets, secret files, pins, image pins and exception text passed, and recorded failures reported 0 failed.
- Tests: 19,184 collected and 17,968 passed. The ones that didn't pass are 1,213 setup errors, all `SDS_TEST_DATABASE isn't set` (there's no local PostgreSQL, as earlier reports found), and 3 failures. I traced 2 of those, the end-to-end tests, to the same cause. The third is `test_make_check`, which runs `make check` itself, so it sees the same errors. CI must prove these.
- House rule 4's tests and its neighbours (`tests/members_and_directives/restart`, `identity_and_secrets/restart`, `modules/secret_store`, `instance`, `intake`, `release`, `watch_and_report`): every test that doesn't need the database passes.
- `code-standards risk`: **high-risk** (the secrets rule matched `restart_call.py`, `secret_store/station.py` and their tests).
- `/code-review` (medium): 1 important finding and 4 nits. I fixed one nit (the limit didn't count a Warden's retry). The rest are under my calls and concerns.
- `vendor-review`: Claude and Codex ran; agy is off by configuration. It kept 3 findings, all `cited` and none reproduced; none were dropped. Details are under concerns.

## Concerns
- **A restart can overlap a deploy** (vendor review, Claude and Codex). "Down by design" is checked when the lane reports, not again at Release, and nothing serializes one member's works. A restart reported while a dependency update is at Make or Verify could reach Release alongside that deploy. A fix needs a cross-work check in the conveyor, which is a new contract, so I left it for HQ to decide.
- **A Warden's retry asks a new restart** even when the attempt limit is reached (Codex). I left it as is because the retry is a person's decision. It now counts toward the lane's limit.
- **A misspelled or stale `restarts_off_for` name** isn't caught, so house rule 4 stays on for that member (Claude, low).
- **The lane's health reads run one after another** inside the runner pass, so many hanging apps slow a pass.
- **A stuck work at Release suppresses restarts**, but the stuck alarm already raises it (rule 21).

## Calls
- The first health read after a restart doesn't wait; later reads wait the set time. A fast restart finishes at once, and a slow one costs one read of ten.
- The restart's alerts share one alert key per member (as W-612 built and tested): one open alert per member's app.
- The settings count test is now 52: main's two new outside settings plus house rule 4's four.

## Rules followed
- 1, 2, 7, 8: a restart is approved only by house rule 4 at Decide; the client's own approval isn't involved.
- 31: Decide's entry names house rule 4 and records the approval as a machine's.
- 4: the lane's fact enters at Intake through the "something happened" door.
- 5, 6: the stages run one way, and each records a line (Make and Verify record that nothing was needed).
- 21: each stage has a time limit and alerts past it; the ask id makes SDS's retries restart only once.
- 25: the restart names the one app in the footprint and the approved version.
- 30: replies from the landlord and the health module are read strictly; any other shape is couldn't check.
- 9, 10, 16, 27: Verify's check is SDS's machine acceptance. There's no candidate, so there's nothing to match by fingerprint; health is read rather than trusted.
- 34, 37: no model is involved; Make makes nothing.
- 36: doesn't apply; nothing is rolled back.
- 11, 28: entries name the module, house rule 4 or the instance, and are only added.
- 18: the restart goes through the landlord's ask; the instance holds no hosting credential.
- 23: logs aren't read; no secret is in the record or an alert.
- 19, 24, 26: unchanged; only the secret store station holds the restart caller.
- 14, 15: everything comes from settings that every instance has.
- 20, 32: the four settings are checked at start, and a bad one refuses by name. They only narrow, and zero attempts starts none.
- 33: no new dependencies.
- 35: the lane stops at the Warden's stop.

## Standards followed
- Code Brain 5: no secret, token or log text is logged or alerted.
- Code Brain 4: no silent swallow; a raising health read is one member's couldn't check, and it's reported.
- Code Brain 3: alerts go through the runner's existing structured path.
- Infra Brain 2, 591–593: no secrets or tokens; `make check`'s secrets scan passed.
- Infra Brain 3, 9: no image changes.
- Infra Brain 211: the PR targets `main`.
- Roads (linting, CI gate, testing): `make check`; tests were committed before the code they guard.
- Secrets road: the restart caller holds no credential; the landlord holds it.
