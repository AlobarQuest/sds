Outcome: done

# p2-r2-entry-point: the instance's entry point, runner, and first reporter

**Built.**
- **Wiring** (`instance/wiring.py`): builds the seven stages, budget, limits, `Orchestrator`, alarm, and npm reporter from the checked settings and `Outside`. Intake's stage is new (`intake/stage.py`).
- **R1's stations register in `instance.wiring.module_stations`**, beside health and running-commit.
- **Start** (`instance/outside.py`): the record's password and alert-hub's token are read through `BitwardenStore` on the placed token (HQ's 1b). The token is read at each send; the password at each new connection, via SQLAlchemy's `do_connect`.
- **Warden's stop** (`instance/wardens_stop.py`): a file that counts as clear only for its exact text `clear`.
- **Make's image** (`instance/npm_launch_image.py`): `node:22-bookworm-slim`, pinned by its index digest.
- **Readers nothing stores yet** (`instance/not_yet.py`) answer couldn't check.
- **Runner** (`instance/run.py`, console script `sds-instance`): one loop, with structured JSON logs and SIGTERM handling.
- **npm registry reader** (`modules/npm_registry/`, rule 30).
- **Intake's reporter** (`intake/npm_updates.py`): `NPM_NEWER_VERSION` in `kinds_of_fact.py`, and the proposal texts in `npm_texts.py`.
- **13 new settings**: the runner's 5 and the 8 that say where the record and alert-hub are.

**Checks.**
- 17,142 tests collected at `6763e17`.
- **CI `make check` passed** on PR #224 (run 49650318349), the database tests and `test_start.py` included.
- `make check` locally: lint, format, types, areas, words, secrets, pins, and exception text all passed. Tests: 1,174 errors are all a missing `SDS_TEST_DATABASE`. The local Postgres refuses the roles the fixtures create over TCP, so CI must prove those.
- The only other failures were `test_make_check`, which nests `make check` with no database, and rule 26, which is now fixed.
- **`sds-instance`'s real `main()` against my own migrated test database.** Only the Bitwarden SDK, the token's path, the stop file's path, and the HTTPS sender were swapped for fakes. Result: it started, ran a pass every 5 s (two passes), sent the reporter's alert with the same key each time, and exited 0 on SIGTERM.
- With the stop file missing, it logged `the Warden's stop can't be read: FileNotFoundError` and acted on nothing.
- A bad settings file gave one JSON line naming each bad setting, and exit 2.
- `tests/instance/run/test_start.py` repeats that run on the CI database.
- **Risk check: high-risk** (secrets).
- **`/code-review`:** fixed a raising reporter aborting the pass, title length, and an unguarded build at start.
- **`vendor-review`:** Claude and Codex ran; agy is off by configuration.
  - Reproduced and fixed: a stop turned on mid-report still admitted a fact; one unreadable work stopped the alarm.
  - Not reproduced: Codex's claim that the engine keeps the password between connects. SQLAlchemy copies the parameters on each connect (`create.py:630`); the reproduction passes.
- Test database `sds_test_hq_w_583` dropped.

**Concerns.**
- **Repeated calls every pass.** The reporter asks the registry for every dependency on every pass. Every standing alert is re-sent each pass, and each send reads Bitwarden. Alert-hub counts repeats, but reporters likely need their own slower schedule. A later piece should decide.
- **Stage contract typing.** The stages declare `stage` as a class variable, which Pyright says doesn't meet `StageContract`. The wiring casts the stage map; the contract is the orchestrator's to fix.
- Intake imports `propose.proposal_texts` and `verify.major_version`, which keeps one parse of a version and one home for the texts.
- Codex flagged the password sitting in SQLAlchemy's connection parameters; it isn't kept there (above).
- `Client` needs an identification method, which the instance never reads, so it's the fixed text "the instance's settings".
- To reproduce the vendor findings I copied the reproduction file into the tree for one run, then deleted it.

**Later pieces** (couldn't-check readers today):
- the client's members and footprints
- what's known of each (directives and house rules)
- version limits
- the npm members' locked versions, through R1's GitHub station
- the person's station, which never replies
- who places the stop file
- moving `NPM_LAUNCH_IMAGE` to the toolchain module
- moving the secrets onto R1's secret store station

**Calls.**
- Fixed paths `/run/sds/bitwarden-token` and `/run/sds/wardens-stop` (`instance/places.py`): HQ asked for constants.
- The image is pinned by the manifest-list digest `bb1bfa8e…`; the amd64 manifest `7d44e113…` is cited beside it. I read HQ's "manifest-list digest" literally.
- New setting `instance_name`: the record and the alert keys need the instance's name.
- Alert keys hash each name into letters, since names can hold characters and digit runs that alert-hub refuses.
- A pass steps each work until it waits, at most 100 steps.
- The schedule waits `pass_every` after each pass ends.
- A missing stop file is "can't be read", and an unknown text is "stopped"; both stop.
- `main` exits 2 when it refuses to start (bad settings, or a part refused while being built), and 0 after SIGTERM.
- The token is passed by its path, so only `PlacedFile` reads it (rule 26).

## Rules followed
- 1, 2, 6, 7, 8, 31: Decide's stage is joined as it is. Nothing covers fact-started work yet, so it asks the client, and the wait is alerted.
- 4: the reporter enters only through the "something happened" door.
- 5, 9, 10, 16, 27, 34, 36: those stages are joined unchanged.
- 11: facts are reported by the module actor; the orchestrator acts as the named instance.
- 14: the instance's differences are settings and secrets.
- 15, 18, 19: don't apply.
- 20: a bad setting, or a part refused at the start, refuses to start and is named. Tested.
- 21: passes, steps, reporters, and works the alarm can't read are each alerted. A repeated fact starts work once. Tested.
- 23: secrets go from the store to their user. The token is read at each send and the password per connection; neither is logged. Tested.
- 24: no change.
- 25: each station acts only on its ask.
- 26: the token is read only by `PlacedFile`, from its path (the existing rule 26 test).
- 28: only adds to the record.
- 30: the registry reply, lock versions, and dependency names are checked. Tested.
- 32: every new setting has a range the code fixes. Tested.
- 33: the launch image is pinned by digest.
- 35: the stop file is read each pass, and before each dependency and fact; it halts all acting. Tested.
- 37: the budget comes from `model_attempts` and `model_cost`.

## Build qualities
- 1: one home each, for keys, paths, and settings.
- 2: three-answer reads and sends.
- 3: small parts.
- 4: stated protocols.
- 5: behaviour tests.
- 6: the dead `close` was removed.
- 7: the area docs are updated.
- 8: checked by `make check`.

## Standards followed
- Code Brain 5: no secret, token, or body is in any log; tested.
- Code Brain 4: every catch becomes a named answer, logged and alerted, with a comment.
- Code Brain 3: structlog JSON on stdout.
- Code Brain 8: errors are named by type only.
- linting-formatting, ci-gate, testing-strategy: ruff, Pyright, and `make check`; tests were committed before code.
- Secrets: only made-up values in tests.
